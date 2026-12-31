"""Hosts the HTML UI: a pywebview (WebView2) window, or the default browser as fallback.

The UI talks to `Api` only. In the window it goes through window.pywebview.api; in the
browser it POSTs to /api/<method> on 127.0.0.1. Both feed the same JobManager.
"""
from __future__ import annotations

import ctypes
import http.server
import json
import os
import shutil
import socketserver
import subprocess
import threading
import webbrowser
from pathlib import Path

from core.jobs import JobManager
from core.store import resource_dir
from engines.base import PLATFORM_LABEL, extract_urls, find_ffmpeg, find_js_runtime

UI_DIR = resource_dir() / "ui"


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
        from core.ffmpeg import Installer
        self._ff = Installer(on_ready=self._ffmpeg_ready)
        from core.update import Updater
        self._up = Updater(quit_app=self._quit)
        from viral.collect import Scheduler
        self._ai: dict = {}
        self._sched = Scheduler(self._mgr.store.settings)
        self._mgr.on_done = self._queue_done

    # ---- startup / state
    def init(self) -> dict:
        from core import update, version
        s = self._mgr.store.settings()
        return {
            "settings": s,
            "snapshot": self._mgr.snapshot(),
            "platforms": PLATFORM_LABEL,
            "version": version.info(),
            "updated": update.result(),
            "can_update": update.supported(),
            "ffmpeg": self.ffmpeg_state(),
            "js_runtime": bool(find_js_runtime()),
            "native_window": self._window is not None,
        }

    def _queue_done(self, n: dict) -> None:
        from core import notify_win
        msg = notify_win.summary(n, self._mgr.settings.get("lang", "vi"))
        if msg and self._window is not None and self._mgr.settings.get("notify_done", True):
            notify_win.show(self._window.native, *msg)

    def poll(self, rev: int = 0) -> dict:
        return self._mgr.changes(int(rev or 0))

    # ---- jobs
    def add(self, text: str, force: bool = False, project: str = "") -> dict:
        from core import projects
        urls = extract_urls(text)
        name = projects.clean_name(project, projects.names(self._mgr))
        ids = self._mgr.add(urls, force=bool(force), project=name) if urls else []
        return {"added": len(ids)}

    def list_channel(self, url: str, limit: int = 100) -> dict:
        """Videos of a channel / playlist / TikTok profile, newest first, with an 'already downloaded' flag."""
        from engines import listing
        try:
            r = listing.list_videos(url, self._mgr.settings, int(limit or 100))
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e) or type(e).__name__}
        by: dict[str, list] = {}
        for it in r["items"]:
            by.setdefault(it["platform"], []).append(it["id"])
        done = {p: self._mgr.store.downloaded_ids(p, ids) for p, ids in by.items()}
        for it in r["items"]:
            it["done"] = it["id"] in done.get(it["platform"], ())
        return {"ok": True, **r}

    def link_kind(self, text: str) -> dict:
        from engines import listing
        urls = extract_urls(text or "")
        return {"collections": [u for u in urls if listing.kind(u)], "count": len(urls)}

    def pause(self, jid):
        self._mgr.pause(int(jid))

    def resume(self, jid):
        self._mgr.resume(int(jid))

    def cancel(self, jid):
        self._mgr.cancel(int(jid))

    # ---- trash: everything the user deletes goes through here; each returns the entries made, for "Hoàn tác"
    def remove(self, jid) -> dict:
        from core import trash
        return {"ids": trash.drop_jobs(self._mgr, [int(jid)])}

    def clear_finished(self) -> dict:
        from core import trash
        return {"ids": trash.drop_finished(self._mgr)}

    def delete_videos(self, items: list, sure: bool = False) -> dict:
        """List and history entries together with their files."""
        from core import capcut, trash
        used = {} if sure else capcut.used_in(trash.files_of(self._mgr, items))
        if used:
            return {"linked": len(used), "in": sorted({n for v in used.values() for n in v})}
        return trash.drop_videos(self._mgr, items)

    def trash_list(self) -> dict:
        from core import trash
        return trash.listing(self._mgr)

    def trash_restore(self, ids: list) -> dict:
        from core import trash
        return trash.restore(self._mgr, [int(i) for i in ids or []])

    def trash_purge(self, ids: list) -> dict:
        from core import trash
        return trash.purge(self._mgr, [int(i) for i in ids or []])

    def pause_all(self):
        for j in self._mgr.snapshot()["jobs"]:
            if j["status"] in ("queued", "running", "waiting"):
                self._mgr.pause(j["id"])

    def resume_all(self):
        for j in self._mgr.snapshot()["jobs"]:
            if j["status"] in ("paused", "failed"):
                self._mgr.resume(j["id"])

    # ---- many videos at once, projects
    def projects(self) -> list:
        from core import projects
        return projects.names(self._mgr)

    def capcut_used(self, paths: list) -> dict:
        from core import capcut
        return capcut.used_in(paths)

    def _breaks_capcut(self, items: list, project: str) -> dict | None:
        """CapCut finds its media by path: moving a file it uses must be confirmed."""
        from core import capcut, projects
        used = capcut.used_in(projects.would_move(self._mgr, items, project))
        return {"linked": len(used), "in": sorted({n for v in used.values() for n in v})} if used else None

    def assign_project(self, items: list, project: str, sure: bool = False) -> dict:
        from core import projects
        ask = None if sure else self._breaks_capcut(items, project)
        if ask:
            return ask
        return projects.assign(self._mgr, items, project)

    def create_project(self, name: str) -> dict:
        from core import projects
        return projects.create(self._mgr, name)

    def rename_project(self, old: str, new: str, sure: bool = False) -> dict:
        from core import capcut, projects
        used = {} if sure else capcut.used_in(projects.files_in(self._mgr, old))
        if used:
            return {"linked": len(used), "in": sorted({n for v in used.values() for n in v})}
        r = projects.rename(self._mgr, old, new)
        return r if "error" in r else {**r, "settings": self._mgr.store.settings()}

    def to_capcut(self, items: list, project: str = "", sure: bool = False) -> dict:
        """New CapCut project with these videos, in the order given. project: move them there first."""
        from core import capcut, projects
        if not capcut.drafts_dir():
            return capcut.create([], "", "")
        ask = self._breaks_capcut(items, project) if project.strip() and not sure else None
        if ask:
            return ask
        moved = projects.assign(self._mgr, items, project) if project.strip() else {}
        ts = projects._targets(self._mgr, items)  # after the move: CapCut links to where the files are now
        name = moved.get("project") or next((t["project"] for t in ts if t["project"]), "")
        r = capcut.create([f for t in ts for f in t["files"]], name, find_ffmpeg(self._mgr.settings.get("ffmpeg_path", "")))
        if "error" not in r:
            r["running"] = capcut.is_running()
            r["opened"] = not r["running"] and capcut.launch()
        r["not_moved"] = moved.get("busy", 0) + moved.get("locked", 0)
        return r

    def copy_files(self, items: list, dest: str) -> dict:
        from core import projects
        return projects.copy_to(self._mgr, items, dest)

    def redownload_many(self, items: list) -> int:
        from core import projects
        return projects.redownload(self._mgr, items)

    def remove_many(self, items: list) -> dict:
        from core import trash
        items = items or []
        return {"ids": trash.drop_jobs(self._mgr, [it["id"] for it in items if it.get("id") is not None])
                + trash.drop_history(self._mgr, [it for it in items if it.get("id") is None])}

    # "Đã dùng": set by hand only. A video marked under Kênh tôi (per channel) counts as used here too.
    def used_videos(self) -> dict:
        """{"platform/media id": time marked}"""
        from viral import suggest
        out = {f"{p}/{v}": ts for p, v, ts in suggest.used_anywhere()}
        out.update({f"{r['platform']}/{r['media_id']}": r["ts"] for r in self._mgr.store.used()})
        return out

    def mark_used(self, items: list, on: bool = True) -> dict:
        from core import projects
        from viral import suggest
        n = skipped = 0
        for t in projects._targets(self._mgr, items):
            if not t["mid"] or (t["job"] and t["job"].status not in ("done", "skipped")):
                skipped += 1
                continue
            self._mgr.store.mark_used(t["platform"], t["mid"], bool(on))
            if not on:
                suggest.unmark_everywhere(t["mid"])
            n += 1
        return {"n": n, "skipped": skipped, "used": self.used_videos()}

    def missing(self, paths: list) -> list:
        from core import projects
        return projects.missing(paths)

    # ---- built-in player
    def play(self, item: dict, index: int = 0, mode: str = "raw") -> dict:
        """Address of a downloaded file. mode:
        raw      the file itself
        auto     a converted copy when it is H.265 (watchable while it is being made: live)
        copy     the same, whatever the format
        wait     the finished copy
        prepare  like auto, for the next video: leaves the current conversion running"""
        from core import projects
        from viral import media
        t = next(iter(projects._targets(self._mgr, [item])), None)
        files = t["files"] if t else []
        f = Path(files[int(index)]) if 0 <= int(index) < len(files) else None
        if not f or not f.is_file():
            return {"ok": False, "gone": True, "error": "File không còn ở chỗ cũ."}
        ff = find_ffmpeg(self._mgr.settings.get("ffmpeg_path", ""))
        if mode == "raw" or not (mode in ("copy", "wait") or (ff and media.video_codec(f, ff) == "hevc")):
            return {"ok": True, "src": media.local_url(f), "copy": False}
        if not ff:
            return {"ok": False, "error": "Video dạng H.265, cần ffmpeg để xem trong app."}
        done = media.converted(f)
        if not done:
            conv = media.convert(f, ff, alone=mode != "prepare")
            if mode != "wait":
                return {"ok": True, "src": media.live_url(conv), "copy": True, "live": True}
            conv.done.wait(600)
            done = media.converted(f)
            if not done:
                return {"ok": False, "error": f"Không chuyển đổi được video: {conv.error}"}
        return {"ok": True, "src": media.preview_url(done), "copy": True}

    def play_stop(self) -> None:
        from viral import media
        media.stop_conversions()

    # ---- disk space
    def disk(self) -> dict:
        """Space on the drive that downloads go to."""
        p = Path(self._mgr.settings["out_dir"]).expanduser()
        while not p.exists() and p != p.parent:
            p = p.parent
        try:
            u = shutil.disk_usage(p)
        except OSError:  # drive unplugged
            return {}
        return {"drive": p.drive, "free": u.free, "total": u.total}

    def space(self) -> dict:
        """What takes up room, for the clean-up window."""
        from core import trash
        from core.store import data_dir
        from viral import media
        used, seen, total, done = self.used_videos(), set(), [0, 0], [0, 0]
        for h in self._mgr.store.history(limit=1_000_000):
            size = 0
            for f in json.loads(h["files"] or "[]"):
                try:
                    if f not in seen:
                        size += os.path.getsize(f)
                        seen.add(f)
                except OSError:
                    pass
            if size:
                total[0] += 1
                total[1] += size
                if f"{h['platform']}/{h['media_id']}" in used:
                    done[0] += 1
                    done[1] += size
        rows = trash.listing(self._mgr)["rows"]
        return {"disk": self.disk(), "videos": total, "used": done, "trash": [len(rows), sum(r["size"] for r in rows if r["file"])],
                "preview": media.preview_size(), "preview_drive": data_dir().drive}

    def clean(self, what: list) -> dict:
        from core import trash
        from viral import media
        before = self.space()
        left = 0
        if "preview" in what:
            media.stop_conversions()
            left += media.clear_previews()
        if "trash" in what:
            left += trash.purge(self._mgr)["failed"]
        after = self.space()
        return {"freed": before["preview"] - after["preview"] + before["trash"][1] - after["trash"][1], "left": left}

    # ---- files
    def open_file(self, path: str) -> bool:
        if not path or not Path(path).exists():
            return False
        os.startfile(path)  # type: ignore[attr-defined]
        return True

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
        return {"settings": s, "ffmpeg": self.ffmpeg_state()}

    # ---- ffmpeg: found on the PC, or installed by the button
    def ffmpeg_state(self) -> dict:
        from core import ffmpeg
        path = ffmpeg.find(self._mgr.settings.get("ffmpeg_path", ""), fresh=True)
        return {**self._ff.state, "path": path or "", "version": ffmpeg.VERSION, "size": ffmpeg.SIZE}

    def ffmpeg_install(self) -> dict:
        self._ff.start()
        return dict(self._ff.state)

    def ffmpeg_cancel(self) -> None:
        self._ff.cancel()

    def ffmpeg_progress(self) -> dict:
        return dict(self._ff.state)

    def _ffmpeg_ready(self) -> None:
        threading.Thread(target=self._mgr.save_missing_thumbs, daemon=True).start()

    # ---- new version of the app
    def update_check(self, by_hand: bool = False) -> dict:
        if not by_hand and not self._mgr.settings.get("update_check", True):
            return {"new": None, "error": ""}
        return {**self._up.check(), "skip": self._mgr.settings.get("update_skip") or 0}

    def update_start(self) -> dict:
        self._up.start()
        return dict(self._up.state)

    def update_cancel(self) -> None:
        self._up.cancel()

    def update_progress(self) -> dict:
        return dict(self._up.state)

    def _quit(self) -> None:
        """Unfinished downloads go on by themselves at the next start."""
        def now():
            if self._window is not None:
                threading.Timer(3, os._exit, (0,)).start()  # in case the window does not go
                self._window.destroy()
            os._exit(0)
        threading.Timer(1, now).start()

    def update_ytdlp(self) -> str:
        from engines import ytdlp_engine

        return ytdlp_engine.self_update()

    def ytdlp_version(self) -> str:
        from engines import ytdlp_engine

        return ytdlp_engine.version()

    # ---- history
    def history(self, query: str = "") -> list:
        rows = self._mgr.store.history(query or "", limit=2000)
        for r in rows:
            r["files"] = json.loads(r["files"] or "[]")
        return rows

    def thumb(self, platform: str, media_id: str) -> str:
        """Saved cover picture as a data: URI ('' when there is none)."""
        from core import thumbs
        p = self._mgr.thumb_file(platform, media_id)
        return thumbs.data_uri(p) if p else ""

    def frame_size(self, path: str) -> list:
        """[width, height] of a downloaded file, [] when it has no picture."""
        return list(self._mgr.frame_size(path) or [])

    def redownload(self, url: str):
        self._mgr.add([url], force=True)

    def delete_history(self, platform: str, media_id: str) -> dict:
        from core import trash
        return {"ids": trash.drop_history(self._mgr, [{"p": platform, "m": media_id}])}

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
        ids = self._mgr.store.history_ids("tiktok") | self._mgr.store.history_ids("youtube")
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
        if mode == "youtube":
            from viral import scoring, youtube
            def go():
                q = keyword.strip().lstrip("#")
                try:
                    n = youtube.hunt(s, q, label or q)
                except youtube.YtError as e:
                    from core.errors import DownloadError
                    raise DownloadError(str(e)) from e
                scoring.refresh()
                return {"keyword": q, "niche": label or q, "count": n, "tags_done": [], "errors": [], "related": [],
                        "platform": "youtube", "quota": youtube.quota_used()}
            return self._viral_call(go)
        return self._viral_call(lambda: collect.hunt(keyword, s.get("viral_region") or "VN",
                                                      int(s.get("viral_pages") or 3), label=label or None, mode=mode,
                                                      cookie=s.get("tiktok_cookie", "")))

    def v_follow(self, niche: str, tags: list, region=None) -> dict:
        """region None = from a hunt (keeps the niche's country); a string = the watch box, which is checked."""
        from viral import collect
        if region is not None:
            for t in tags or []:
                err = collect.check_add(niche, t, region)
                if err:
                    return {"ok": False, "error": err}
        return {"ok": True, "added": collect.follow(niche, list(tags or []), region)}

    def v_niche_region(self, niche: str, region: str = "") -> dict:
        from viral import collect, scoring
        n = collect.set_niche_region(niche, region)
        scoring.refresh()  # its videos move to (or back from) that country's ranking now
        return {"ok": True, "changed": n}

    def v_unfollow(self, niche: str) -> dict:
        from viral import collect
        return {"ok": True, "removed": collect.unfollow_niche(niche)}

    # ---- "Theo dõi tự động" page (viral/watch.py)
    def v_w_list(self) -> dict:
        from viral import watch
        return {"ok": True, "niches": watch.overview(), "home": self._mgr.settings.get("viral_region") or "VN",
                "pages": self._mgr.settings.get("viral_pages") or 3}

    def v_w_add(self, niche: str, text: str, region: str = "") -> dict:
        from viral import watch
        return watch.add_tags(niche, text, region)

    def v_w_rename(self, old: str, new: str) -> dict:
        from viral import watch
        return watch.rename(old, new)

    def v_w_enable(self, niche: str, enabled: bool) -> dict:
        from viral import watch
        watch.set_enabled(niche, enabled)
        return {"ok": True}

    def v_w_delete(self, niche: str) -> dict:
        from viral import collect
        return {"ok": True, "removed": collect.unfollow_niche(niche)}

    def v_w_move(self, tag: str, niche: str) -> dict:
        from viral import scoring, watch
        r = watch.move_tag(tag, niche)
        scoring.refresh()  # the videos may have changed country
        return r

    def v_w_suggest(self, niche: str) -> dict:
        from viral import watch
        return self._viral_call(watch.suggest, niche)

    def v_w_online(self, seed: str, region: str = "") -> dict:
        from viral import watch
        return self._viral_call(watch.suggest_online, seed, region or self._mgr.settings.get("viral_region") or "VN")

    def v_w_sizes(self, tags: list) -> dict:
        from viral import watch
        return self._viral_call(watch.sizes, list(tags or []), self._mgr.settings.get("viral_region") or "VN")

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
        def go():
            from core import trash
            row = ideas.delete(int(idea_id))
            return {"ids": [trash.drop_idea(self._mgr, row)] if row else []}
        return self._viral_call(go)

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

    # ---- GĐ 7c: Telegram / YouTube / AI
    def v_tg_setup(self, token: str) -> dict:
        from viral import notify
        def go():
            tok = (token or "").strip() or self._mgr.store.settings().get("tg_token", "")
            try:
                r = notify.setup(tok)
            except notify.TgError as e:
                return {"ok": False, "error": str(e)}
            # a token typed in Settings is saved there; one from .env stays only in .env
            self._mgr.store.save_settings({"tg_chat": r["chat"], **({"tg_token": tok} if (token or "").strip() else {})})
            self._mgr.apply_settings(self._mgr.store.settings())
            return r
        return self._viral_call(go)

    def v_tg_test(self, what: str = "digest") -> dict:
        from viral import notify, service
        s = self._mgr.settings
        def go():
            if not (s.get("tg_token") and s.get("tg_chat")):
                return {"ok": False, "error": "Chưa kết nối Telegram."}
            service.ensure_scores()
            try:
                if what == "hot":
                    rows = notify.hot_candidates({**s, "tg_max_per_run": 1}) or \
                        notify._rows("1=1", (), "s.score DESC", 1)
                    notify.send(s, "🧪 <b>Tin thử</b>\n" + notify.video_message(rows[0]), photo=rows[0].get("cover_url"))
                elif what == "mine":
                    if not notify.send_channel_digests(s, log=lambda *_: None):
                        return {"ok": False, "error": "Chưa có kênh nào ở tab 📈 Kênh tôi."}
                else:
                    notify.maybe_digest(s, log=lambda *_: None, force=True)
            except notify.TgError as e:
                return {"ok": False, "error": str(e)}
            return {}
        return self._viral_call(go)

    def open_env(self) -> dict:
        from core.store import ensure_env
        p = ensure_env()
        try:
            os.startfile(str(p))  # Notepad / the default editor for .env
        except OSError:
            subprocess.Popen(["notepad.exe", str(p)])
        return {"ok": True, "path": str(p)}

    def v_yt_status(self) -> dict:
        from viral import db as vdb, youtube
        return self._viral_call(lambda: {"quota": youtube.quota_used(), "limit": youtube.DAILY_LIMIT,
                                         "videos": vdb.connect().execute(
                                             "SELECT count(*) FROM videos WHERE platform='youtube'").fetchone()[0]})

    def v_yt_test(self, key: str = "") -> dict:
        from viral import youtube
        def go():
            yt = youtube.YouTube(key or self._mgr.settings.get("yt_key", ""))
            try:
                items = yt.most_popular(self._mgr.settings.get("viral_region") or "VN")
            except youtube.YtError as e:
                return {"ok": False, "error": str(e)}
            return {"shorts": sum(map(youtube.is_short, items)), "total": len(items), "quota": youtube.quota_used()}
        return self._viral_call(go)

    def v_ai_get(self, video_id: str) -> dict:
        from viral import ai
        job = self._ai.get(str(video_id)) or {}
        return {"ok": True, "saved": ai.saved(str(video_id)), "job": {k: v for k, v in job.items() if k != "thread"},
                "model": self._mgr.settings.get("ai_model") or "claude-opus-5-5", "models": ai.MODELS}

    def v_ai_start(self, video_id: str, force: bool = False) -> dict:
        from viral import ai
        vid = str(video_id)
        if (self._ai.get(vid) or {}).get("running"):
            return {"ok": True}
        job = self._ai[vid] = {"running": True, "msg": "Bắt đầu…", "error": "", "done": False}
        s = dict(self._mgr.settings)

        def work():
            try:
                ai.analyze(vid, s, force=bool(force), log=lambda m: job.update(msg=m))
                job["done"] = True
            except Exception as e:  # noqa: BLE001
                job["error"] = str(e) or type(e).__name__
            finally:
                job["running"] = False

        threading.Thread(target=work, daemon=True).start()
        return {"ok": True}

    def v_script_get(self, video_id: str) -> dict:
        from viral import script
        job = (self.__dict__.setdefault("_script", {})).get(str(video_id)) or {}
        s = self._mgr.settings
        return {"ok": True, "scripts": script.for_video(str(video_id)), "job": dict(job),
                "has_profile": bool((s.get("my_channel") or "").strip()),
                "model": s.get("script_model") or s.get("ai_model") or "claude-opus-5-5", "models": script.ai.MODELS}

    def v_script_start(self, video_id: str) -> dict:
        from viral import script
        jobs = self.__dict__.setdefault("_script", {})
        vid = str(video_id)
        if (jobs.get(vid) or {}).get("running"):
            return {"ok": True}
        job = jobs[vid] = {"running": True, "msg": "Bắt đầu…", "error": ""}
        s = dict(self._mgr.settings)

        def work():
            try:
                script.write(vid, s, log=lambda m: job.update(msg=m))
            except Exception as e:  # noqa: BLE001
                job["error"] = str(e) or type(e).__name__
            finally:
                job["running"] = False

        threading.Thread(target=work, daemon=True).start()
        return {"ok": True}

    def v_channel_profile(self, url: str) -> dict:
        from viral import script
        try:
            r = script.channel_profile(self._mgr.settings, url or "")
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}
        return {"ok": True, **r}

    def my_overview(self) -> dict:
        from viral import mychannel
        s = self._mgr.settings
        mychannel._migrate(s)
        return {"ok": True, "has_key": bool(s.get("yt_key")), "channels": mychannel.overview(),
                "profile_url": s.get("my_channel_url") or ""}

    def my_add(self, url: str) -> dict:
        from viral import mychannel
        s = self._mgr.settings
        try:
            r = mychannel.add(s, url)
            mychannel.sync_all(s, log=lambda *_: None, force=True, only=r["id"])
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e) or type(e).__name__}
        return {"ok": True, **r}

    def my_remove(self, channel_id: str) -> dict:
        from viral import mychannel
        mychannel.remove(str(channel_id))
        return {"ok": True}

    def my_suggest(self, channel_id: str, show_used: bool = False, only: str = "") -> dict:
        from viral import suggest
        return {"ok": True, **suggest.suggestions(str(channel_id), self._downloaded(), show_used=bool(show_used),
                                                  only=str(only or "") or None,
                                                  used_files={r["media_id"] for r in self._mgr.store.used()})}

    def my_kw(self, channel_id: str, query: str, add: bool = True) -> dict:
        from viral import suggest
        try:
            (suggest.add_keyword if add else suggest.remove_keyword)(str(channel_id), str(query))
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        return {"ok": True}

    def my_used(self, channel_id: str, video_id: str, used: bool = True) -> dict:
        from viral import suggest
        suggest.mark_used(str(channel_id), str(video_id), bool(used))
        if not used:  # it may have been marked in the download list instead
            for p in ("tiktok", "youtube"):
                self._mgr.store.mark_used(p, str(video_id), False)
        return {"ok": True, "used": self.used_videos()}

    def my_search(self, channel_id: str) -> dict:
        from viral import mychannel, suggest
        s = self._mgr.settings
        if not s.get("yt_key"):
            return {"ok": False, "error": "Cần YouTube API key (Cài đặt → YouTube)."}
        ch = next((c for c in mychannel.channels() if c["id"] == channel_id), None)
        if not ch:
            return {"ok": False, "error": "Không thấy kênh"}
        logs: list[str] = []
        try:
            n = suggest.search(s, ch, log=logs.append, force=True)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e) or type(e).__name__}
        return {"ok": True, "found": n, "log": logs}

    def my_detail(self, channel_id: str, sync: bool = False) -> dict:
        from viral import mychannel
        s = self._mgr.settings
        err = ""
        if sync:
            if not s.get("yt_key"):
                return {"ok": False, "error": "Cần YouTube API key (Cài đặt → YouTube)."}
            res = mychannel.sync_all(s, log=lambda *_: None, force=True, only=str(channel_id))
            err = next((x["error"] for x in res if x.get("error")), "")
        return {"ok": True, "error": err, **mychannel.summary(str(channel_id))}

    def v_backtest(self, start: bool = False) -> dict:
        """The last backtest result + the running job's state; start=True launches a new run."""
        from viral import backtest
        job = self.__dict__.setdefault("_bt", {"running": False, "msg": "", "error": ""})
        if start and not job["running"]:
            job.update(running=True, msg="Bắt đầu…", error="")

            def work():
                try:
                    backtest.run(lambda i, n: job.update(msg=f"Chấm lại mốc {i + 1}/{n}"))
                except Exception as e:  # noqa: BLE001
                    job["error"] = str(e) or type(e).__name__
                finally:
                    job["running"] = False

            threading.Thread(target=work, daemon=True).start()
        return {"ok": True, "job": dict(job), "result": backtest.cached()}

    def open_url(self, url: str):
        if isinstance(url, str) and url.startswith(("https://www.tiktok.com/", "https://www.youtube.com/")):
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



