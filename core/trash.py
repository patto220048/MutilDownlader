"""Trash: what the user deletes is kept here until it is restored, deleted for good, or trash_days old.

One entry = {"history": row or None, "jobs": [rows], "idea": row or None} and the files that were moved, as
[{"from": where it was, "to": where it is now}]. Files go to a hidden folder on their own drive, so that moving
them takes no time and no extra space. An entry is written before anything is moved: after a crash every file is
either still in its place or named by an entry.
"""
from __future__ import annotations

import ctypes
import json
import os
import threading
import time
import uuid
from pathlib import Path

from .jobs import ACTIVE, _Job
from .projects import _free, _is_album, _lock, _move, _targets

DIR = ".mdl-trash"


def _box(mgr, first: Path) -> Path:
    """A new folder for the files of one entry, on the drive of its first file."""
    out = Path(mgr.settings["out_dir"]).expanduser()
    root = (out if out.anchor.casefold() == first.anchor.casefold() else first.parent) / DIR
    if not root.is_dir():
        root.mkdir(parents=True, exist_ok=True)
        try:
            ctypes.windll.kernel32.SetFileAttributesW(str(root), 2)  # hidden
        except (AttributeError, OSError):
            pass
    return root / uuid.uuid4().hex[:12]


def _rmdir(p: Path) -> None:
    try:
        p.rmdir()  # only goes when it is empty
    except OSError:
        pass


# ---------------------------------------------------------------- into the trash
def drop_jobs(mgr, ids: list[int]) -> list[int]:
    """List entries only; their files and the history stay."""
    out = []
    for jid in ids:
        j = mgr._jobs.get(int(jid))
        if not j:
            continue
        mgr.cancel(j.id)
        row = mgr.store.job_row(j.id)
        if row:
            if row["status"] in (*ACTIVE, "paused"):
                row["status"] = "cancelled"
            out.append(mgr.store.trash_add("job", j.title or j.url, j.platform, j.media_id, {"jobs": [row]}))
        mgr.remove(j.id)
    return out


def drop_finished(mgr) -> list[int]:
    return drop_jobs(mgr, [j.id for j in list(mgr._jobs.values()) if j.status in ("done", "skipped", "cancelled", "failed")])


def drop_history(mgr, items: list[dict]) -> list[int]:
    out = []
    for it in items:
        h = mgr.store.in_history(it.get("p", ""), it.get("m", ""))
        if h:
            out.append(mgr.store.trash_add("hist", h["title"] or h["url"], h["platform"], h["media_id"], {"history": h}))
            mgr.store.delete_history(h["platform"], h["media_id"])
    return out


def drop_idea(mgr, idea: dict) -> int:
    return mgr.store.trash_add("idea", idea.get("title") or "", "", "", {"idea": idea})


def _records(mgr, t: dict) -> tuple[dict | None, list]:
    """Everything the app knows about this video: its history row and all its finished list entries."""
    h = mgr.store.in_history(t["platform"], t["mid"]) if t["mid"] else None
    jobs = [j for j in list(mgr._jobs.values()) if j is t["job"] or (
        t["mid"] and (j.platform, j.media_id) == (t["platform"], t["mid"]) and j.status in ("done", "skipped"))]
    return h, jobs


def files_of(mgr, items: list[dict]) -> list[str]:
    out: dict[str, None] = {}
    for t in _targets(mgr, items):
        h, jobs = _records(mgr, t)
        for f in [*t["files"], *(json.loads(h["files"] or "[]") if h else []), *(f for j in jobs for f in j.files)]:
            if os.path.isfile(f):
                out[f] = None
    return list(out)


