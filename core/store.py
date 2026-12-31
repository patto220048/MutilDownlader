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
    "douyin_original": True,      # Douyin, quality "best": the file as uploaded when it is bigger
    "cookie_browser": "",         # "" | chrome | edge | firefox | brave | opera | coccoc
    "douyin_cookie": "",
    "tiktok_cookie": "",          # only for exact keyword search in the viral tab
    "proxy": "",
    "ffmpeg_path": "",
    "douyin_per_minute": 18,
    "skip_downloaded": True,
    "watch_clipboard": True,
    "lang": "vi",                 # interface: vi | en
    "notify_done": True,          # Windows notification when the queue is empty and the app is not in front
    "dl_view": "grid",  # download list: grid | list | compact
    "dl_size": "m",  # s | m | l
    "hist_view": "grid",  # history page, same choices
    "hist_size": "m",
    "view_volume": 1.0,
    "view_muted": False,
    "dl_project": "",  # project that new links go to
    "update_check": True,  # ask GitHub for a newer version at start
    "update_skip": 0,      # build the user answered "Để sau" to
    "trash_days": 30,  # deleted for good after this many days, 0 = never
    "project_names": [],  # made by hand, may still be empty
    # viral hunting (GĐ 7)
    "viral_auto": False,          # collect every viral_interval_min while the app is open
    "viral_interval_min": 120,
    "viral_pages": 3,             # pages of ~20 videos per hashtag per pass
    "viral_region": "VN",
    "viral_regions_extra": "",  # other countries for YouTube, "US,JP"
    "viral_trends": True,         # also snapshot sounds/hashtags worth watching (≈45 extra requests)
    # GĐ 7c — all off until a key/token is pasted
    "tg_token": "",
    "tg_chat": "",
    "tg_alerts": True,            # hot-video alerts after each pass (once a chat is linked)
    "tg_min_score": 96,           # Viral Score formula 2 (2026-12-12); was 85 under formula 1
    "score_formula": 2,
    # GĐ 8 — scripts for the user's own channel
    "my_channel_url": "",
    "my_channel": "",             # profile text given to Claude (editable; "Lấy từ kênh" fills it)
    "script_seconds": 0,          # 0 = as in the profile
    "script_model": "",           # "" = same model as the analysis
    "tg_max_age_h": 24,
    "tg_accel_only": False,
    "tg_followed_only": False,
    "tg_niche_score": False,
    "tg_max_per_run": 5,
    "tg_digest": True,            # 8:00 morning digest
    "tg_my_digest": True,         # + one bulletin per own channel (📈 Kênh tôi): its videos vs usual, 5 suggestions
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
CREATE TABLE IF NOT EXISTS used (  -- apart from history: downloading again or clearing the history keeps the mark
  platform TEXT, media_id TEXT, ts REAL, PRIMARY KEY (platform, media_id)
);
CREATE TABLE IF NOT EXISTS trash (  -- see core/trash.py
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, title TEXT, platform TEXT, media_id TEXT,
  data TEXT, files TEXT, size INTEGER DEFAULT 0, deleted REAL
);
CREATE TABLE IF NOT EXISTS dims (path TEXT PRIMARY KEY, mtime REAL, w INTEGER, h INTEGER);  -- frame size of a file
"""


# Keys may live in a .env file in the data folder (a rebuild of the exe never touches it).
# A value there is used while the matching field in Settings is left empty.
ENV_KEYS = {
    "TELEGRAM_BOT_TOKEN": "tg_token",
    "TELEGRAM_CHAT_ID": "tg_chat",
    "YOUTUBE_API_KEY": "yt_key",
    "ANTHROPIC_API_KEY": "ai_key",
    "TIKTOK_COOKIE": "tiktok_cookie",
}
ENV_TEMPLATE = """# MutilDownlader — key cho tab Săn viral. Dán giá trị ngay sau dấu =, không cần ngoặc kép.
# Lưu file rồi mở lại app (hoặc bấm Lưu trong Cài đặt). Ô tương ứng trong Cài đặt phải để trống.
# File này chỉ nằm trên máy bạn; đừng gửi nó cho ai.

