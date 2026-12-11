"""yt-dlp engine for TikTok, YouTube, Instagram and everything else yt-dlp knows.

yt-dlp is imported lazily: a Douyin-only session never pays for loading it.
"""
from __future__ import annotations

import json

from pathlib import Path

from core import http
from core.errors import Blocked, Cancelled, DownloadError, NeedLogin, NotFound
from engines.base import PLATFORM_LABEL, find_ffmpeg, find_js_runtime

_ydl = None


def _yt_dlp():
    global _ydl
    if _ydl is None:
        import yt_dlp  # noqa: PLC0415  (lazy on purpose)

        _ydl = yt_dlp
    return _ydl


def version() -> str:
    try:
        return _yt_dlp().version.__version__
    except Exception:
        return "?"


def _format(quality: str, has_ffmpeg: bool) -> dict:
    cap = {"1080": 1080, "720": 720}.get(quality)
    if quality == "mp3":
        if has_ffmpeg:
            return {"format": "ba/b", "postprocessors": [
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}]}
        return {"format": "ba[ext=m4a]/ba/b"}
    h = f"[height<={cap}]" if cap else ""
    if has_ffmpeg:
        return {"format": f"bv*{h}+ba/b{h}/b", "merge_output_format": "mp4",
                "format_sort": ["res", "ext:mp4:m4a"]}
    # No ffmpeg: only single-file formats (video+audio already muxed).
    return {"format": f"b{h}[acodec!=none][vcodec!=none]/b{h}/b"}


def _outtmpl(template: str) -> str:
    t = (template or "{title} [{id}]")
    for k, v in {
        "{author}": "%(uploader,channel,creator|unknown).40B",
        "{title}": "%(title,description|untitled).80B",
        "{id}": "%(id)s",
        "{date}": "%(upload_date|)s",
        "{platform}": "%(extractor_key)s",
    }.items():
        t = t.replace(k, v)
    return t + ".%(ext)s"


class _Logger:
    def __init__(self, ctx):
        self.ctx = ctx
        self.last_error = ""

    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        self.last_error = msg


def _temp_id(url: str) -> str:
    yt_dlp = _yt_dlp()
    for ie in yt_dlp.extractor.gen_extractor_classes():
        if ie.ie_key() != "Generic" and ie.suitable(url):
            try:
                return str(ie.get_temp_id(url) or "")
            except Exception:
                return ""
    return ""


def _map_error(msg: str, platform: str) -> Exception:
    low = msg.lower()
    if any(k in low for k in ("login", "log in", "sign in", "cookies", "authentication", "private")):
        e = NeedLogin(msg)
    elif "429" in low or "rate-limit" in low or "too many requests" in low:
        e = Blocked(msg)
    elif any(k in low for k in ("unsupported url", "video unavailable", "not available", "404", "removed")):
        e = NotFound(msg)
    else:
        e = DownloadError(msg)
    return e


def run(url: str, ctx, platform: str) -> dict:
    yt_dlp = _yt_dlp()
    s = ctx.settings
    ffmpeg = find_ffmpeg(s.get("ffmpeg_path", ""))
    out: Path = ctx.out_dir(platform)
    logger = _Logger(ctx)
    meta_sent = {"done": False}

    def hook(d):
        if ctx.cancelled():
            raise yt_dlp.utils.DownloadCancelled("cancel")
        info = d.get("info_dict") or {}
        if not meta_sent["done"] and info:
            ctx.meta(title=info.get("title") or "", thumb=info.get("thumbnail") or "",
                     media_id=str(info.get("id") or ""))
            meta_sent["done"] = True
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            ctx.progress(d.get("downloaded_bytes") or 0, total, d.get("speed") or 0)
        elif d["status"] == "finished":
            ctx.status("Đang xử lý / ghép file…")

    opts: dict = {
        "outtmpl": str(out / _outtmpl(s["filename_template"])),
        "windowsfilenames": True,
        "noplaylist": True,
        "logger": logger,
        "progress_hooks": [hook],
        "noprogress": True,
        "retries": 5,
        "fragment_retries": 5,
        "concurrent_fragment_downloads": 3,
        "continuedl": True,
        "overwrites": False,
        **_format(s["quality"], bool(ffmpeg)),
    }
    if ffmpeg:
        opts["ffmpeg_location"] = ffmpeg
    js = find_js_runtime()
    if js:
        opts["js_runtimes"] = js
    if s.get("cookie_browser"):
        opts["cookiesfrombrowser"] = (s["cookie_browser"],)
    if http.get_proxy():
        opts["proxy"] = http.get_proxy()

    ctx.status(f"Đang lấy thông tin ({PLATFORM_LABEL.get(platform, platform)})…")
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            if not ctx.force and s.get("skip_downloaded", True):
                mid = _temp_id(url)  # from the URL alone: no request spent
                prev = ctx.store.in_history(platform, mid) if mid else None
                if prev:
                    return {"skipped": True, "media_id": mid, "title": prev["title"], "thumb": prev["thumb"],
                    "files": json.loads(prev["files"] or "[]")}
            info = ydl.extract_info(url, download=True)
    except yt_dlp.utils.DownloadCancelled as e:
        raise Cancelled() from e
    except yt_dlp.utils.DownloadError as e:
        raise _map_error(logger.last_error or str(e), platform) from e

    if info and info.get("_type") == "playlist":
        entries = [e for e in (info.get("entries") or []) if e]
        info = entries[0] if entries else info
    files = [rd.get("filepath") for rd in (info or {}).get("requested_downloads") or [] if rd.get("filepath")]
    return {
        "media_id": str(info.get("id") or ""),
        "title": info.get("title") or "",
        "thumb": info.get("thumbnail") or "",
        "files": files,
    }


def self_update() -> str:
    import subprocess
    import sys

    if getattr(sys, "frozen", False):
        return "Bản exe: tải bản app mới để cập nhật yt-dlp."
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-U", "yt-dlp"],
                       capture_output=True, text=True, creationflags=0x08000000)
    lines = (r.stdout or r.stderr).strip().splitlines()
    return lines[-1] if lines else "Xong"
