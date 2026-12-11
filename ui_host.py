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
        self._import: dict = {"running": False}
        from viral.collect import Scheduler
        self._sched = Scheduler(self._mgr.store.settings)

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

    # ---- săn viral (GĐ 7)
    def _downloaded(self) -> set:
        from viral import db as vdb
        ids = self._mgr.store.history_ids("tiktok")
        ids |= {r[0] for r in vdb.connect().execute("SELECT video_id FROM downloads")}
        return ids

    def _viral_call(self, fn, *a):
        from core.errors import DownloadError
        try:
            return {"ok": True, **fn(*a)}
        except DownloadError as e:
            return {"ok": False, "error": str(e), "hint": e.user_hint}
        except Exception as e:  # keep the UI alive
            return {"ok": False, "error": f"{type(e).__name__}: {e}", "hint": ""}

    def v_overview(self) -> dict:
        from viral import collect, service
        def go():
            o = service.overview()
            o["state"] = collect.state()
            o["next_due"] = self._sched.next_due()
            o["task"] = service.task_status()
            o["import"] = dict(self._import)
            return o
        return self._viral_call(go)

    def v_list(self, f: dict) -> dict:
        from viral import service
        return self._viral_call(lambda: service.list_videos(f or {}, self._downloaded()))

    def v_detail(self, vid: str) -> dict:
        from viral import service
        return self._viral_call(lambda: service.detail(str(vid)))

    def v_hunt(self, keyword: str, mode: str = "auto", label: str = "") -> dict:
        from viral import collect
        s = self._mgr.settings
        return self._viral_call(lambda: collect.hunt(keyword, s.get("viral_region") or "VN",
                                                      int(s.get("viral_pages") or 3), label=label or None, mode=mode,
                                                      cookie=s.get("tiktok_cookie", "")))

    def v_follow(self, niche: str, tags: list) -> dict:
        from viral import collect
        return {"ok": True, "added": collect.follow(niche, list(tags or []))}

    def v_unfollow(self, niche: str) -> dict:
        from viral import collect
        return {"ok": True, "removed": collect.unfollow_niche(niche)}

    def v_watch_set(self, tag: str, enabled=None, niche=None, delete=False) -> dict:
        from viral import db as vdb
        con = vdb.connect()
        if delete:
            con.execute("DELETE FROM watch WHERE tag=?", (tag,))
        else:
            if enabled is not None:
                con.execute("UPDATE watch SET enabled=? WHERE tag=?", (int(bool(enabled)), tag))
            if niche:
                con.execute("UPDATE watch SET niche=? WHERE tag=?", (niche.strip(), tag))
        con.commit()
        return {"ok": True}

    def v_collect_now(self) -> dict:
        return {"ok": self._sched.run_now()}

    def v_import(self, path: str = "") -> dict:
        from viral import importer
        if self._import.get("running"):
            return {"ok": False, "error": "Đang nhập."}
        path = path or str(importer.DEFAULT_GUESS)

        def work():
            def prog(pct, msg):
                self._import.update(pct=pct, msg=msg)
            try:
                self._import.update(running=True, pct=0, msg="Bắt đầu…", result=None, error="")
                res = importer.import_tvv(path, prog)
                from viral import scoring
                self._import.update(msg="Đang chấm điểm…")
                scoring.refresh()
                self._import.update(result=res, msg="Xong")
            except Exception as e:
                self._import.update(error=f"{type(e).__name__}: {e}")
            finally:
                self._import["running"] = False

        threading.Thread(target=work, daemon=True).start()
        return {"ok": True, "path": path}

    def v_pick_db(self) -> str:
        if not self._window:
            return ""
        import webview
        r = self._window.create_file_dialog(webview.OPEN_DIALOG, file_types=("SQLite (*.db)",))
        return r[0] if r else ""

    def v_trends(self, kind: str = "sound", niche: str = "") -> dict:
        from viral import service, trends
        def go():
            service.ensure_scores()
            rows = trends.compute("sound" if kind == "sound" else "tag", niche=niche or "")
            return {"rows": rows[:150], "total": len(rows)}
        return self._viral_call(go)

    def v_trend_videos(self, ids: list) -> dict:
        from viral import service
        return self._viral_call(lambda: {"rows": service.videos_by_ids(list(ids or []), self._downloaded())})

    def v_leaders(self) -> dict:
        from viral import service
        return self._viral_call(lambda: {"niches": service.leaders()})

    # ideas
    def v_ideas(self, q: str = "") -> dict:
        from viral import ideas
        return self._viral_call(lambda: {"rows": ideas.all_ideas(q or "")})

    def v_idea_add(self, title: str, note: str = "", video_id: str = "", status: str = "idea") -> dict:
        from viral import ideas
        return self._viral_call(lambda: {"id": ideas.add(title, note, video_id or None,
                                                         "video" if video_id else "manual", status)})

    def v_idea_update(self, idea_id, fields: dict) -> dict:
        from viral import ideas
        return self._viral_call(lambda: ideas.update(int(idea_id), **(fields or {})) or {})

    def v_idea_delete(self, idea_id) -> dict:
        from viral import ideas
        return self._viral_call(lambda: ideas.delete(int(idea_id)) or {})

    def v_idea_toggle(self, video_id: str) -> dict:
        from viral import ideas
        return self._viral_call(lambda: {"saved": ideas.toggle_quick(str(video_id))})

    def v_ideas_export(self) -> str:
        from viral import ideas
        return ideas.export_markdown(Path(self._mgr.settings["out_dir"]).expanduser())

    # popup media
    def v_preview(self, video_id: str, url: str) -> dict:
        from viral import media
        return self._viral_call(lambda: {"src": media.preview_url(
            media.fetch_preview(str(video_id), url, self._mgr.settings.get("proxy", "")))})

    def v_comments(self, video_id: str, cursor=0) -> dict:
        from viral import media
        s = self._mgr.settings
        return self._viral_call(lambda: media.comments(str(video_id), int(cursor or 0),
                                                       s.get("tiktok_cookie", ""), s.get("viral_region") or "VN"))

    def v_task(self, enable: bool) -> dict:
        from viral import service
        return service.task_set(bool(enable), int(self._mgr.settings.get("viral_interval_min") or 120))

    def v_export(self, f: dict) -> str:
        from viral import service
        path = service.export_csv(f or {}, self._downloaded(),
                                  Path(self._mgr.settings["out_dir"]).expanduser())
        return path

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