# Telegram: nhắn @BotFather -> /newbot -> token. Mở bot, bấm Start, rồi bấm "Kết nối & gửi thử"
# trong Cài đặt để app tự tìm chat id (hoặc tự điền TELEGRAM_CHAT_ID nếu đã biết).
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=

# YouTube Data API v3 (Google Cloud Console -> Credentials -> API key), miễn phí 10.000 đơn vị/ngày
YOUTUBE_API_KEY=

# Claude API (console.anthropic.com -> API Keys), tính phí theo lượt phân tích
ANTHROPIC_API_KEY=

# Cookie TikTok khi đã đăng nhập (tuỳ chọn; đang dán trong Cài đặt thì bỏ trống ở đây)
TIKTOK_COOKIE=
"""


def env_path() -> Path:
    return data_dir() / ".env"


def ensure_env() -> Path:
    p = env_path()
    if not p.exists():
        p.write_text(ENV_TEMPLATE, encoding="utf-8")
    return p


def read_env() -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        text = env_path().read_text(encoding="utf-8-sig")
    except OSError:
        return out
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip().removeprefix("export ").strip()
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        if v:
            out[k] = v
    return out


class Store:
    def __init__(self, path: Path | None = None):
        self.path = path or data_dir() / "data.db"
        self._lock = threading.Lock()
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(SCHEMA)
        for t in ("jobs", "history"):  # '' = no project
            if "project" not in {r[1] for r in self._db.execute(f"PRAGMA table_info({t})")}:
                self._db.execute(f"ALTER TABLE {t} ADD COLUMN project TEXT DEFAULT ''")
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
        stored = set()
        for r in self._all("SELECT key, value FROM settings"):
            try:
                s[r["key"]] = json.loads(r["value"])
                stored.add(r["key"])
            except ValueError:
                pass
        if "score_formula" not in stored:
            # Viral Score formula 2 scores higher: a threshold left at the old default 85 would alert ~30x more
            if s.get("tg_min_score") in (85, 85.0, "85"):
                s["tg_min_score"] = 96
                self._exec("INSERT OR REPLACE INTO settings VALUES (?, ?)", ("tg_min_score", "96"))
            self._exec("INSERT OR REPLACE INTO settings VALUES (?, ?)", ("score_formula", "2"))
        env = read_env()
        s["_env"] = []  # names filled from .env (shown as such in Settings; never saved to the database)
        for name, key in ENV_KEYS.items():
            if env.get(name) and not s.get(key):
                s[key] = env[name]
                s["_env"].append(key)
        return s

    def save_settings(self, values: dict) -> dict:
        for k, v in values.items():
            if k in DEFAULT_SETTINGS:
                self._exec("INSERT OR REPLACE INTO settings VALUES (?, ?)", (k, json.dumps(v)))
        return self.settings()

    # jobs
    def add_job(self, url: str, platform: str, force: bool = False, project: str = "") -> int:
        now = time.time()
        cur = self._exec(
            "INSERT INTO jobs (url, platform, status, force, created, updated, project) VALUES (?,?,?,?,?,?,?)",
            (url, platform, "queued", int(force), now, now, project),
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

    def job_row(self, job_id: int) -> dict | None:
        return next(iter(self._all("SELECT * FROM jobs WHERE id=?", (job_id,))), None)

    # trash
    def put_row(self, table: str, row: dict) -> None:
        """A deleted row of jobs / history back in its table; one that is there already wins."""
        have = {r["name"] for r in self._all(f"PRAGMA table_info({table})")}
        row = {k: v for k, v in row.items() if k in have}
        self._exec(f"INSERT OR IGNORE INTO {table} ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                   tuple(row.values()))

    def trash_add(self, kind: str, title: str, platform: str, media_id: str, data: dict, files: list = (),
                  size: int = 0) -> int:
        return int(self._exec(
            "INSERT INTO trash (kind, title, platform, media_id, data, files, size, deleted) VALUES (?,?,?,?,?,?,?,?)",
            (kind, title, platform, media_id, json.dumps(data, ensure_ascii=False),
             json.dumps(list(files), ensure_ascii=False), size, time.time())).lastrowid)

    def trash_rows(self) -> list[dict]:
        return self._all("SELECT * FROM trash ORDER BY deleted DESC, id DESC")

    def trash_row(self, tid: int) -> dict | None:
        return next(iter(self._all("SELECT * FROM trash WHERE id=?", (tid,))), None)

    def trash_find(self, platform: str, media_id: str) -> dict | None:
        return next(iter(self._all("SELECT * FROM trash WHERE platform=? AND media_id=? ORDER BY id DESC LIMIT 1",
                                   (platform, media_id))), None)

    def trash_files(self, tid: int, files: list) -> None:
        self._exec("UPDATE trash SET files=? WHERE id=?", (json.dumps(files, ensure_ascii=False), tid))

    def trash_del(self, tid: int) -> None:
        self._exec("DELETE FROM trash WHERE id=?", (tid,))

    # history
    def downloaded_ids(self, platform: str, ids: list[str]) -> set[str]:
        out: set[str] = set()
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            out |= {r["media_id"] for r in self._all(
                f"SELECT media_id FROM history WHERE platform=? AND media_id IN ({','.join('?' * len(chunk))})",
                (platform, *chunk))}
        return out

    def in_history(self, platform: str, media_id: str) -> dict | None:
        rows = self._all("SELECT * FROM history WHERE platform=? AND media_id=?", (platform, media_id))
        return rows[0] if rows else None

    def add_history(self, platform: str, media_id: str, url: str, title: str, thumb: str, files: list,
                    project: str = "") -> None:
        self._exec(
            "INSERT OR REPLACE INTO history (platform, media_id, url, title, thumb, files, finished, project) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (platform, media_id, url, title, thumb, json.dumps(files, ensure_ascii=False), time.time(), project),
        )

    def set_history_place(self, platform: str, media_id: str, files: list, project: str) -> None:
        self._exec("UPDATE history SET files=?, project=? WHERE platform=? AND media_id=?",
                   (json.dumps(files, ensure_ascii=False), project, platform, media_id))

    def places(self) -> list[dict]:
        """Every record that names files: {"t": table, "id": rowid, "files", "project"}."""
        return [r for t in ("jobs", "history")
                for r in self._all(f"SELECT '{t}' AS t, rowid AS id, files, project FROM {t}")]

    def set_places(self, rows: list[dict]) -> None:
        """All or nothing."""
        with self._lock, self._db:
            for r in rows:
                self._db.execute(f"UPDATE {r['t']} SET files=?, project=? WHERE rowid=?", (r["files"], r["project"], r["id"]))

    def history_projects(self) -> list[dict]:
        return self._all("SELECT DISTINCT project FROM history WHERE project<>''")

    def history(self, query: str = "", limit: int = 300) -> list[dict]:
        like = f"%{query}%"
        return self._all(
            "SELECT * FROM history WHERE title LIKE ? OR url LIKE ? OR media_id LIKE ? "
            "ORDER BY finished DESC LIMIT ?",
            (like, like, like, limit),
        )

    def history_ids(self, platform: str) -> set[str]:
        return {r["media_id"] for r in self._all("SELECT media_id FROM history WHERE platform=?", (platform,))}

    def dims(self, path: str, mtime: float) -> tuple[int, int] | None:
        r = self._all("SELECT w, h FROM dims WHERE path=? AND mtime=?", (path, mtime))
        return (r[0]["w"], r[0]["h"]) if r else None

    def set_dims(self, path: str, mtime: float, w: int, h: int) -> None:
        self._exec("INSERT OR REPLACE INTO dims VALUES (?,?,?,?)", (path, mtime, w, h))

    def used(self) -> list[dict]:
        return self._all("SELECT platform, media_id, ts FROM used")

    def mark_used(self, platform: str, media_id: str, on: bool = True) -> None:
        if on:  # the first date stays
            self._exec("INSERT OR IGNORE INTO used VALUES (?,?,?)", (platform, media_id, time.time()))
        else:
            self._exec("DELETE FROM used WHERE platform=? AND media_id=?", (platform, media_id))

    def delete_history(self, platform: str, media_id: str) -> None:
        self._exec("DELETE FROM history WHERE platform=? AND media_id=?", (platform, media_id))
