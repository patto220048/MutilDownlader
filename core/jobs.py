"""Job queue: persistent (SQLite), N worker threads, pause/resume/cancel, change feed for the UI.

Workers block on a queue when idle, so an idle app uses no CPU.
"""
from __future__ import annotations

import json
import os
import queue
import threading
import time
import traceback
from pathlib import Path

from . import http
from .errors import Blocked, Cancelled, DownloadError
from .store import Store

ACTIVE = ("queued", "running", "waiting")


class _Job:
    """In-memory view of one job (mirrors the jobs table + live progress)."""

    def __init__(self, row: dict):
        self.id = row["id"]
        self.url = row["url"]
        self.platform = row.get("platform") or "other"
        self.status = row.get("status") or "queued"
        self.title = row.get("title") or ""
        self.thumb = row.get("thumb") or ""
        self.media_id = row.get("media_id") or ""
        self.files = json.loads(row["files"]) if row.get("files") else []
        self.error = row.get("error") or ""
        self.hint = ""
        self.force = bool(row.get("force"))
        self.project = row.get("project") or ""
        self.created = row.get("created") or time.time()
        self.done = 0
        self.total = 0
        self.speed = 0.0
        self.note = ""
        self.stop = threading.Event()
        self.stop_reason = ""

    def to_dict(self) -> dict:
        pct = (self.done * 100.0 / self.total) if self.total else (100.0 if self.status in ("done", "skipped") else 0.0)
        return {
            "id": self.id, "url": self.url, "platform": self.platform, "status": self.status,
            "title": self.title, "thumb": self.thumb, "media_id": self.media_id, "files": self.files,
            "error": self.error, "hint": self.hint, "done": self.done, "total": self.total,
            "pct": round(min(pct, 100.0), 1), "speed": self.speed, "note": self.note,
            "created": self.created, "project": self.project,
        }


class _Ctx:
    """What an engine sees while running one job."""

    def __init__(self, mgr: "JobManager", job: _Job, settings: dict):
        self.mgr, self.job, self.settings = mgr, job, settings
        self.store = mgr.store
        self.force = job.force

    def cancelled(self) -> bool:
        return self.job.stop.is_set()

    def progress(self, done: int, total: int, speed: float) -> None:
        j = self.job
        j.done, j.total, j.speed = int(done), int(total or 0), float(speed or 0)
        if j.status != "running":
            j.status = "running"
        j.note = ""
        self.mgr._touch(j)

    def status(self, text: str) -> None:
        j = self.job
        j.note = text
        j.status = "waiting" if text.startswith(("Đang nghỉ", "Chờ lượt", "Douyin từ chối")) else "running"
        self.mgr._touch(j)

    def meta(self, title: str | None = None, thumb: str | None = None, media_id: str | None = None) -> None:
        j = self.job
        fields = {}
        if title:
            j.title = fields["title"] = title
        if thumb:
            j.thumb = fields["thumb"] = thumb
        if media_id:
            j.media_id = fields["media_id"] = media_id
        if fields:
            self.store.update_job(j.id, **fields)
            self.mgr._touch(j)

    def out_dir(self, platform: str) -> Path:
        from .projects import folder

        base = folder(self.settings, platform, self.job.project)
        base.mkdir(parents=True, exist_ok=True)
        return base


