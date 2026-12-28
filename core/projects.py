"""Projects: a named folder under the download folder, and actions on many videos at once.

Items come from the UI as {"id": job id} (download list) or {"p": platform, "m": media id} (history).
A file is never overwritten, and a file that is open elsewhere stays where it is.
"""
from __future__ import annotations

import json
import os
import shutil
import threading
from pathlib import Path

_lock = threading.Lock()  # one move/copy at a time
IMAGES = (".jpg", ".jpeg", ".png", ".webp")


def folder(settings: dict, platform: str, project: str) -> Path:
    from engines.base import PLATFORM_LABEL

    base = Path(settings["out_dir"]).expanduser()
    if project:
        return base / project
    if settings.get("subfolder_per_platform", True):
        return base / PLATFORM_LABEL.get(platform, platform)
    return base


def clean_name(name: str, known: list[str] = ()) -> str:
    """A name usable as a folder; an existing project keeps its spelling (Windows ignores case)."""
    from engines.base import sanitize

    if not (name or "").strip():
        return ""
    s = sanitize(name, 60).strip(" .")
    if s.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *(f"{d}{i}" for d in ("COM", "LPT") for i in range(1, 10))}:
        s = "_" + s
    return next((k for k in known if k.casefold() == s.casefold()), s)


def _free(p: Path) -> Path:
    """p, or 'name (2).ext' when that name is taken."""
    n, out = 2, p
    while out.exists():
        out = p.with_name(f"{p.stem} ({n}){p.suffix}")
        n += 1
    return out


def _is_album(files: list[str]) -> bool:
    return len(files) > 1 or (bool(files) and files[0].lower().endswith(IMAGES))


