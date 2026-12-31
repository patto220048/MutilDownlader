"""New versions of the app: asks GitHub, downloads, and swaps the program folder.

A running exe cannot replace itself, so the *new* exe does it: unpacked in the data folder and started with
--apply-update, it waits for the old app to close, moves the old program aside, copies itself in and starts it.
If anything goes wrong the old program is moved back. Only MutilDownlader.exe and _internal are touched; the
user's data lives elsewhere. GitHub is asked for the latest release and told nothing about the user.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import zipfile
from pathlib import Path

from . import downloader, http, version
from .errors import Cancelled, DownloadError
from .store import app_dir, data_dir

SITE = "https://github.com/patto220048/MutilDownlader/"
API = "https://api.github.com/repos/patto220048/MutilDownlader/releases/latest"
EXE = "MutilDownlader.exe"
PARTS = ("_internal", EXE)  # the folder first: moving it fails while the app still runs
OLD = ".old-update"
HEAD = {"User-Agent": "MutilDownlader", "Accept": "application/vnd.github+json"}


def home() -> Path:
    return data_dir() / "update"


def build_now() -> int:
    """0 when the app runs from the source code."""
    b = version.info()["build"].rstrip("+")
    return int(b) if b.isdigit() else 0


def supported() -> bool:
    return bool(getattr(sys, "frozen", False)) and build_now() > 0


def _source() -> tuple[str, str]:
    """(address to ask, where the zip must come from); a test server can stand in for GitHub."""
    t = os.environ.get("MDL_UPDATE_TEST")
    return (t + "latest", t) if t and re.match(r"http://127\.0\.0\.1:\d+/$", t) else (API, SITE + "releases/download/")


def parse(rel: dict, zip_from: str) -> dict | None:
    """What the page needs from a release; None when it is not one this app can install."""
    m = re.fullmatch(r"v([\d.]+)-b(\d+)", rel.get("tag_name") or "")
    if not m:
        return None
    for a in rel.get("assets") or []:
        d = re.fullmatch(r"sha256:([0-9a-f]{64})", a.get("digest") or "")
        if a.get("name", "").endswith("-win64.zip") and d and a.get("browser_download_url", "").startswith(zip_from):
            news = re.search(r"^## Có gì mới\s*\n(.*?)(?=^#|\Z)", (rel.get("body") or "").replace("\r\n", "\n"), re.S | re.M)
            return {"build": int(m[2]), "version": m[1], "url": a["browser_download_url"], "sha256": d[1], "size": a["size"],
                    "page": SITE + "releases/tag/" + rel["tag_name"],
                    "news": [x[2:].strip() for x in (news[1] if news else "").split("\n") if x.startswith("- ")]}
    return None


def latest() -> dict | None:
    url, zip_from = _source()
    r = http.urllib_request(url, headers=HEAD, timeout=15)
    if r.status == 404:
        return None
    if r.status != 200:
        raise DownloadError("GitHub đang giới hạn số lần hỏi, thử lại sau một giờ." if r.status in (403, 429)
                            else f"GitHub trả lời lỗi {r.status}.")
    return parse(json.loads(r.text()), zip_from)


def can_write(folder: Path) -> bool:
    t = folder / f".mdl-write-{os.getpid()}"
    try:
        t.write_bytes(b"")
        t.unlink()
        return True
    except OSError:
        return False


def unpack(z: Path, to: Path) -> Path:
    """The program folder inside the zip, unpacked."""
    shutil.rmtree(to, ignore_errors=True)
    with zipfile.ZipFile(z) as zf:
        if any(not n.startswith("MutilDownlader/") or ".." in n.split("/") for n in zf.namelist()):
            raise DownloadError("File cập nhật không đúng cấu trúc.")
        zf.extractall(to)
    new = to / "MutilDownlader"
    if not (new / EXE).is_file() or not (new / "_internal").is_dir():
        raise DownloadError("File cập nhật không đúng cấu trúc.")
    return new


class Updater:
    """One update at a time, followed by the UI through `state`."""

    def __init__(self, quit_app=None):
        self.state: dict = {"running": False, "msg": "", "done": 0, "total": 0, "speed": 0, "error": ""}
        self.new: dict | None = None
        self.quit_app = quit_app
        self._stop = threading.Event()
        self._lock = threading.Lock()

    def cancelled(self) -> bool:
        return self._stop.is_set()

    def progress(self, done: int, total: int, speed: float) -> None:
        self.state.update(done=done, total=total or self.state["total"], speed=speed)

    def check(self) -> dict:
        """{"new": release or None, "error"}"""
        try:
            r = latest()
        except DownloadError as e:
            return {"new": None, "error": str(e)}
        except (ValueError, KeyError, TypeError):
            return {"new": None, "error": "Không đọc được câu trả lời của GitHub."}
        if not self.state["running"]:
            self.new = r if r and r["build"] > build_now() else None
        return {"new": self.new, "error": ""}

    def start(self) -> None:
        with self._lock:
            if self.state["running"] or not self.new or not supported():
                return
            self._stop.clear()
            self.state = {"running": True, "msg": "Đang tải", "done": 0, "total": self.new["size"], "speed": 0, "error": ""}
        threading.Thread(target=self._run, daemon=True).start()

    def cancel(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        err = ""
        try:
            new = self._prepare(self.new)
            self.state["msg"] = "Đang mở lại app"
            launch(new, app_dir(), sys.argv[1:])
            if self.quit_app:
                self.quit_app()
            return
        except Cancelled:
            pass
        except DownloadError as e:
            err = f"{e} {e.user_hint}".strip()
        except Exception as e:  # noqa: BLE001 - shown to the user
            traceback.print_exc()
            err = f"{type(e).__name__}: {e}"
        self.state.update(running=False, msg="", error=err[:300])

    def _prepare(self, rel: dict) -> Path:
        target = app_dir()
        if not can_write(target):
            raise DownloadError("App không ghi được vào thư mục đang cài. Hãy chuyển thư mục app sang chỗ khác (ví dụ ổ D) rồi thử lại.")
        box = home()
        box.mkdir(parents=True, exist_ok=True)
        if min(shutil.disk_usage(box).free, shutil.disk_usage(target).free) < rel["size"] * 8:
            raise DownloadError("Ổ đĩa không đủ chỗ trống để cập nhật, hãy dọn bớt rồi thử lại.")
        z = box / f"b{rel['build']}-{rel['sha256'][:8]}.zip"
        downloader.download(rel["url"], z, {"User-Agent": HEAD["User-Agent"]}, self)
        self.state["msg"] = "Đang kiểm tra file"
        with open(z, "rb") as f:
            ok = hashlib.file_digest(f, "sha256").hexdigest() == rel["sha256"]
        if not ok:
            z.unlink()
            raise DownloadError("File tải về không đúng bản gốc nên đã bị xoá. Hãy thử lại.")
        self.state["msg"] = "Đang giải nén"
        new = unpack(z, box / "new")
        if self._stop.is_set():
            raise Cancelled()
        return new


# ---------------------------------------------------------------- the swap, run by the new exe
def _env() -> dict:
    return {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}  # a program of its own, not a child of this exe


def launch(new: Path, target: Path, args: list[str]) -> None:
    subprocess.Popen([str(new / EXE), "--apply-update", json.dumps({"target": str(target), "pid": os.getpid(), "args": args})],
                     cwd=home(), env=_env(), close_fds=True)


def _wait_exit(pid: int, seconds: float) -> None:
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x100000, False, pid)  # SYNCHRONIZE
    if h:
        k.WaitForSingleObject(ctypes.c_void_p(h), int(seconds * 1000))
        k.CloseHandle(ctypes.c_void_p(h))


def _remove(p: Path) -> None:
    shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)


def swap(new: Path, target: Path, patience: float = 60) -> str:
    """Program files of `new` into `target`. Returns '' or why the old ones were kept."""
    end, aside = time.monotonic() + patience, []

    def back() -> None:
        for name in reversed(aside):
            _remove(target / name)
            os.rename(target / (name + OLD), target / name)

    while True:  # the app, or its scheduled collection, may need a moment to close
        try:
            for name in PARTS:
                old = target / (name + OLD)
                if name not in aside and (target / name).exists():
                    if old.exists():
                        _remove(old)
                    os.rename(target / name, old)
                    aside.append(name)
            break
        except OSError:
            if time.monotonic() > end:
                back()
                return "App vẫn đang chạy ở cửa sổ khác hoặc đang thu thập viral. Đóng lại rồi thử lần nữa."
            time.sleep(0.5)
    try:
        for name in PARTS:
            s = new / name
            shutil.copytree(s, target / name) if s.is_dir() else shutil.copy2(s, target / name)
        for f in new.rglob("*"):
            if f.is_file() and (target / f.relative_to(new)).stat().st_size != f.stat().st_size:
                raise OSError(f"Chép thiếu {f.name}")
    except OSError as e:
        back()
        return f"Không chép được bản mới, đã giữ bản cũ: {e}"
    for name in PARTS:
        try:
            _remove(target / (name + OLD))
        except OSError:
            pass  # cleanup() tries again
    return ""


def apply(arg: str) -> int:
    a = json.loads(arg)
    target = Path(a["target"])
    _wait_exit(int(a["pid"]), 60)
    try:
        err = swap(app_dir(), target)
    except Exception as e:  # noqa: BLE001 - whatever happened, the app has to open again
        err = f"{type(e).__name__}: {e}"
    (home() / "result.json").write_text(json.dumps({"error": err, "build": build_now()}, ensure_ascii=False), encoding="utf-8")
    subprocess.Popen([str(target / EXE), *a["args"]], cwd=target, env=_env(), close_fds=True)
    return 1 if err else 0


# ---------------------------------------------------------------- after the restart
def result() -> dict | None:
    """What the last update came to; told once."""
    p = home() / "result.json"
    try:
        r = json.loads(p.read_text(encoding="utf-8"))
        p.unlink()
        return r
    except (OSError, ValueError):
        return None


def cleanup() -> None:
    """Leftovers of an update. The helper is still closing when the new app starts, hence the patience."""
    for _ in range(10):
        left = [home() / "new", *(app_dir() / (n + OLD) for n in PARTS)]
        left += [z for z in home().glob("b*.zip") if (m := re.match(r"b(\d+)-", z.name)) and int(m[1]) <= build_now()]
        left = [p for p in left if p.exists()]
        if not left:
            return
        for p in left:
            try:
                _remove(p)
            except OSError:
                pass
        time.sleep(2)
