"""Hosts the HTML UI: a pywebview (WebView2) window, or the default browser as fallback.

The UI talks to `Api` only. In the window it goes through window.pywebview.api; in the
browser it POSTs to /api/<method> on 127.0.0.1. Both feed the same JobManager.
"""
from __future__ import annotations

import ctypes
import http.server
import json
import os
import socketserver
import subprocess
import threading
import webbrowser
from pathlib import Path

from core.jobs import JobManager
from core.store import resource_dir
from engines.base import PLATFORM_LABEL, extract_urls, find_ffmpeg, find_js_runtime

UI_DIR = resource_dir() / "ui"
APP_VERSION = "1.0.0"


def _read_clipboard() -> str:
    CF_UNICODETEXT = 13
    u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
    u32.GetClipboardData.restype = ctypes.c_void_p
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = [ctypes.c_void_p]
    k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    if not u32.OpenClipboard(None):
        return ""
    try:
        h = u32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return ""
        p = k32.GlobalLock(h)
        try:
            return ctypes.wstring_at(p) if p else ""
        finally:
            k32.GlobalUnlock(h)
    finally:
        u32.CloseClipboard()


class Api:
    def __init__(self, mgr: JobManager):
        self._mgr = mgr
        self._window = None  # set when running in pywebview
        self._last_clip = ""

    # ---- startup / state
    def init(self) -> dict:
        s = self._mgr.store.settings()
        return {
            "settings": s,
            "snapshot": self._mgr.snapshot(),
            "platforms": PLATFORM_LABEL,
            "version": APP_VERSION,
            "ffmpeg": bool(find_ffmpeg(s.get("ffmpeg_path", ""))),
            "js_runtime": bool(find_js_runtime()),
            "native_window": self._window is not None,
        }

    def poll(self, rev: int = 0) -> dict:
        return self._mgr.changes(int(rev or 0))

    # ---- jobs
    def add(self, text: str, force: bool = False) -> dict:
        urls = extract_urls(text)
        ids = self._mgr.add(urls, force=bool(force)) if urls else []
        return {"added": len(ids)}

    def pause(self, jid):
        self._mgr.pause(int(jid))

    def resume(self, jid):
        self._mgr.resume(int(jid))

    def cancel(self, jid):
        self._mgr.cancel(int(jid))

    def remove(self, jid):
        self._mgr.remove(int(jid))

    def clear_finished(self):
        self._mgr.clear_finished()

    def pause_all(self):
        for j in self._mgr.snapshot()["jobs"]:
            if j["status"] in ("queued", "running", "waiting"):
                self._mgr.pause(j["id"])

    def resume_all(self):
        for j in self._mgr.snapshot()["jobs"]:
            if j["status"] in ("paused", "failed"):
                self._mgr.resume(j["id"])

    # ---- files
    def open_file(self, path: str):
        if path and Path(path).exists():
            os.startfile(path)  # type: ignore[attr-defined]

    def reveal(self, path: str):
        p = Path(path)
        if p.exists():
            subprocess.Popen(["explorer", "/select,", str(p)])
        elif p.parent.exists():
            os.startfile(p.parent)  # type: ignore[attr-defined]

    def open_folder(self, path: str = ""):
        p = Path(path or self._mgr.settings["out_dir"]).expanduser()
        p.mkdir(parents=True, exist_ok=True)
        os.startfile(p)  # type: ignore[attr-defined]

    def pick_folder(self, initial: str = ""):
        if not self._window:
            return None
        import webview

        res = self._window.create_file_dialog(webview.FileDialog.FOLDER, directory=initial or "")
        return res[0] if res else None

    # ---- settings
    def save_settings(self, values: dict) -> dict:
        s = self._mgr.store.save_settings(values or {})
        self._mgr.apply_settings(s)
        return {"settings": s, "ffmpeg": bool(find_ffmpeg(s.get("ffmpeg_path", "")))}

    def update_ytdlp(self) -> str:
        from engines import ytdlp_engine

        return ytdlp_engine.self_update()

    def ytdlp_version(self) -> str:
        from engines import ytdlp_engine

        return ytdlp_engine.version()

    # ---- history
    def history(self, query: str = "") -> list:
        rows = self._mgr.store.history(query or "")
        for r in rows:
            r["files"] = json.loads(r["files"] or "[]")
        return rows

    def redownload(self, url: str):
        self._mgr.add([url], force=True)

    def delete_history(self, platform: str, media_id: str):
        self._mgr.store.delete_history(platform, media_id)

    # ---- clipboard (only returns text that contains links, and only once per change)
    def clipboard_links(self) -> list:
        try:
            text = _read_clipboard()
        except Exception:
            return []
        if not text or text == self._last_clip:
            return []
        self._last_clip = text
        return extract_urls(text)[:50]

    # ---- viral TikTok search
    def viral_search(self, keyword: str, region: str = "VN", cursor=0, count: int = 30,
                     mode: str = "auto", challenge_id: str = "") -> dict:
        from core.errors import DownloadError
        from engines import tiktok_search

        try:
            res = tiktok_search.search(keyword, region, cursor, count, mode,
                                       self._mgr.settings.get("tiktok_cookie", ""), challenge_id)
            return {"ok": True, **res}
        except DownloadError as e:
            return {"ok": False, "error": str(e), "hint": e.user_hint}
        except Exception as e:  # keep the UI alive
            return {"ok": False, "error": f"{type(e).__name__}: {e}", "hint": ""}

    def viral_export(self, videos: list) -> str:
        """Write the shown results to a CSV (Excel-friendly UTF-8 BOM) in the download folder."""
        import csv
        import time

        out = Path(self._mgr.settings["out_dir"]).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        path = out / f"tiktok_viral_{time.strftime('%Y%m%d_%H%M%S')}.csv"
        cols = ["url", "author", "desc", "views", "likes", "comments", "shares", "saves", "er_percent",
                "posted", "duration_s", "tags"]
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(cols)
            for v in videos or []:
                st = v.get("stats") or {}
                w.writerow([v.get("tiktokUrl"), (v.get("author") or {}).get("uniqueId"), v.get("desc"),
                            st.get("views"), st.get("likes"), st.get("comments"), st.get("shares"),
                            st.get("saves"), st.get("engagementRate"),
                            time.strftime("%Y-%m-%d", time.localtime(v.get("createTime") or 0)),
                            v.get("duration"), " ".join("#" + t for t in v.get("tags") or [])])
        return str(path)

    def open_url(self, url: str):
        if isinstance(url, str) and url.startswith("https://www.tiktok.com/"):
            webbrowser.open(url)

    def quit(self):
        if self._window:
            self._window.destroy()
        else:
            os._exit(0)