class JobManager:
    def __init__(self, store: Store | None = None, resume_unfinished: bool = True):
        self.store = store or Store()
        self._jobs: dict[int, _Job] = {}
        self._lock = threading.Lock()
        self._q: queue.Queue[int] = queue.Queue()
        self._workers: list[threading.Thread] = []
        self._rev = 0
        self._changed: dict[int, int] = {}
        self._removed: dict[int, int] = {}
        self._idle = threading.Condition()
        self._probing = threading.Semaphore(3)  # a screen full of cards must not start 30 ffmpeg at once
        self.on_done = None  # called with the counts below once the queue has run empty
        self._batch: dict = {}
        self.apply_settings(self.store.settings())
        for row in (self.store.jobs() if resume_unfinished else []):
            j = _Job(row)
            if j.status in ACTIVE:  # app was closed mid-way: resume
                j.status = "queued"
                self.store.update_job(j.id, status="queued")
            self._jobs[j.id] = j
        for j in sorted(self._jobs.values(), key=lambda x: x.id):
            if j.status == "queued":
                self._q.put(j.id)

    # ---------------------------------------------------------------- settings
    def apply_settings(self, s: dict) -> None:
        self.settings = s
        http.set_proxy(s.get("proxy", ""))
        self._ensure_workers(int(s.get("concurrency") or 2))

    def _ensure_workers(self, n: int) -> None:
        n = max(1, min(n, 6))
        alive = [w for w in self._workers if w.is_alive()]
        self._workers = alive
        for _ in range(n - len(alive)):
            t = threading.Thread(target=self._worker, daemon=True)
            t.start()
            self._workers.append(t)
        self._max_running = n

    # ---------------------------------------------------------------- change feed
    def _touch(self, job: _Job) -> None:
        with self._lock:
            self._rev += 1
            self._changed[job.id] = self._rev

    def changes(self, since: int) -> dict:
        with self._lock:
            ids = [i for i, r in self._changed.items() if r > since]
            removed = [i for i, r in self._removed.items() if r > since]
            jobs = [self._jobs[i].to_dict() for i in ids if i in self._jobs]
            return {"rev": self._rev, "jobs": jobs, "removed": removed}

    def snapshot(self) -> dict:
        with self._lock:
            return {"rev": self._rev, "jobs": [j.to_dict() for j in sorted(
                self._jobs.values(), key=lambda x: x.id, reverse=True)]}

    def busy(self) -> bool:
        return any(j.status in ACTIVE for j in self._jobs.values())

    # ---------------------------------------------------------------- commands
    def add(self, urls: list[str], force: bool = False, project: str = "") -> list[int]:
        from engines.base import detect_platform

        ids = []
        active = {j.url for j in self._jobs.values() if j.status in ACTIVE}
        for u in urls:
            if u in active:  # same link already queued or running
                continue
            active.add(u)
            platform = detect_platform(u)
            jid = self.store.add_job(u, platform, force, project)
            row = {"id": jid, "url": u, "platform": platform, "status": "queued", "force": force, "project": project}
            j = _Job(row)
            with self._lock:
                self._jobs[jid] = j
            self._touch(j)
            self._q.put(jid)
            ids.append(jid)
        return ids

    def pause(self, jid: int) -> None:
        j = self._jobs.get(jid)
        if j and j.status in ACTIVE:
            j.stop_reason = "paused"
            j.stop.set()
            if j.status == "queued":
                self._set(j, "paused")

    def resume(self, jid: int) -> None:
        j = self._jobs.get(jid)
        if j and j.status in ("paused", "failed", "cancelled"):
            j.stop = threading.Event()
            j.error = j.hint = ""
            self._set(j, "queued", error="")
            self._q.put(jid)

    def cancel(self, jid: int) -> None:
        j = self._jobs.get(jid)
        if not j:
            return
        if j.status in ACTIVE:
            j.stop_reason = "cancelled"
            j.stop.set()
            if j.status == "queued":
                self._set(j, "cancelled")
        elif j.status in ("paused",):
            self._set(j, "cancelled")

    def remove(self, jid: int) -> None:
        j = self._jobs.get(jid)
        if not j:
            return
        if j.status in ACTIVE:
            self.cancel(jid)
        with self._lock:
            self._jobs.pop(jid, None)
            self._rev += 1
            self._removed[jid] = self._rev
        self.store.delete_job(jid)

    def put_back(self, row: dict) -> None:
        """An entry restored from the trash (its row is in the database already)."""
        j = _Job(row)
        with self._lock:
            self._jobs[j.id] = j
            self._removed.pop(j.id, None)
        self._touch(j)

    def wait_all(self, poll: float = 0.5) -> None:
        while self.busy():
            time.sleep(poll)

    # ---------------------------------------------------------------- worker
    def _set(self, j: _Job, status: str, **fields) -> None:
        j.status = status
        self.store.update_job(j.id, status=status, **fields)
        self._touch(j)

    def _batch_end(self, quiet: bool = False) -> None:
        """After a job ended: when it was the last one, report the whole batch once. quiet: the user stopped it."""
        with self._lock:
            if not self._batch or self.busy():
                return
            n, self._batch = self._batch, {}
        if self.on_done and not quiet:
            try:
                self.on_done(n)
            except Exception:  # noqa: BLE001 - never stop a worker for a notification
                traceback.print_exc()

    def _count(self, what: str, title: str = "") -> None:
        with self._lock:
            self._batch[what] = self._batch.get(what, 0) + 1
            if title:
                self._batch["title"] = title

    def _worker(self) -> None:
        while True:
            jid = self._q.get()
            j = self._jobs.get(jid)
            if not j or j.status != "queued":
                self._batch_end(quiet=True)
                continue
            if j.stop.is_set():
                self._set(j, "paused" if j.stop_reason == "paused" else "cancelled")
                continue
            self._run(j)

    def _run(self, j: _Job) -> None:
        j.note, j.error, j.hint = "Đang bắt đầu…", "", ""
        j.done = j.total = 0
        self._set(j, "running")
        ctx = _Ctx(self, j, dict(self.settings))
        try:
            result = route(j.url, j.platform, ctx)
        except Cancelled:
            self._set(j, "paused" if j.stop_reason == "paused" else "cancelled")
            j.note = ""
            self._batch_end(quiet=True)
            return
        except DownloadError as e:
            j.error, j.hint, j.note = str(e)[:500], e.user_hint, ""
            self._count("failed")
            self._set(j, "failed", error=j.error)
            self._batch_end()
            return
        except Exception as e:  # unexpected: keep the app alive, show the reason
            traceback.print_exc()
            j.error, j.note = f"{type(e).__name__}: {e}"[:500], ""
            self._count("failed")
            self._set(j, "failed", error=j.error)
            self._batch_end()
            return
        j.files = result.get("files") or []
        j.title = result.get("title") or j.title
        j.thumb = result.get("thumb") or j.thumb
        j.media_id = result.get("media_id") or j.media_id
        j.note = "Đã tải trước đó, bỏ qua" if result.get("skipped") else ""
        if not result.get("skipped") and j.media_id:
            self.store.add_history(j.platform, j.media_id, j.url, j.title, j.thumb, j.files, j.project)
            self._refresh_lost(j)
        elif result.get("skipped") and j.media_id:  # it stays where it was downloaded the first time
            prev = self.store.in_history(j.platform, j.media_id) or {}
            if j.project and prev.get("project", "") != j.project:
                j.note += " (chưa chuyển vào dự án)"
            j.project = prev.get("project") or ""
        self._count(*(("skipped",) if result.get("skipped") else ("done", j.title)))
        self._set(j, "skipped" if result.get("skipped") else "done",
                  files=j.files, title=j.title, thumb=j.thumb, media_id=j.media_id, project=j.project)
        if j.media_id:  # the picture link expires: keep a copy, without holding up the next download
            threading.Thread(target=self.thumb_file, args=(j.platform, j.media_id), daemon=True).start()
        self._batch_end()

    def _refresh_lost(self, j: _Job) -> None:
        """Older list entries of a video whose file was gone point at the new download."""
        for o in list(self._jobs.values()):
            if (o is not j and (o.platform, o.media_id) == (j.platform, j.media_id) and o.status in ("done", "skipped")
                    and not any(os.path.exists(f) for f in o.files)):
                o.files, o.project = list(j.files), j.project
                self.store.update_job(o.id, files=o.files, project=o.project)
                self._touch(o)

    # ---------------------------------------------------------------- cover pictures
    def thumb_file(self, platform: str, media_id: str) -> Path | None:
        from . import thumbs
        from engines.base import find_ffmpeg

        h = self.store.in_history(platform, media_id)
        if h:
            url, files = h["thumb"], json.loads(h["files"] or "[]")
        else:
            j = next((x for x in list(self._jobs.values()) if x.platform == platform and x.media_id == media_id), None)
            t = None if j else self.store.trash_find(platform, media_id)
            if t:
                d = json.loads(t["data"])
                rec = d.get("history") or next(iter(d.get("jobs") or []), {})
                url, files = rec.get("thumb") or "", [m["to"] for m in json.loads(t["files"] or "[]")]
            elif j:
                url, files = j.thumb, j.files
            else:
                return None
        return thumbs.ensure(self.store.path.parent / "thumbs", platform, media_id, url, files,
                             find_ffmpeg(self.settings.get("ffmpeg_path", "")))

    def frame_size(self, path: str) -> tuple[int, int] | None:
        """(width, height) measured from the file itself, once per file. None for sound or a missing file."""
        from .capcut import probe
        from engines.base import find_ffmpeg

        try:
            mtime = os.path.getmtime(path)
        except (OSError, TypeError):
            return None
        known = self.store.dims(path, mtime)
        if known:
            return known
        ffmpeg = find_ffmpeg(self.settings.get("ffmpeg_path", ""))
        if not ffmpeg:
            return None
        with self._probing:
            i = probe(Path(path), ffmpeg)
        if not (i["w"] and i["h"]):
            return None
        self.store.set_dims(path, mtime, i["w"], i["h"])
        return i["w"], i["h"]

    def save_missing_thumbs(self) -> None:
        """Older downloads, one by one: their links are still dying and their files may be deleted later."""
        for h in self.store.history(limit=2000):
            try:
                self.thumb_file(h["platform"], h["media_id"])
            except Exception:  # noqa: BLE001 - a picture is never worth an error
                traceback.print_exc()


def route(url: str, platform: str, ctx) -> dict:
    """Pick the engine. Douyin: native engine, yt-dlp (with browser cookies) as fallback."""
    if platform == "douyin":
        from engines.douyin import engine as douyin

        try:
            return douyin.run(url, ctx)
        except Blocked:
            if not ctx.settings.get("cookie_browser"):
                raise
            ctx.status("Chuyển sang yt-dlp với cookie trình duyệt…")
    from engines import ytdlp_engine

    return ytdlp_engine.run(url, ctx, platform)


def open_path(path: str) -> None:
    os.startfile(path)  # type: ignore[attr-defined]
