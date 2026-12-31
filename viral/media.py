"""Popup helpers: play a video in place (cached preview copy) and read its comments."""
from __future__ import annotations

import hashlib
import http.server
import os
import re
import secrets
import socketserver
import subprocess
import threading
from pathlib import Path

from core.errors import Blocked, NeedLogin, NetworkError
from core.store import data_dir

PREVIEW_KEEP = 60
PREVIEW_BYTES = 3 << 30
_server = None
_lock = threading.RLock()
_fetching: dict[str, threading.Event] = {}


def preview_dir() -> Path:
    d = data_dir() / "preview"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _prune() -> None:
    files = sorted(preview_dir().glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    busy = {c.part for c in list(_conversions.values())}
    keep, used = 0, 0
    for p in files[:PREVIEW_KEEP]:
        used += p.stat().st_size
        if keep and used > PREVIEW_BYTES:
            break
        keep += 1
    for p in files[keep:] + [p for p in preview_dir().glob("c_*.part") if p not in busy]:
        try:
            p.unlink()
        except OSError:
            pass


def preview_size() -> int:
    return sum(p.stat().st_size for p in preview_dir().glob("*.mp4"))


def clear_previews() -> int:
    """Every cached copy; returns how many are being watched and stay."""
    left = 0
    for p in preview_dir().glob("*.mp4"):
        try:
            p.unlink(missing_ok=True)
        except OSError:
            left += 1
    _prune()  # leftovers of stopped conversions
    return left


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
    """Serves preview/<id>.mp4 and registered downloads with Range support (seeking) to the app's own page only."""
    token = ""
    local: dict[str, Path] = {}  # key -> downloaded file; nothing else on the disk can be asked for

    def log_message(self, *a):
        pass

    live: dict[str, "_Conversion"] = {}

    def _live(self, c) -> None:
        """The growing file from its start; the connection closes when the conversion is complete."""
        while not c.part.exists() and not c.written.wait(.03):
            pass
        try:
            with open(c.part, "rb") as fh:
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                while True:
                    end = c.written.is_set()  # before reading: what was written until then is in this read
                    chunk = fh.read(256 * 1024)
                    if chunk:
                        self.wfile.write(chunk)
                    elif end:
                        break
                    else:
                        c.written.wait(.04)
        except FileNotFoundError:
            self.send_error(404)
        except (ConnectionError, OSError):
            pass
        if c.done.is_set():
            _prune()

    def do_GET(self):
        path = self.path.split("?")[0]
        lv = re.fullmatch(rf"/{self.token}/live/([0-9a-f]+)", path)
        if lv and lv.group(1) in self.live:
            return self._live(self.live[lv.group(1)])
        m = re.fullmatch(rf"/{self.token}/([A-Za-z0-9_-]+)\.mp4", path)
        k = re.fullmatch(rf"/{self.token}/local/([0-9a-f]+)", path)
        f = preview_dir() / f"{m.group(1)}.mp4" if m else self.local.get(k.group(1)) if k else None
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
        self.send_header("Content-Type", TYPES.get(f.suffix.lower(), "video/mp4"))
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


TYPES = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/mp4", ".webm": "video/webm", ".mkv": "video/x-matroska",
         ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
         ".webp": "image/webp"}
COPY_SECONDS = 300  # a converted copy covers the first minutes only


def _key(path: Path) -> str:
    st = path.stat()
    return hashlib.sha1(f"{path}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:20]


def local_url(path: Path) -> str:
    """Address of a downloaded file for the built-in player."""
    k = _key(path)
    _Handler.local[k] = path
    return f"{_base()}/local/{k}"


def video_codec(path: Path, ffmpeg: str) -> str:
    k = _key(path)
    if k not in _codecs:
        try:
            r = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], stdin=subprocess.DEVNULL, capture_output=True,
                               timeout=20, creationflags=0x08000000)
        except (OSError, subprocess.SubprocessError):
            return ""
        m = re.search(rb"Video: (\w+)", r.stderr)
        _codecs[k] = m.group(1).decode() if m else ""
    return _codecs[k]


