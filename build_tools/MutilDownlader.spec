# PyInstaller spec - build with:  build.bat   (or: pyinstaller build_tools\MutilDownlader.spec)
# --onedir on purpose: starts faster than --onefile (nothing to unpack on every launch).
import json
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT))
from core.version import make  # noqa: E402

BUILD_INFO = Path(workpath) / "build_info.json"  # build number + time, shown under the app name
BUILD_INFO.parent.mkdir(parents=True, exist_ok=True)
BUILD_INFO.write_text(json.dumps(make(ROOT)), encoding="utf-8")

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    datas=[
        (str(ROOT / "ui"), "ui"),
        (str(BUILD_INFO), "."),
        (str(ROOT / "vendor" / "dtk_signing" / "LICENSE"), "vendor/dtk_signing"),
        (str(ROOT / "vendor" / "dtk_signing" / "NOTICE"), "vendor/dtk_signing"),
    ],
    hiddenimports=["engines.ytdlp_engine", "engines.douyin.engine", "webview.platforms.edgechromium"],
    excludes=[
        "tkinter", "_tkinter", "unittest", "pydoc", "doctest", "pytest", "test", "lib2to3",
        "IPython", "matplotlib", "numpy", "pandas", "PIL", "setuptools", "pip",
        "webview.platforms.qt", "webview.platforms.gtk", "webview.platforms.cocoa", "webview.platforms.android",
        "PyQt5", "PyQt6", "PySide2", "PySide6", "gi",
        "tzdata",  # ~600 files; only pydantic's optional ZoneInfo validation would use it
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="MutilDownlader",
    icon=str(ROOT / "build_tools" / "icon.ico"),
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="MutilDownlader", upx=False)
