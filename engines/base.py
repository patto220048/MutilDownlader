"""Shared engine helpers: platform detection, file naming, tool discovery."""
from __future__ import annotations

import re
import shutil
import time
import urllib.parse
from pathlib import Path

from core.store import app_dir

PLATFORM_HOSTS = [
    ("douyin", r"douyin\.com|iesdouyin\.com|amemv\.com"),
    ("tiktok", r"tiktok\.com"),
    ("youtube", r"youtube\.com|youtu\.be|youtube-nocookie\.com"),
    ("instagram", r"instagram\.com|instagr\.am"),
    ("facebook", r"facebook\.com|fb\.watch"),
    ("x", r"(?:^|\.)x\.com|twitter\.com"),
    ("bilibili", r"bilibili\.com|b23\.tv"),
]
PLATFORM_LABEL = {
    "douyin": "Douyin", "tiktok": "TikTok", "youtube": "YouTube", "instagram": "Instagram",
    "facebook": "Facebook", "x": "X", "bilibili": "Bilibili", "other": "Khác",
}
URL_RE = re.compile(r"https?://[^\s\"'<>]+")


def detect_platform(url: str) -> str:
    if re.fullmatch(r"\s*\d{18,20}\s*", url or ""):
        return "douyin"  # a bare aweme id
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    for name, rx in PLATFORM_HOSTS:
        if re.search(rx, host):
            return name
    return "other"


def extract_urls(text: str) -> list[str]:
    """Pull links (or bare Douyin ids) out of pasted share text, de-duplicated."""
    out, seen = [], set()
    for u in URL_RE.findall(text or ""):
        u = u.rstrip(".,;!)）】」'\"")
        if u not in seen:
            seen.add(u)
            out.append(u)
    for tok in (text or "").split():
        if re.fullmatch(r"\d{18,20}", tok) and tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out


_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


def sanitize(text: str, max_len: int = 80) -> str:
    text = _BAD.sub(" ", str(text or "")).replace("\n", " ")
    text = re.sub(r"\s+", " ", text).strip().strip(".")
    return text[:max_len].rstrip() or "untitled"


def render_name(template: str, *, platform: str, author: str, title: str, media_id: str,
                ts: int | float | None = None) -> str:
    date = time.strftime("%Y%m%d", time.localtime(ts)) if ts else ""
    values = {
        "platform": PLATFORM_LABEL.get(platform, platform),
        "author": sanitize(author, 40),
        "title": sanitize(title, 80),
        "id": media_id,
        "date": date,
    }
    try:
        name = (template or "{title} [{id}]").format(**values)
    except (KeyError, IndexError, ValueError):
        name = "{title} [{id}]".format(**values)
    return sanitize(name, 150)


def find_ffmpeg(custom: str = "") -> str | None:
    for cand in (custom, str(app_dir() / "ffmpeg" / "ffmpeg.exe"), str(app_dir() / "ffmpeg.exe")):
        if cand and Path(cand).is_file():
            return cand
    return shutil.which("ffmpeg")


_JS_CACHE: dict = {}


def _node_ok(path: str) -> bool:
    """yt-dlp ignores Node older than 22."""
    import subprocess

    try:
        out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=5,
                             creationflags=0x08000000).stdout.strip()
        return int(out.lstrip("v").split(".")[0]) >= 22
    except Exception:
        return False


def find_js_runtime() -> dict | None:
    """yt-dlp needs a JS runtime for YouTube; it only enables deno by default.

    Looks for deno / bun / node>=22 in PATH, or deno.exe / qjs.exe next to the app.
    """
    if "v" in _JS_CACHE:
        return _JS_CACHE["v"]
    found = None
    for name, exe in (("deno", "deno.exe"), ("quickjs", "qjs.exe")):
        local = app_dir() / exe
        if local.is_file():
            found = {name: {"path": str(local)}}
            break
    if not found:
        for name in ("deno", "bun", "node"):
            p = shutil.which(name)
            if p and (name != "node" or _node_ok(p)):
                found = {name: {"path": p}}
                break
    _JS_CACHE["v"] = found
    return found
