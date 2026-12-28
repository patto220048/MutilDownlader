"""Version shown in the app. The build number and time are written by the PyInstaller spec at each build."""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

APP_VERSION = "1.1.0"  # raised by hand for a big change; the build number goes up by itself


def make(root: Path) -> dict:
    """What the spec stores: number of commits, commit id, time of the build."""
    def git(*a):
        try:
            return subprocess.run(["git", *a], cwd=root, capture_output=True, text=True, timeout=20).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""
    n = git("rev-list", "--count", "HEAD")
    return {"n": int(n) if n.isdigit() else 0, "commit": git("rev-parse", "--short", "HEAD"),
            "dirty": bool(git("status", "--porcelain")), "ts": int(time.time())}


def info(path: Path | None = None) -> dict:
    """{"version", "build", "when", "commit"}; build is '' when the app runs from the source code."""
    from .store import resource_dir

    try:
        b = json.loads((path or resource_dir() / "build_info.json").read_text(encoding="utf-8"))
        return {"version": APP_VERSION, "build": f"{b['n']}{'+' if b['dirty'] else ''}", "commit": b["commit"],
                "when": time.strftime("%d/%m/%Y %H:%M", time.localtime(b["ts"]))}
    except (OSError, ValueError, KeyError):
        return {"version": APP_VERSION, "build": "", "commit": "", "when": ""}
