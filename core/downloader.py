"""Streaming HTTP download with .part resume and fallback URLs."""
from __future__ import annotations

import os
import threading
import time
import urllib.error
from pathlib import Path

from . import http
from .errors import Cancelled, NetworkError, NotFound

CHUNK = 1 << 20  # 1 MiB: file is written as it arrives, never held in RAM

_busy: set[str] = set()
_busy_cv = threading.Condition()


def download(urls: list[str] | str, dest: Path, headers: dict, ctx) -> Path:
    """Serialise writers per destination: two jobs for the same post share one file."""
    key = str(dest).lower()
    with _busy_cv:
        while key in _busy:
            if ctx.cancelled():
                raise Cancelled()
            _busy_cv.wait(0.5)
        _busy.add(key)
    try:
        return _download(urls, dest, headers, ctx)
    finally:
        with _busy_cv:
            _busy.discard(key)
            _busy_cv.notify_all()


def _download(urls: list[str] | str, dest: Path, headers: dict, ctx) -> Path:
    """Download the first URL that works into dest. ctx: cancelled(), progress(done, total, speed)."""
    url_list = [u for u in ([urls] if isinstance(urls, str) else urls) if u]
    if not url_list:
        raise NotFound("Không có đường dẫn tải.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    part = dest.with_name(dest.name + ".part")
    last_err: Exception | None = None

    # Rounds over the mirror list: a dead mirror costs one timeout, not three.
    for attempt in range(3):
        for url in url_list:
            if ctx.cancelled():
                raise Cancelled()
            have = part.stat().st_size if part.exists() else 0
            h = dict(headers)
            if have:
                h["Range"] = f"bytes={have}-"
            try:
                resp = http.open_stream(url, h, timeout=15)
            except urllib.error.HTTPError as e:
                if e.code == 416 and have:  # already complete
                    os.replace(part, dest)
                    return dest
                last_err = e
                continue  # next mirror
            except (urllib.error.URLError, OSError) as e:
                last_err = e
                continue
            try:
                with resp:
                    resumed = resp.status == 206
                    if have and not resumed:
                        have = 0
                    length = int(resp.headers.get("Content-Length") or 0)
                    total = have + length if length else 0
                    done = have
                    t0, d0, last_emit = time.monotonic(), done, 0.0
                    with open(part, "ab" if resumed else "wb") as f:
                        while True:
                            if ctx.cancelled():
                                raise Cancelled()
                            chunk = resp.read(CHUNK)
                            if not chunk:
                                break
                            f.write(chunk)
                            done += len(chunk)
                            now = time.monotonic()
                            if now - last_emit >= 0.25:
                                speed = (done - d0) / max(now - t0, 1e-3)
                                ctx.progress(done, total, speed)
                                last_emit = now
                if total and done < total:
                    raise OSError(f"Bị ngắt giữa chừng ({done}/{total} byte)")
                ctx.progress(done, total or done, 0)
                os.replace(part, dest)
                return dest
            except Cancelled:
                raise
            except (OSError, urllib.error.URLError) as e:
                last_err = e  # keep the .part; the next mirror resumes it
        if ctx.cancelled():
            raise Cancelled()
        time.sleep(1 + attempt)
    raise NetworkError(f"Tải thất bại: {last_err}")