class _Conversion:
    """H.264 copy (1080p at most) of a video the app window cannot decode (H.265). It can be watched while it is being made:
    ffmpeg writes a fragmented file that /live/ sends out as it grows; the finished copy can be sought in."""

    def __init__(self, path: Path, ffmpeg: str):
        self.key = _key(path)
        self.out = preview_dir() / f"c_{self.key}_hd.mp4"
        self.part = preview_dir() / f"c_{self.key}.{secrets.token_hex(3)}.part"
        self.written, self.done = threading.Event(), threading.Event()
        self.error, self.stopped, self.proc = "", False, None
        self._cmd = lambda: [
            ffmpeg, "-v", "error", "-y", "-i", str(path), "-t", str(COPY_SECONDS), "-map", "0:v:0", "-map", "0:a:0?",
            "-vf", "scale='if(gt(iw,ih),min(1920,iw),min(1080,iw))':-2", "-c:v", "libx264", "-preset", "superfast",
            "-tune", "zerolatency", "-crf", "21", "-maxrate", "12M", "-bufsize", "24M", "-g", "30", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
            "-movflags", "frag_keyframe+empty_moov+default_base_moof", "-f", "mp4", str(self.part)]
        self._ffmpeg = ffmpeg
        threading.Thread(target=self._run, daemon=True).start()

    def _call(self, cmd: list) -> None:
        with _lock:
            if self.stopped:
                raise OSError("stopped")
            self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.PIPE, creationflags=0x08000000)
        err = self.proc.communicate()[1]
        if self.proc.returncode:
            raise OSError((err.decode("utf-8", "replace").strip() or "ffmpeg lỗi")[-200:])

    def _run(self) -> None:
        tmp = self.out.with_suffix(".tmp")
        try:
            self._call(self._cmd())
            self.written.set()
            self._call([self._ffmpeg, "-v", "error", "-y", "-i", str(self.part), "-c", "copy", "-movflags", "+faststart",
                        "-f", "mp4", str(tmp)])
            tmp.replace(self.out)
        except OSError as e:
            self.error = str(e)
        finally:
            tmp.unlink(missing_ok=True)
            self.written.set()
            self.done.set()
            with _lock:
                if _conversions.get(self.key) is self and (self.error or self.out.exists()):
                    del _conversions[self.key]
            _prune()

    def stop(self) -> None:  # called with _lock held
        self.stopped = True
        if self.proc and self.proc.poll() is None:
            self.proc.kill()


_codecs: dict[str, str] = {}
_conversions: dict[str, _Conversion] = {}


def converted(path: Path) -> Path | None:
    out = preview_dir() / f"c_{_key(path)}_hd.mp4"
    if not out.exists():
        return None
    os.utime(out)
    return out


def convert(path: Path, ffmpeg: str, alone: bool = True) -> _Conversion:
    """Start (or join) the conversion. alone: the viewer has moved to this video, stop the other ones."""
    k = _key(path)
    with _lock:
        if alone:
            _stop_others(k)
        if k not in _conversions:
            _conversions[k] = _Conversion(path, ffmpeg)
        return _conversions[k]


def _stop_others(k: str = "") -> None:
    for x in [x for x in _conversions if x != k]:
        _conversions.pop(x).stop()


def stop_conversions() -> None:
    with _lock:
        _stop_others()


def live_url(conv: _Conversion) -> str:
    _Handler.live[conv.key] = conv
    return f"{_base()}/live/{conv.key}"


def preview_url(path: Path) -> str:
    """http://127.0.0.1:<port>/<random token>/<id>.mp4 - the token keeps other local pages out."""
    return f"{_base()}/{path.name}"


def _base() -> str:
    global _server
    with _lock:
        if _server is None:
            _Handler.token = secrets.token_hex(12)
            _server = _Server(("127.0.0.1", 0), _Handler)
            threading.Thread(target=_server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{_server.server_address[1]}/{_Handler.token}"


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
