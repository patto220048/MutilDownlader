"""Douyin engine: throttled signed API for metadata, plain CDN download for media."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from core import downloader, http
from core.errors import Blocked, NetworkError, NotFound
from core.ratelimit import Throttle
from engines.base import render_name

from .api import fetch_detail
from .parser import parse_aweme_detail
from .tokens import guest_tokens
from .urls import extract_aweme_id

PLATFORM = "douyin"
MAX_BLOCKS = 4
throttle = Throttle(per_minute=18, burst=5)


def _pick_quality(qualities: list[dict], quality: str, prefer_h264: bool) -> dict | None:
    if not qualities:
        return None
    cap = {"1080": 1080, "720": 720}.get(quality)
    pool = [q for q in qualities if not cap or min(q["width"], q["height"]) <= cap] or qualities[-1:]
    top = max(min(q["width"], q["height"]) for q in pool)
    same = [q for q in pool if min(q["width"], q["height"]) == top]
    if prefer_h264:
        h264 = [q for q in same if q["codec"] == "H.264"]
        same = h264 or same
    return max(same, key=lambda q: (q["data_size"], q["bit_rate"]))


# Not among the listed qualities: the file as its author uploaded it, 5-14 times the bitrate for recent posts.
# For older posts the same address gives an ordinary copy, so it only counts when clearly bigger.
ORIGINAL = "https://aweme.snssdk.com/aweme/v1/play/?video_id={}&ratio=default&line=0"


def _original(uri: str, listed: int, headers: dict) -> tuple[str, int] | None:
    """(address, bytes) of the uploaded file when it beats the best listed version."""
    if not uri or uri.startswith("http"):
        return None
    url = ORIGINAL.format(uri)
    try:
        with http.open_stream(url, {**headers, "Range": "bytes=0-1"}, timeout=12) as r:
            size = int((r.headers.get("Content-Range") or "").rpartition("/")[2] or 0)
            kind = r.headers.get("Content-Type") or ""
    except (OSError, ValueError):  # URLError is an OSError
        return None
    return (url, size) if kind.startswith("video/") and size > listed * 1.2 else None


def _save_original(url: str, size: int, dest: Path, headers: dict, ctx) -> Path:
    """Downloads next to dest under its own name: a half-finished file is never continued with another version,
    and a copy already there (maybe used in a CapCut project) is kept."""
    better = dest.with_name(f"{dest.stem} (gốc){dest.suffix}")
    for p in (dest, better):
        if p.exists() and p.stat().st_size == size:
            return p
    got = downloader.download(url, dest.with_name(f"{dest.stem}.goc{dest.suffix}"), headers, ctx)
    final = better if dest.exists() else dest
    os.replace(got, final)
    return final


def _fetch_with_backoff(aweme_id: str, ctx) -> tuple[dict, str]:
    s = ctx.settings
    throttle.set_rate(s.get("douyin_per_minute") or 18)
    blocks = net_fails = 0
    while True:
        throttle.acquire(ctx.cancelled, ctx.status)
        ctx.status("Đang lấy thông tin video…")
        try:
            detail, engine = fetch_detail(aweme_id, s.get("douyin_cookie", ""), force_new_tokens=blocks > 0)
            throttle.report_ok()
            return detail, engine
        except Blocked:
            blocks += 1
            guest_tokens.invalidate()
            cd = throttle.report_blocked()
            if blocks >= MAX_BLOCKS:
                raise
            ctx.status(f"Douyin từ chối, nghỉ {int(cd)}s rồi thử lại ({blocks}/{MAX_BLOCKS - 1})")
        except NetworkError:
            net_fails += 1
            if net_fails >= 3:
                raise
            time.sleep(2 * net_fails)


def run(url: str, ctx) -> dict:
    s = ctx.settings
    aweme_id = extract_aweme_id(url)
    ctx.meta(media_id=aweme_id)
    if not ctx.force and s.get("skip_downloaded", True):
        prev = ctx.store.in_history(PLATFORM, aweme_id)
        if prev:
            return {"skipped": True, "media_id": aweme_id, "title": prev["title"], "thumb": prev["thumb"],
                    "files": json.loads(prev["files"] or "[]")}

    raw, engine = _fetch_with_backoff(aweme_id, ctx)
    info = parse_aweme_detail(raw, engine)
    title = info["desc"] or f"Douyin {aweme_id}"
    ctx.meta(title=title, thumb=info.get("cover_url", ""), media_id=aweme_id)

    base = render_name(s["filename_template"], platform=PLATFORM, author=info["author"]["nickname"],
                       title=title, media_id=aweme_id, ts=info.get("create_time"))
    out = ctx.out_dir(PLATFORM)
    headers = {"User-Agent": http.CHROME_UA, "Referer": "https://www.douyin.com/", "Accept": "*/*"}
    files: list[str] = []

    if s["quality"] == "mp3" and info["music"].get("play_url"):
        ctx.status("Đang tải âm thanh…")
        files.append(str(downloader.download(info["music"]["play_url"], out / f"{base}.mp3", headers, ctx)))
    elif info["media_type"] == "images" and info["images"]:
        album = out / base
        n = len(info["images"])
        for img in info["images"]:
            ctx.status(f"Đang tải ảnh {img['index']}/{n}")
            files.append(str(downloader.download(img["url"], album / f"{img['index']:02d}.jpg", headers, ctx)))
            if img.get("live_video_url"):
                files.append(str(downloader.download(
                    img["live_video_url"], album / f"{img['index']:02d}_live.mp4", headers, ctx)))
    else:
        q = _pick_quality(info["qualities"], s["quality"], s.get("prefer_h264", True))
        dest, best = out / f"{base}.mp4", None
        if s["quality"] == "best" and s.get("douyin_original", True):
            best = _original(info["video_uri"], q["data_size"] if q else 0, headers)
        if best:
            ctx.status(f"Đang tải bản gốc ({best[1] / 1e6:.0f} MB)…")
            try:
                files.append(str(_save_original(*best, dest, headers, ctx)))
            except (NetworkError, NotFound):
                pass  # the listed version below
        if not files:
            urls = (q["backup_urls"] if q else None) or info["video_backup_urls"] or [info["video_url"]]
            ctx.status(f"Đang tải {q['label'] if q else 'video'}…")
            files.append(str(downloader.download(urls, dest, headers, ctx)))

    return {"media_id": aweme_id, "title": title, "thumb": info.get("cover_url", ""), "files": files}