def drop_videos(mgr, items: list[dict]) -> dict:
    """The videos with their files. busy: still downloading; locked: a file is open elsewhere. Those stay as they are."""
    r = {"ids": [], "busy": 0, "locked": 0}
    with _lock:
        for t in _targets(mgr, items):
            if t["job"] and mgr._jobs.get(t["job"].id) is not t["job"]:
                continue  # went along with another entry of the same video
            if t["job"] and t["job"].status in (*ACTIVE, "paused"):
                r["busy"] += 1
                continue
            h, jobs = _records(mgr, t)
            src = [Path(f) for f in files_of(mgr, [{"id": t["job"].id} if t["job"] else {"p": t["platform"], "m": t["mid"]}])]
            moves, taken = [], set()
            try:
                if src:
                    box = _box(mgr, src[0])
                    box.mkdir()
                    for i, f in enumerate(src):
                        name = f.name if f.name.casefold() not in taken else f"{i}_{f.name}"
                        taken.add(name.casefold())
                        moves.append({"from": str(f), "to": str(box / name)})
                size = sum(f.stat().st_size for f in src)
            except OSError:
                r["locked"] += 1
                continue
            data = {"history": h, "jobs": [x for x in (mgr.store.job_row(j.id) for j in jobs) if x]}
            tid = mgr.store.trash_add("video", t["title"] or t["url"], t["platform"], t["mid"], data, moves, size)
            done = []
            try:
                for m in moves:
                    _move(Path(m["from"]), Path(m["to"]))
                    done.append(m)
            except OSError:
                if _back(done):
                    mgr.store.trash_del(tid)
                    _rmdir(box)
                r["locked"] += 1
                continue
            for d in {f.parent for f in src} if _is_album([str(f) for f in src]) else ():
                _rmdir(d)
            if h:
                mgr.store.delete_history(h["platform"], h["media_id"])
            for j in jobs:
                mgr.remove(j.id)
            r["ids"].append(tid)
    return r


def _back(moves: list[dict]) -> bool:
    ok = True
    for m in moves:
        try:
            _move(Path(m["to"]), Path(m["from"]))
        except OSError:
            ok = False
    return ok


