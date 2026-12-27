"""Cover pictures kept on disk.

The platforms' picture links stop working after a while (Instagram and TikTok within days), so a
small JPEG is saved next to data.db right after a download. For older videos it is made on demand:
from the link while it still works, otherwise from a frame of the downloaded file.
"""
from __future__ import annotations

import base64
import os
import re
import subprocess
import threading
from pathlib import Path

from . import http
from .errors import NetworkError

WIDTH = 480
_NO_WINDOW = 0x08000000
_slots = threading.Semaphore(3)  # opening the history must not start 60 ffmpeg at once


def path_for(folder: Path, platform: str, media_id: str) -> Path:
    return folder / (re.sub(r"[^\w.-]", "_", f"{platform}_{media_id}")[:150] + ".jpg")


def _mime(b: bytes) -> str:
    if b[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    return ""


def _ffmpeg(exe: str, before: list, src: str, vf: str, data: bytes | None = None) -> bytes:
    cmd = [exe, "-v", "error", *before, "-i", src, "-frames:v", "1", "-vf", vf,
           "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "4", "-"]
    feed = {"input": data} if data is not None else {"stdin": subprocess.DEVNULL}
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=30, creationflags=_NO_WINDOW, **feed).stdout
    except (OSError, subprocess.SubprocessError):
        return b""
    return out if _mime(out) else b""


def _from_url(url: str, ffmpeg: str | None) -> tuple[bytes, bool]:
    """(picture, link is dead for good)."""
    if not url.startswith("http"):
        return b"", True
    try:
        r = http.urllib_request(url, headers={"User-Agent": http.CHROME_UA, "Accept": "image/*,*/*;q=0.8"}, timeout=10)
    except (NetworkError, ValueError):
        return b"", False
    if r.status != 200:
        return b"", r.status in (403, 404, 410)
    small = _ffmpeg(ffmpeg, [], "-", f"scale='min({WIDTH},iw)':-2", r.body) if ffmpeg else b""
    return small or (r.body if _mime(r.body) else b""), False


def _from_file(files: list, ffmpeg: str | None) -> bytes:
    src = next((f for f in files if os.path.isfile(f)), "")
    if not src or not ffmpeg:
        return b""
    vf = f"thumbnail=60,scale='min({WIDTH},iw)':-2"  # the most typical of 60 frames, not a black first one
    return _ffmpeg(ffmpeg, ["-ss", "0.5"], src, vf) or _ffmpeg(ffmpeg, [], src, vf)


def ensure(folder: Path, platform: str, media_id: str, url: str, files: list, ffmpeg: str | None) -> Path | None:
    """The saved picture, made now if needed. None when there is no source left for it."""
    if not media_id:
        return None
    dst = path_for(folder, platform, media_id)
    if dst.exists():
        return dst
    miss = dst.with_suffix(".miss")  # link dead and file gone: do not ask again on every launch
    if miss.exists() and not any(os.path.isfile(f) for f in files):
        return None
    with _slots:
        if dst.exists():
            return dst
        body, dead = _from_url(url or "", ffmpeg)
        body = body or _from_file(files, ffmpeg)
        folder.mkdir(parents=True, exist_ok=True)
        if not body:
            if dead and not any(os.path.isfile(f) for f in files):
                miss.touch()
            return None
        tmp = dst.with_suffix(f".{threading.get_ident()}.tmp")
        tmp.write_bytes(body)
        try:
            tmp.replace(dst)
        except OSError:  # another thread has just written it
            tmp.unlink(missing_ok=True)
        miss.unlink(missing_ok=True)
    return dst if dst.exists() else None


def data_uri(p: Path) -> str:
    b = p.read_bytes()
    return f"data:{_mime(b) or 'image/jpeg'};base64,{base64.b64encode(b).decode()}"