# --------------------------------------------------------------------------- browser mode
def _serve(api: Api, port: int) -> int:
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(UI_DIR), **k)

        def log_message(self, *a):
            pass

        def do_POST(self):
            name = self.path.removeprefix("/api/")
            fn = getattr(api, name, None)
            if name.startswith("_") or not callable(fn):
                self.send_error(404)
                return
            n = int(self.headers.get("Content-Length") or 0)
            args = json.loads(self.rfile.read(n) or b"[]") if n else []
            try:
                body = json.dumps(fn(*args), ensure_ascii=False).encode()
                self.send_response(200)
            except Exception as e:  # report to the page
                body = json.dumps({"error": str(e)}).encode()
                self.send_response(500)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
        daemon_threads = True

    srv = Server(("127.0.0.1", port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


def start(browser: bool = False, port: int = 0) -> int:
    api = Api(JobManager())
    if not browser:
        try:
            import webview

            # A plain UI does not need a GPU process: ~100 MB less RAM in total.
            os.environ.setdefault(
                "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",
                "--disable-gpu --disable-software-rasterizer --renderer-process-limit=1 "
                "--disable-background-networking --disable-features=msSmartScreenProtection,msEdgeSidebar",
            )
            window = webview.create_window(
                "MutilDownlader", str(UI_DIR / "index.html"), js_api=api,
                width=1040, height=720, min_size=(760, 520), background_color="#0f1115",
            )
            api._window = window
            webview.start(gui="edgechromium", private_mode=False,
                          storage_path=str(Path(os.environ.get("LOCALAPPDATA", ".")) / "MutilDownlader" / "webview"))
            return 0
        except Exception as e:  # no WebView2 runtime, etc.
            print(f"WebView2 không khả dụng ({e}); chuyển sang mở trong trình duyệt.")
            api._window = None
    real_port = _serve(api, port)
    url = f"http://127.0.0.1:{real_port}/index.html?mode=browser"
    print(f"MutilDownlader đang chạy: {url}  (Ctrl+C để thoát)")
    if not os.environ.get("MDL_NO_OPEN"):
        webbrowser.open(url)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    return 0
