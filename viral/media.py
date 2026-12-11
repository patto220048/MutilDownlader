"""Popup helpers: play a video in place (cached preview copy) and read its comments."""
from __future__ import annotations

import http.server
import os
import re
import secrets
import socketserver
import threading
from pathlib import Path

from core.errors import Blocked, NeedLogin, NetworkError
from core.store import data_dir

PREVIEW_KEEP = 40
_server = None
_lock = threading.Lock()
_fetching: dict[str, threading.Event] = {}


def preview_dir() -> Path:
    d = data_dir() / "preview"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _prune() -> None:
    files = sorted(preview_dir().glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in files[PREVIEW_KEEP:]:
        try:
            p.unlink()
        except OSError:
            pass


def ytdlp_opts(proxy: str = "") -> dict:
    """Base yt-dlp options shared with the download engine: JS runtime (YouTube) and ffmpeg."""
    from engines.base import find_ffmpeg, find_js_runtime
    from core.store import Store

    opts: dict = {"quiet": True, "no_warnings": True}
    ff = find_ffmpeg(Store().settings().get("ffmpeg_path", ""))
    if ff:
        opts["ffmpeg_location"] = ff
    js = find_js_runtime()
    if js:
        opts["js_runtimes"] = js
    if proxy:
        opts["proxy"] = proxy
    return opts


def fetch_preview(video_id: str, url: str, proxy: str = "") -> Path:
    """A playable copy in the preview cache (not the downloads folder, not marked as downloaded).
    H.264 first: WebView2 cannot decode H.265 without the paid HEVC extension."""
    if not re.fullmatch(r"\d{5,25}|[A-Za-z0-9_-]{11}", video_id or ""):
        raise ValueError("bad id")
    dest = preview_dir() / f"{video_id}.mp4"
    if dest.exists() and dest.stat().st_size > 0:
        os.utime(dest)
        return dest
    with _lock:
        ev = _fetching.get(video_id)
        owner = ev is None
        if owner:
            ev = _fetching[video_id] = threading.Event()
    if not owner:
        ev.wait(120)
        if dest.exists():
            return dest
        raise NetworkError("Không tải được bản xem trước.")
    try:
        from engines.ytdlp_engine import _yt_dlp

        yt_dlp = _yt_dlp()
        opts = ytdlp_opts(proxy)
        opts.update({"noprogress": True, "outtmpl": str(dest.with_suffix(".%(ext)s")), "overwrites": True,
                     "retries": 2, "merge_output_format": "mp4",
                     # YouTube has no small single-file H.264 any more: merge ≤720p AVC + AAC with ffmpeg
                     "format": "best[vcodec^=h264][ext=mp4]/best[vcodec^=avc][ext=mp4]/"
                               "bv*[vcodec^=avc][height<=720]+ba[ext=m4a]/best[ext=mp4]/best"})
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([url])
        except yt_dlp.utils.DownloadError as e:
            raise Blocked(f"Không tải được bản xem trước: {e}") from e
        if not dest.exists():
            got = list(preview_dir().glob(f"{video_id}.*"))
            if not got:
                raise NetworkError("Không tải được bản xem trước.")
            got[0].replace(dest)
        _prune()
        return dest
    finally:
        with _lock:
            _fetching.pop(video_id, None)
        ev.set()


class _Handler(http.server.BaseHTTPRequestHandler):
    """Serves preview/<id>.mp4 with Range support (seeking) to the app's own page only."""
    token = ""

    def log_message(self, *a):
        pass

    def do_GET(self):
        m = re.fullmatch(rf"/{self.token}/([A-Za-z0-9_-]+)\.mp4", self.path.split("?")[0])
        f = preview_dir() / f"{m.group(1)}.mp4" if m else None
        if not f or not f.is_file():
            self.send_error(404)
            return
        size = f.stat().st_size
        start, end = 0, size - 1
        rng = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if rng and (rng.group(1) or rng.group(2)):
            if rng.group(1):
                start = int(rng.group(1))
                end = int(rng.group(2)) if rng.group(2) else size - 1
            else:
                start = max(0, size - int(rng.group(2)))
            end = min(end, size - 1)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        try:
            with open(f, "rb") as fh:
                fh.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = fh.read(min(256 * 1024, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (ConnectionError, OSError):
            pass


class _Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


def preview_url(path: Path) -> str:
    """http://127.0.0.1:<port>/<random token>/<id>.mp4 - the token keeps other local pages out."""
    global _server
    with _lock:
        if _server is None:
            _Handler.token = secrets.token_hex(12)
            _server = _Server(("127.0.0.1", 0), _Handler)
            threading.Thread(target=_server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{_server.server_address[1]}/{_Handler.token}/{path.name}"


# ------------------------------------------------------------------ comments
def comments(video_id: str, cursor: int = 0, cookie: str = "", region: str = "VN") -> dict:
    """20 comments per page from /api/comment/list/. TikTok answers a guest with 403 (checked
    2026-12-11, with and without guest ttwid), so this needs the logged-in cookie from Settings."""
    from engines import tiktok_search as tts

    if not cookie:
        raise NeedLogin("TikTok chỉ cho xem bình luận khi đã đăng nhập: dán cookie TikTok trong Cài đặt.")
    p = {**tts._base_params(region), "aweme_id": str(video_id), "count": "20", "cursor": str(int(cursor or 0)),
         "current_region": region, "enter_from": "tiktok_web", "fromWeb": "1", "from_page": "video"}
    try:
        d = tts._call("comment/list", p, cookie, penalize=False)
    except Blocked as e:
        raise NeedLogin("TikTok từ chối đọc bình luận: cookie TikTok có thể đã hết hạn.") from e
    items = []
    for c in d.get("comments") or []:
        u = c.get("user") or {}
        handle = u.get("unique_id") or ""
        items.append({
            "id": c.get("cid"), "text": c.get("text") or "", "author": u.get("nickname") or handle,
            "handle": handle, "avatar": ((u.get("avatar_thumb") or {}).get("url_list") or [None])[0],
            "likes": c.get("digg_count") or 0, "replies": c.get("reply_comment_total") or 0,
            "created": c.get("create_time"), "pinned": bool(c.get("stick_position")),
            "author_liked": bool(c.get("is_author_digged")),
        })
    return {"items": items, "cursor": d.get("cursor") if d.get("has_more") else None,
            "total": d.get("total")}