def _move(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.anchor.casefold() == dst.anchor.casefold():
        os.rename(src, dst)
        return
    part = dst.with_name(dst.name + ".part")
    try:
        shutil.copy2(src, part)
        os.rename(part, dst)
    except OSError:
        part.unlink(missing_ok=True)
        raise
    try:
        src.unlink()
    except OSError:  # open in a player: keep the original only
        dst.unlink(missing_ok=True)
        raise


def _targets(mgr, items: list[dict]) -> list[dict]:
    out, seen = [], set()
    for it in items or []:
        if it.get("id") is not None:
            j = mgr._jobs.get(int(it["id"]))
            if not j:
                continue
            t = {"job": j, "platform": j.platform, "mid": j.media_id, "files": list(j.files), "url": j.url,
                 "project": j.project, "title": j.title}
            key = ("job", j.id)
        else:
            h = mgr.store.in_history(it.get("p", ""), it.get("m", ""))
            if not h:
                continue
            t = {"job": None, "platform": h["platform"], "mid": h["media_id"], "files": json.loads(h["files"] or "[]"),
                 "url": h["url"], "project": h["project"] or "", "title": h["title"]}
            key = (h["platform"], h["media_id"])
        if key not in seen:
            seen.add(key)
            out.append(t)
    return out


def _apply(mgr, t: dict, moved: dict[str, str], project: str | None) -> None:
    """Write new paths / project to every record of this video (history and list entries)."""
    def new(files):
        return [moved.get(f, f) for f in files]

    h = mgr.store.in_history(t["platform"], t["mid"]) if t["mid"] else None
    if h:
        mgr.store.set_history_place(t["platform"], t["mid"], new(json.loads(h["files"] or "[]")),
                                    (h["project"] or "") if project is None else project)
    for j in list(mgr._jobs.values()):
        same = t["mid"] and j.platform == t["platform"] and j.media_id == t["mid"] and j.status in ("done", "skipped")
        if j is t["job"] or same:
            j.files = new(j.files)
            if project is not None:
                j.project = project
            mgr.store.update_job(j.id, files=j.files, project=j.project)
            mgr._touch(j)


def names(mgr) -> list[str]:
    s = {h["project"] for h in mgr.store.history_projects()} | {j.project for j in list(mgr._jobs.values())}
    base = Path(mgr.settings["out_dir"]).expanduser()
    known = {x.casefold() for x in s}
    s |= {x for x in mgr.settings.get("project_names") or [] if x.casefold() not in known and (base / x).is_dir()}
    return sorted((x for x in s if x), key=str.casefold)


def create(mgr, name: str) -> dict:
    """Make the (empty) folder of a project, so that it can be picked before anything is in it."""
    name = clean_name(name, names(mgr))
    if not name:
        return {"error": "Hãy nhập tên thư mục."}
    p = folder(mgr.settings, "", name)
    new = not p.is_dir()
    try:
        p.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        return {"error": f"Không tạo được thư mục: {e.strerror or e}"}
    made = [x for x in mgr.settings.get("project_names") or [] if x.casefold() != name.casefold()]
    mgr.apply_settings(mgr.store.save_settings({"project_names": made + [name]}))
    return {"name": name, "path": str(p), "new": new}


def files_in(mgr, project: str) -> list[str]:
    """Everything in the folder of a project, also what the app did not put there."""
    return [os.path.join(d, f) for d, _, fs in os.walk(folder(mgr.settings, "", project)) for f in fs] if project else []


def rename(mgr, old: str, new: str) -> dict:
    """Rename a project and its folder. The folder moves in one step: it all works or nothing changes."""
    from engines.base import PLATFORM_LABEL

    with _lock:
        known = names(mgr)
        old = next((k for k in known if k.casefold() == (old or "").casefold()), "")
        new = clean_name(new)
        if not old:
            return {"error": "Không tìm thấy dự án này."}
        if not new:
            return {"error": "Hãy nhập tên mới."}
        if new == old:
            return {"name": old, "files": 0}
        platforms = {x.casefold() for x in PLATFORM_LABEL.values()}
        if old.casefold() in platforms or new.casefold() in platforms:
            return {"error": "Tên này trùng với thư mục của một nền tảng (TikTok, Douyin…). Hãy dùng tên khác."}
        a, b = folder(mgr.settings, "", old), folder(mgr.settings, "", new)
        if new.casefold() != old.casefold() and (b.exists() or any(k.casefold() == new.casefold() for k in known)):
            return {"error": f"Đã có dự án hoặc thư mục tên “{new}”. Muốn gộp, hãy chọn các video rồi bấm “Chuyển vào dự án”."}
        if any(j.project == old and j.status in ("running", "waiting") for j in list(mgr._jobs.values())):
            return {"error": "Dự án này đang có video tải dở. Đợi tải xong hoặc tạm dừng rồi đổi tên."}
        head = str(a).rstrip("\\/") + os.sep

        def moved(f: str) -> str:
            return str(b / f[len(head):]) if f.casefold().startswith(head.casefold()) else f

        rows, n = [], 0
        for r in mgr.store.places():
            files = json.loads(r["files"] or "[]")
            to, project = [moved(f) for f in files], new if r["project"] == old else r["project"]
            if to != files or project != r["project"]:
                n += r["t"] == "history"
                rows.append({**r, "files": json.dumps(to, ensure_ascii=False), "project": project})
        there = a.is_dir()
        try:
            if there:
                os.rename(a, b)
        except OSError:
            return {"error": "Không đổi tên được: có file trong thư mục đang mở ở nơi khác (trình phát, CapCut, File Explorer). Đóng lại rồi thử lần nữa."}
        try:
            mgr.store.set_places(rows)
        except Exception as e:  # noqa: BLE001 - the records still name the old folder: put it back
            if there:
                os.rename(b, a)
            return {"error": f"Không ghi được dữ liệu, đã giữ tên cũ: {e}"}
        for j in list(mgr._jobs.values()):
            to = [moved(f) for f in j.files]
            if j.project == old or to != j.files:
                j.files, j.project = to, new if j.project == old else j.project
                mgr._touch(j)
        s = mgr.settings
        made = [new if x.casefold() == old.casefold() else x for x in s.get("project_names") or []]
        keep = {"project_names": made}
        if (s.get("dl_project") or "").casefold() == old.casefold():
            keep["dl_project"] = new
        mgr.apply_settings(mgr.store.save_settings(keep))
        return {"name": new, "files": n}


def would_move(mgr, items: list[dict], project: str) -> list[str]:
    """Files that assign() would take to another folder."""
    project, out = clean_name(project, names(mgr)), []
    for t in _targets(mgr, items):
        base = folder(mgr.settings, t["platform"], project)
        for f in t["files"]:
            p = Path(f)
            if (p.parent.parent if _is_album(t["files"]) else p.parent) != base and p.is_file():
                out.append(f)
    return out


def assign(mgr, items: list[dict], project: str) -> dict:
    """Put videos in a project ('' = back to the platform folder), moving their files."""
    r = {"moved": 0, "missing": 0, "busy": 0, "locked": 0}
    with _lock:
        project = r["project"] = clean_name(project, names(mgr))
        for t in _targets(mgr, items):
            j = t["job"]
            if j and j.status in ("running", "waiting", "paused"):  # its partial file is in the old folder
                r["busy"] += 1
                continue
            moved: dict[str, str] = {}
            base = folder(mgr.settings, t["platform"], project)
            album = _is_album(t["files"])
            here = [Path(f) for f in t["files"] if os.path.isfile(f)]
            target_dir = base
            if album and here and here[0].parent.parent != base:
                target_dir = _free(base / here[0].parent.name)
            elif album and here:
                target_dir = here[0].parent
            try:
                for src in here:
                    if src.parent == target_dir:
                        continue
                    dst = _free(target_dir / src.name)
                    _move(src, dst)
                    moved[str(src)] = str(dst)
            except OSError:
                r["locked"] += 1
                _apply(mgr, t, moved, None)
                continue
            if album and moved:
                try:
                    here[0].parent.rmdir()  # only goes when it is empty
                except OSError:
                    pass
            _apply(mgr, t, moved, project)
            r["missing" if t["files"] and not here else "moved"] += 1
    return r


def copy_to(mgr, items: list[dict], dest: str) -> dict:
    r = {"copied": 0, "missing": 0, "failed": 0, "dest": dest}
    out = Path(dest).expanduser()
    if not dest or not out.is_absolute():
        return {**r, "error": "Hãy nhập đường dẫn đầy đủ, ví dụ D:\\Video."}
    with _lock:
        try:
            out.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            return {**r, "error": f"Không tạo được thư mục: {e.strerror or e}"}
        for t in _targets(mgr, items):
            here = [Path(f) for f in t["files"] if os.path.isfile(f)]
            if not here:
                r["missing"] += 1
                continue
            base = out / here[0].parent.name if _is_album(t["files"]) else out
            try:
                base.mkdir(exist_ok=True)
                for src in here:
                    dst = base / src.name
                    if dst.exists() and dst.stat().st_size == src.stat().st_size:
                        continue  # already there
                    shutil.copy2(src, _free(dst))
                r["copied"] += 1
            except OSError:
                r["failed"] += 1
    return r


def redownload(mgr, items: list[dict]) -> int:
    """Download again, each into its own project. Videos still in the queue are left alone."""
    n, urls = 0, set()
    for t in _targets(mgr, items):
        if t["url"] in urls:
            continue
        urls.add(t["url"])
        n += len(mgr.add([t["url"]], force=True, project=t["project"]))
    return n


def missing(paths: list[str]) -> list[str]:
    return [p for p in paths or [] if p and not os.path.exists(p)]
