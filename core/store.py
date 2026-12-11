"""SQLite storage: settings, persistent job queue and download history."""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import threading
import time
from pathlib import Path

APP_NAME = "MutilDownlader"


def data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    d = Path(base) / APP_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def app_dir() -> Path:
    """Folder of the exe (frozen) or of the source tree."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_dir() -> Path:
    """Bundled read-only files (ui/). PyInstaller puts them under _internal/."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


DEFAULT_SETTINGS = {
    "out_dir": str(Path.home() / "Downloads" / APP_NAME),
    "quality": "best",            # best | 1080 | 720 | mp3
    "concurrency": 2,
    "subfolder_per_platform": True,
    "filename_template": "{author} - {title} [{id}]",
    "prefer_h264": True,          # Douyin: pick H.264 over H.265 at the same size
    "cookie_browser": "",         # "" | chrome | edge | firefox | brave | opera | coccoc
    "douyin_cookie": "",
    "tiktok_cookie": "",          # only for exact keyword search in the viral tab
    "proxy": "",
    "ffmpeg_path": "",
    "douyin_per_minute": 18,
    "skip_downloaded": True,
    "watch_clipboard": True,
    # viral hunting (GĐ 7)
    "viral_auto": False,          # collect every viral_interval_min while the app is open
    "viral_interval_min": 120,
    "viral_pages": 3,             # pages of ~20 videos per hashtag per pass
    "viral_region": "VN",
    "viral_trends": True,         # also snapshot sounds/hashtags worth watching (≈45 extra requests)
    # GĐ 7c — all off until a key/token is pasted
    "tg_token": "",
    "tg_chat": "",
    "tg_alerts": True,            # hot-video alerts after each pass (once a chat is linked)
    "tg_min_score": 85,
    "tg_max_age_h": 24,
    "tg_accel_only": False,
    "tg_followed_only": False,
    "tg_niche_score": False,
    "tg_max_per_run": 5,
    "tg_digest": True,            # 8:00 morning digest
    "yt_key": "",
    "yt_enabled": True,
    "yt_keywords": "review đồ ăn | Ẩm thực\nskincare | Làm đẹp\nhài hước | Giải trí\n"
                   "du lịch việt nam | Du lịch\ncông nghệ | Công nghệ",
    "yt_watch_niches": True,      # also search the niches followed in the viral tab
    "yt_search_hours": 6,
    "ai_key": "",                 # empty: ANTHROPIC_API_KEY or `ant auth login` profile
    "ai_model": "claude-opus-5-5",
    "ai_effort": "medium",
    "ai_frames": 6,
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  url TEXT NOT NULL, platform TEXT, status TEXT, title TEXT, thumb TEXT,
  media_id TEXT, files TEXT, error TEXT, force INTEGER DEFAULT 0,
  created REAL, updated REAL
);
CREATE TABLE IF NOT EXISTS history (
  platform TEXT, media_id TEXT, url TEXT, title TEXT, thumb TEXT, files TEXT,
  finished REAL, PRIMARY KEY (platform, media_id)
);
"""


class Store:
    def __init__(self, path: Path | None = None):
        self.path = path or data_dir() / "data.db"
        self._lock = threading.Lock()
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(SCHEMA)
        self._db.commit()

    def _exec(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._db.execute(sql, args)
            self._db.commit()
            return cur

    def _all(self, sql: str, args: tuple = ()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, args).fetchall()]

    # settings
    def settings(self) -> dict:
        s = dict(DEFAULT_SETTINGS)
        for r in self._all("SELECT key, value FROM settings"):
            try:
                s[r["key"]] = json.loads(r["value"])
            except ValueError:
                pass
        return s

    def save_settings(self, values: dict) -> dict:
        for k, v in values.items():
            if k in DEFAULT_SETTINGS:
                self._exec("INSERT OR REPLACE INTO settings VALUES (?, ?)", (k, json.dumps(v)))
        return self.settings()

    # jobs
    def add_job(self, url: str, platform: str, force: bool = False) -> int:
        now = time.time()
        cur = self._exec(
            "INSERT INTO jobs (url, platform, status, force, created, updated) VALUES (?,?,?,?,?,?)",
            (url, platform, "queued", int(force), now, now),
        )
        return int(cur.lastrowid)

    def update_job(self, job_id: int, **fields) -> None:
        if not fields:
            return
        if "files" in fields and not isinstance(fields["files"], str):
            fields["files"] = json.dumps(fields["files"], ensure_ascii=False)
        cols = ", ".join(f"{k}=?" for k in fields)
        self._exec(f"UPDATE jobs SET {cols}, updated=? WHERE id=?",
                   (*fields.values(), time.time(), job_id))

    def jobs(self) -> list[dict]:
        return self._all("SELECT * FROM jobs ORDER BY id DESC LIMIT 500")

    def unfinished_jobs(self) -> list[dict]:
        return self._all(
            "SELECT * FROM jobs WHERE status IN ('queued','running','waiting') ORDER BY id"
        )

    def delete_jobs(self, statuses: tuple[str, ...]) -> None:
        q = ",".join("?" * len(statuses))
        self._exec(f"DELETE FROM jobs WHERE status IN ({q})", statuses)

    def delete_job(self, job_id: int) -> None:
        self._exec("DELETE FROM jobs WHERE id=?", (job_id,))

    # history
    def in_history(self, platform: str, media_id: str) -> dict | None:
        rows = self._all("SELECT * FROM history WHERE platform=? AND media_id=?", (platform, media_id))
        return rows[0] if rows else None

    def add_history(self, platform: str, media_id: str, url: str, title: str, thumb: str, files: list) -> None:
        self._exec(
            "INSERT OR REPLACE INTO history VALUES (?,?,?,?,?,?,?)",
            (platform, media_id, url, title, thumb, json.dumps(files, ensure_ascii=False), time.time()),
        )

    def history(self, query: str = "", limit: int = 300) -> list[dict]:
        like = f"%{query}%"
        return self._all(
            "SELECT * FROM history WHERE title LIKE ? OR url LIKE ? OR media_id LIKE ? "
            "ORDER BY finished DESC LIMIT ?",
            (like, like, like, limit),
        )

    def history_ids(self, platform: str) -> set[str]:
        return {r["media_id"] for r in self._all("SELECT media_id FROM history WHERE platform=?", (platform,))}

    def delete_history(self, platform: str, media_id: str) -> None:
        self._exec("DELETE FROM history WHERE platform=? AND media_id=?", (platform, media_id))