# ---------------------------------------------------------------- out of the trash
def listing(mgr) -> dict:
    days = keep_days(mgr)
    rows = []
    for r in mgr.store.trash_rows():
        d, files = json.loads(r["data"]), json.loads(r["files"] or "[]")
        rec = d.get("history") or next(iter(d.get("jobs") or []), None) or {}
        here = [m["to"] for m in files if os.path.isfile(m["to"])]
        rows.append({"id": r["id"], "kind": r["kind"], "title": r["title"], "platform": r["platform"], "media_id": r["media_id"],
                     "thumb": rec.get("thumb") or "", "url": rec.get("url") or "", "project": rec.get("project") or "",
                     "size": r["size"], "deleted": r["deleted"], "file": here[0] if here else "",
                     "lost": bool(files) and not here,
                     "left": max(0, int((r["deleted"] + days * 86400 - time.time()) // 86400) + 1) if days else None})
    return {"rows": rows, "days": days}


def restore(mgr, ids: list[int]) -> dict:
    """Everything back where it was. A file whose name is taken by now gets ' (2)'."""
    r = {"restored": 0, "failed": 0}
    with _lock:
        for tid in ids:
            row = mgr.store.trash_row(int(tid))
            if not row:
                continue
            d, files = json.loads(row["data"]), json.loads(row["files"] or "[]")
            now, failed = {}, False
            for m in files:
                src, dst = Path(m["to"]), Path(m["from"])
                if not src.is_file():
                    continue  # never got moved, or somebody emptied the folder: the entry shows "Mất file"
                if src == dst:  # an earlier attempt got this one back
                    continue
                try:
                    dst = _free(dst)
                    _move(src, dst)
                    now[m["from"]] = str(dst)
                except OSError:
                    failed = True
                    break
            if failed:
                _undo_restore(mgr, row["id"], files, now)
                r["failed"] += 1
                continue
            _put_back(mgr, d, now)
            mgr.store.trash_del(row["id"])
            for b in {Path(m["to"]).parent for m in files if _inside(Path(m["to"]))}:
                _rmdir(b)
            r["restored"] += 1
    return r


def _undo_restore(mgr, tid: int, files: list[dict], now: dict[str, str]) -> None:
    for m in files:
        if m["from"] in now:
            try:
                _move(Path(now[m["from"]]), Path(m["to"]))
            except OSError:  # it stays restored; remember where
                m["to"] = now[m["from"]]
    mgr.store.trash_files(tid, files)


def _put_back(mgr, d: dict, now: dict[str, str]) -> None:
    if d.get("idea"):
        from viral import ideas
        ideas.put_back(d["idea"])
        return
    h, jobs = d.get("history"), d.get("jobs") or []

    def fix(rec: dict) -> dict:
        files = [now.get(f, f) for f in json.loads(rec.get("files") or "[]")]
        if files and not now and not any(os.path.isfile(f) for f in files):  # moved to a project or downloaded again since
            cur = _current(mgr, rec["platform"], rec.get("media_id") or "")
            if cur:
                files, rec = cur[0], {**rec, "project": cur[1]}
        return {**rec, "files": json.dumps(files, ensure_ascii=False)}

    if h:
        newer = mgr.store.in_history(h["platform"], h["media_id"])
        if not newer:
            mgr.store.put_row("history", fix(h))
        elif now and not jobs:  # downloaded again since: that one stays in the history, this file goes to the list
            jid = mgr.store.add_job(h["url"], h["platform"], project=h["project"] or "")
            jobs = [{**mgr.store.job_row(jid), "status": "done", "title": h["title"], "thumb": h["thumb"],
                     "media_id": h["media_id"], "files": h["files"], "created": h["finished"]}]
    for j in jobs:
        row = fix(j)
        mgr.store.put_row("jobs", row)
        mgr.put_back(row)


def _current(mgr, platform: str, mid: str) -> tuple[list, str] | None:
    if not mid:
        return None
    h = mgr.store.in_history(platform, mid)
    both = ([(json.loads(h["files"] or "[]"), h["project"] or "")] if h else []) + [
        (j.files, j.project) for j in list(mgr._jobs.values()) if (j.platform, j.media_id) == (platform, mid)]
    return next((b for b in both if any(os.path.isfile(f) for f in b[0])), None)


# ---------------------------------------------------------------- for good
def _inside(p: Path) -> bool:
    return p.parent.parent.name == DIR


def purge(mgr, ids: list[int] | None = None) -> dict:
    """Delete for good (None = everything). Only files inside a trash folder are ever deleted."""
    r = {"purged": 0, "failed": 0}
    with _lock:
        for row in mgr.store.trash_rows():
            if ids is not None and row["id"] not in ids:
                continue
            ok = True
            for m in json.loads(row["files"] or "[]"):
                p = Path(m["to"])
                if not _inside(p):
                    continue
                if not os.path.isdir(p.anchor):  # drive unplugged: forgetting the entry would leave the file there forever
                    ok = False
                    continue
                try:
                    p.unlink(missing_ok=True)
                    _rmdir(p.parent)
                except OSError:
                    ok = False
            if ok:
                mgr.store.trash_del(row["id"])
            r["purged" if ok else "failed"] += 1
    return r


def keep_days(mgr) -> int:
    try:
        return max(0, int(mgr.settings.get("trash_days", 30)))
    except (TypeError, ValueError):
        return 30


def expire(mgr) -> None:
    days = keep_days(mgr)
    if not days:
        return
    old = [r["id"] for r in mgr.store.trash_rows() if r["deleted"] < time.time() - days * 86400]
    if old:
        purge(mgr, old)


def expire_in_background(mgr) -> None:
    """At start and then every few hours: the app may stay open for days."""
    def loop():
        while True:
            try:
                expire(mgr)
            except Exception:  # noqa: BLE001
                import traceback
                traceback.print_exc()
            time.sleep(6 * 3600)

    threading.Thread(target=loop, daemon=True).start()
