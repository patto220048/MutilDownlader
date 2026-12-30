"""Finds ffmpeg on this PC and installs it on request when there is none.

The download is one fixed release from the publisher winget also uses. Its SHA-256 is written here, so a
file changed on the way or on the server is refused. It goes to the data folder: updating the app keeps it.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import threading
import time
import traceback
import zipfile
from pathlib import Path

from . import downloader, http
from .errors import Cancelled, DownloadError
from .store import app_dir, data_dir

VERSION = "9.0.2"
URL = f"https://github.com/GyanD/codexffmpeg/releases/download/{VERSION}/ffmpeg-{VERSION}-essentials_build.zip"
SHA256 = "60f467265b1e312373dbcd92200c2618a74850f98d3d078e94296bb3fa2047ba"
SIZE = 114_768_076
NEED = 500 * 1024 * 1024  # the zip plus the two unpacked programs
_NO_WINDOW = 0x08000000
RESCAN = 30  # seconds a "not found" is believed: find() is asked for every card


def folder() -> Path:
    return data_dir() / "ffmpeg"


def works(exe: str | Path) -> bool:
    try:
        r = subprocess.run([str(exe), "-version"], stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
                           creationflags=_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and r.stdout.startswith(b"ffmpeg version")


def _registry_path() -> list[str]:
    """PATH as Windows has it now; ours is from when the app started."""
    import winreg

    out: list[str] = []
    for root, key in ((winreg.HKEY_CURRENT_USER, "Environment"),
                      (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")):
        try:
            with winreg.OpenKey(root, key) as k:
                out += os.path.expandvars(str(winreg.QueryValueEx(k, "Path")[0])).split(";")
        except OSError:
            pass
    return [p.strip().strip('"') for p in out if os.path.isabs(p.strip().strip('"'))]


def places() -> list[Path]:
    """Where the usual installers put it, besides PATH."""
    env = os.environ.get
    local, prog = Path(env("LOCALAPPDATA") or "C:/"), Path(env("ProgramFiles") or "C:/Program Files")
    dirs = [Path(p) for p in _registry_path()]
    dirs += [local / "Microsoft/WinGet/Links", prog / "WinGet/Links", Path.home() / "scoop/shims",
             Path(env("ProgramData") or "C:/ProgramData") / "chocolatey/bin", Path("C:/ffmpeg/bin"), Path("C:/ffmpeg"),
             prog / "ffmpeg/bin"]
    found = [d / "ffmpeg.exe" for d in dirs]
    for root in (local / "Microsoft/WinGet/Packages", prog / "WinGet/Packages"):
        try:
            found += sorted(root.glob("*FFmpeg*/*/bin/ffmpeg.exe"), reverse=True)
        except OSError:
            pass
    return found


_scan_lock = threading.Lock()
_scan: dict = {"path": None, "at": 0.0}


def scan(fresh: bool = False) -> str | None:
    """Look in the usual places. The answer is kept; "nothing" is asked again after a while."""
    with _scan_lock:
        if _scan["path"] and os.path.isfile(_scan["path"]):
            return _scan["path"]
        if not fresh and _scan["at"] and time.monotonic() - _scan["at"] < RESCAN:
            return None
        _scan["path"] = next((str(p) for p in places() if p.is_file() and works(p)), None)
        _scan["at"] = time.monotonic()
        return _scan["path"]


def find(custom: str = "", fresh: bool = False) -> str | None:
    for cand in (custom, app_dir() / "ffmpeg" / "ffmpeg.exe", app_dir() / "ffmpeg.exe", folder() / "ffmpeg.exe"):
        if cand and Path(cand).is_file():
            return str(cand)
    return shutil.which("ffmpeg") or scan(fresh)


class Installer:
    """One download at a time, followed by the UI through `state`."""

    def __init__(self, on_ready=None):
        self.state: dict = {"running": False, "msg": "", "done": 0, "total": SIZE, "error": ""}
        self.on_ready = on_ready
        self._stop = threading.Event()
        self._lock = threading.Lock()

    # what core.downloader asks of its caller
    def cancelled(self) -> bool:
        return self._stop.is_set()

    def progress(self, done: int, total: int, speed: float) -> None:
        self.state.update(done=done, total=total or SIZE, speed=speed)

    def start(self) -> None:
        with self._lock:
            if self.state["running"]:
                return
            self._stop.clear()
            self.state = {"running": True, "msg": "Đang tải", "done": 0, "total": SIZE, "speed": 0, "error": ""}
        threading.Thread(target=self._run, daemon=True).start()

    def cancel(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        err = ""
        try:
            self._install()
        except Cancelled:
            pass  # the .part stays: the next try goes on from there
        except DownloadError as e:
            err = f"{e} {e.user_hint}".strip()
        except Exception as e:  # noqa: BLE001 - shown to the user
            traceback.print_exc()
            err = f"{type(e).__name__}: {e}"
        self.state.update(running=False, msg="", error=err[:300])
        if not err and not self._stop.is_set() and self.on_ready:
            self.on_ready()

    def _install(self) -> None:
        home = folder()
        home.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(home).free < NEED:
            raise DownloadError("Ổ đĩa chứa dữ liệu app còn dưới 500 MB, hãy dọn bớt rồi thử lại.")
        z = home / f"ffmpeg-{VERSION}.zip"
        downloader.download(URL, z, {"User-Agent": http.CHROME_UA}, self)
        self.state["msg"] = "Đang kiểm tra file"
        with open(z, "rb") as f:
            ok = hashlib.file_digest(f, "sha256").hexdigest() == SHA256
        if not ok:
            z.unlink()
            raise DownloadError("File tải về không đúng bản gốc nên đã bị xoá. Hãy thử lại.")
        self.state["msg"] = "Đang giải nén"
        new = []
        try:
            with zipfile.ZipFile(z) as zf:
                for name in ("bin/ffprobe.exe", "LICENSE", "bin/ffmpeg.exe"):  # ffmpeg last: it means "ready"
                    src = next((n for n in zf.namelist() if n.endswith("/" + name)), None)
                    if not src:
                        continue
                    tmp = home / ("new-" + Path(name).name)
                    new.append(tmp)
                    with zf.open(src) as a, open(tmp, "wb") as b:
                        shutil.copyfileobj(a, b, 1 << 20)
            if self._stop.is_set():
                raise Cancelled()
            if not works(home / "new-ffmpeg.exe"):
                raise DownloadError("FFmpeg tải về không chạy được trên máy này (có thể bị phần mềm diệt virus chặn).")
            for tmp in new:
                os.replace(tmp, home / tmp.name.removeprefix("new-"))
        finally:
            for tmp in new:
                tmp.unlink(missing_ok=True)
        z.unlink(missing_ok=True)