def _drop_stale_ui_cache(store_dir: Path) -> None:
    """WebView2 keeps index.html / app.js in its HTTP cache across launches, so a new build could
    still show the old screen. When the UI files changed since the last launch, empty that cache
    (settings and local storage are kept)."""
    import hashlib
    h = hashlib.sha1()
    for f in sorted(UI_DIR.rglob("*")):
        if f.is_file():
            st = f.stat()
            h.update(f"{f.relative_to(UI_DIR)}|{st.st_size}|{int(st.st_mtime)}".encode())
    stamp, now = store_dir / "ui_stamp.txt", h.hexdigest()
    try:
        if stamp.exists() and stamp.read_text() == now:
            return
        for sub in ("Cache", "Code Cache"):
            shutil.rmtree(store_dir / "EBWebView" / "Default" / sub, ignore_errors=True)
        store_dir.mkdir(parents=True, exist_ok=True)
        stamp.write_text(now)
    except OSError:
        pass

def start(browser: bool = False, port: int = 0) -> int:
    mgr = JobManager()
    api = Api(mgr)
    threading.Thread(target=mgr.save_missing_thumbs, daemon=True).start()
    from core import trash
    trash.expire_in_background(mgr)
    from core import update
    threading.Thread(target=update.cleanup, daemon=True).start()
    if not browser:
        try:
            import webview

            # A plain UI does not need a GPU process: ~100 MB less RAM in total.
            os.environ.setdefault(
                "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",
                "--disable-gpu --disable-software-rasterizer --renderer-process-limit=1 "
                "--disable-background-networking --disable-features=msSmartScreenProtection,msEdgeSidebar",
            )
            store_dir = Path(os.environ.get("LOCALAPPDATA", ".")) / "MutilDownlader" / "webview"
            _drop_stale_ui_cache(store_dir)
            window = webview.create_window(
                "MutilDownlader", str(UI_DIR / "index.html"), js_api=api,
                width=1040, height=720, min_size=(760, 520), background_color="#0d1017",
            )
            api._window = window
            webview.start(gui="edgechromium", private_mode=False, storage_path=str(store_dir))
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
