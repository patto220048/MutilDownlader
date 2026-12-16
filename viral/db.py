"""viral.db: same tables as tiktok-video-virals so its data imports 1:1.

Kept apart from data.db: the collector writes thousands of rows per pass and may run
from a scheduled `--collect` process while the app is open; WAL + busy_timeout lets both
work on the file without blocking the download queue's own database.
"""
from __future__ import annotations

import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from core.store import data_dir

SCHEMA = """
CREATE TABLE IF NOT EXISTS authors (
    id TEXT PRIMARY KEY, handle TEXT, nickname TEXT, followers INTEGER, video_count INTEGER,
    total_likes INTEGER, verified INTEGER, updated_at TEXT);
CREATE TABLE IF NOT EXISTS videos (
    id TEXT PRIMARY KEY, url TEXT, author_id TEXT, description TEXT, cover_url TEXT,
    music_id TEXT, music_title TEXT, duration_ms INTEGER, created_at TEXT,
    first_seen TEXT, last_seen TEXT, platform TEXT NOT NULL DEFAULT 'tiktok');
CREATE TABLE IF NOT EXISTS video_tags (video_id TEXT, tag TEXT, PRIMARY KEY (video_id, tag));
CREATE TABLE IF NOT EXISTS video_sources (video_id TEXT, hashtag TEXT, niche TEXT, PRIMARY KEY (video_id, hashtag));
CREATE TABLE IF NOT EXISTS snapshots (
    video_id TEXT, captured_at TEXT, views INTEGER, likes INTEGER, comments INTEGER,
    shares INTEGER, saves INTEGER, PRIMARY KEY (video_id, captured_at));
CREATE TABLE IF NOT EXISTS hashtags (
    name TEXT PRIMARY KEY, hashtag_id TEXT, view_count INTEGER, content_count INTEGER, updated_at TEXT);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT, finished_at TEXT,
    videos_seen INTEGER, errors INTEGER, note TEXT);
CREATE TABLE IF NOT EXISTS downloads (video_id TEXT PRIMARY KEY, path TEXT, size_bytes INTEGER, downloaded_at TEXT);
-- new in MutilDownlader
CREATE TABLE IF NOT EXISTS watch (
    tag TEXT PRIMARY KEY, niche TEXT, source TEXT, enabled INTEGER NOT NULL DEFAULT 1, added_at TEXT,
    region TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS scores (
    id TEXT PRIMARY KEY, platform TEXT, score REAL, niche_score REAL, best_niche TEXT,
    niche_rank INTEGER, niche_size INTEGER, velocity REAL, measured INTEGER, engagement REAL,
    outlier REAL, accel REAL, trend TEXT, momentum REAL, views INTEGER, likes INTEGER,
    comments INTEGER, shares INTEGER, saves INTEGER, created_ts REAL, snaps INTEGER, region TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS item_snapshots (
    kind TEXT, key TEXT, captured_at TEXT, content_count INTEGER, view_count INTEGER, label TEXT,
    PRIMARY KEY (kind, key, captured_at));
CREATE TABLE IF NOT EXISTS ideas (
    id INTEGER PRIMARY KEY AUTOINCREMENT, video_id TEXT, title TEXT, note TEXT,
    status TEXT NOT NULL DEFAULT 'idea', source TEXT, created_at TEXT, updated_at TEXT);
-- GĐ 7c (same names as TVV)
CREATE TABLE IF NOT EXISTS alerts (video_id TEXT PRIMARY KEY, sent_at TEXT, score REAL);
CREATE TABLE IF NOT EXISTS notify_state (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS yt_quota (day TEXT PRIMARY KEY, units INTEGER);
CREATE TABLE IF NOT EXISTS yt_state (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS ai_analyses (
    video_id TEXT PRIMARY KEY, created_at TEXT, model TEXT, has_transcript INTEGER, frames INTEGER,
    transcript TEXT, result_md TEXT, input_tokens INTEGER, output_tokens INTEGER, cost_usd REAL);
-- GĐ 9: the user's own channel (kept apart from the viral tables and their scores)
CREATE TABLE IF NOT EXISTS my_videos (
    id TEXT PRIMARY KEY, channel_id TEXT, title TEXT, published_ts REAL, duration INTEGER, thumb TEXT,
    views INTEGER, likes INTEGER, comments INTEGER, updated_ts REAL);
CREATE TABLE IF NOT EXISTS my_channels (
    id TEXT PRIMARY KEY, url TEXT, title TEXT, thumb TEXT, uploads TEXT, subs INTEGER, video_count INTEGER,
    total_views INTEGER, added_ts REAL, synced_ts REAL);
CREATE TABLE IF NOT EXISTS my_kw (channel_id TEXT, query TEXT, weight REAL, enabled INTEGER, added_ts REAL,
    PRIMARY KEY (channel_id, query));
CREATE TABLE IF NOT EXISTS my_used (channel_id TEXT, video_id TEXT, ts REAL, PRIMARY KEY (channel_id, video_id));
CREATE TABLE IF NOT EXISTS my_snaps (video_id TEXT, ts REAL, views INTEGER, likes INTEGER, comments INTEGER,
    PRIMARY KEY (video_id, ts));
CREATE INDEX IF NOT EXISTS idx_item_snap ON item_snapshots(kind, key, captured_at);
CREATE INDEX IF NOT EXISTS idx_ideas_video ON ideas(video_id);
CREATE INDEX IF NOT EXISTS idx_tags_tag ON video_tags(tag);
CREATE INDEX IF NOT EXISTS idx_snap_video ON snapshots(video_id, captured_at);
CREATE INDEX IF NOT EXISTS idx_videos_created ON videos(created_at);
CREATE INDEX IF NOT EXISTS idx_sources_niche ON video_sources(niche, video_id);
CREATE INDEX IF NOT EXISTS idx_scores_score ON scores(platform, score);
"""

_local = threading.local()
_path_override: Path | None = None


def db_path() -> Path:
    return _path_override or data_dir() / "viral.db"


def set_path(p: Path | None) -> None:  # tests
    global _path_override
    _path_override = p
    _local.__dict__.clear()


def connect() -> sqlite3.Connection:
    """One connection per thread (sqlite objects must not cross threads)."""
    con = getattr(_local, "con", None)
    if con is None:
        con = sqlite3.connect(db_path(), timeout=30, uri=False)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=NORMAL")
        con.executescript(SCHEMA)
        cols = {r[1] for r in con.execute("PRAGMA table_info(videos)")}
        if "platform" not in cols:
            con.execute("ALTER TABLE videos ADD COLUMN platform TEXT NOT NULL DEFAULT 'tiktok'")
        if "region" not in {r[1] for r in con.execute("PRAGMA table_info(watch)")}:
            con.execute("ALTER TABLE watch ADD COLUMN region TEXT DEFAULT ''")  # '' = home; 'US' = a US niche
        if "region" not in {r[1] for r in con.execute("PRAGMA table_info(scores)")}:
            con.execute("ALTER TABLE scores ADD COLUMN region TEXT DEFAULT ''")  # '' = home country
        con.commit()
        _local.con = con
    return con


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def iso_ts(s: str | None) -> float | None:
    if not s:
        return None
    try:
        return datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None


def ts_iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_meta(key: str, default: str = "") -> str:
    r = connect().execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return r["value"] if r else default


def set_meta(key: str, value) -> None:
    con = connect()
    con.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (key, str(value)))
    con.commit()


def try_lock(name: str, ttl: float = 3600) -> bool:
    """Cross-process lock in the DB (app thread vs scheduled --collect). Stale after ttl."""
    con = connect()
    now = time.time()
    with con:
        con.execute("BEGIN IMMEDIATE")
        r = con.execute("SELECT value FROM meta WHERE key=?", (f"lock:{name}",)).fetchone()
        if r and now - float(r["value"] or 0) < ttl:
            return False
        con.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (f"lock:{name}", str(now)))
    return True


def unlock(name: str) -> None:
    con = connect()
    con.execute("DELETE FROM meta WHERE key=?", (f"lock:{name}",))
    con.commit()


# ---------------------------------------------------------------- saving TikTok web items
def _i(x) -> int | None:
    try:
        return int(x) if x not in (None, "") else None
    except (TypeError, ValueError):
        return None


def save_web_item(con: sqlite3.Connection, it: dict, hashtag: str | None, niche: str | None, ts: str) -> str | None:
    """Upsert one TikTok web-API item (itemList entry or itemStruct) and add a snapshot."""
    vid = str(it.get("id") or "")
    if not vid:
        return None
    a = it.get("author") or {}
    ast = it.get("authorStatsV2") or it.get("authorStats") or {}
    author_id = str(a.get("id") or a.get("uniqueId") or "")
    handle = a.get("uniqueId") or ""
    con.execute(
        """INSERT INTO authors (id, handle, nickname, followers, video_count, total_likes, verified, updated_at)
           VALUES (?,?,?,?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET handle=excluded.handle, nickname=excluded.nickname,
             followers=COALESCE(excluded.followers, authors.followers),
             video_count=COALESCE(excluded.video_count, authors.video_count),
             total_likes=COALESCE(excluded.total_likes, authors.total_likes),
             verified=excluded.verified, updated_at=excluded.updated_at""",
        (author_id, handle, a.get("nickname"), _i(ast.get("followerCount")), _i(ast.get("videoCount")),
         _i(ast.get("heartCount") or ast.get("heart")), int(bool(a.get("verified"))), ts))
    v = it.get("video") or {}
    m = it.get("music") or {}
    created = _i(it.get("createTime"))
    con.execute(
        """INSERT INTO videos (id, url, author_id, description, cover_url, music_id, music_title,
                               duration_ms, created_at, first_seen, last_seen, platform)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,'tiktok')
           ON CONFLICT(id) DO UPDATE SET cover_url=COALESCE(excluded.cover_url, videos.cover_url),
             description=excluded.description, last_seen=excluded.last_seen""",
        (vid, f"https://www.tiktok.com/@{handle or 'user'}/video/{vid}", author_id, it.get("desc"),
         v.get("originCover") or v.get("cover") or None, str(m.get("id") or "") or None, m.get("title"),
         (_i(v.get("duration")) or 0) * 1000 or None, ts_iso(created) if created else None, ts, ts))
    tags = {(x.get("hashtagName") or "").lower() for x in it.get("textExtra") or []}
    tags |= {(c.get("title") or "").lower() for c in it.get("challenges") or []}
    for t in tags - {""}:
        con.execute("INSERT OR IGNORE INTO video_tags VALUES (?,?)", (vid, t))
    if hashtag:
        con.execute("INSERT OR IGNORE INTO video_sources VALUES (?,?,?)", (vid, hashtag, niche))
    s = it.get("statsV2") or it.get("stats") or {}
    con.execute("INSERT OR REPLACE INTO snapshots VALUES (?,?,?,?,?,?,?)",
                (vid, ts, _i(s.get("playCount")), _i(s.get("diggCount")), _i(s.get("commentCount")),
                 _i(s.get("shareCount")), _i(s.get("collectCount"))))
    return vid


def save_flat_entry(con: sqlite3.Connection, e: dict, source: str, niche: str, ts: str) -> str | None:
    """A yt-dlp flat-playlist entry (channel listing): no follower count available."""
    vid = str(e.get("id") or "")
    if not vid:
        return None
    handle = e.get("uploader") or ""
    author_id = str(e.get("channel_id") or handle)
    con.execute("""INSERT INTO authors (id, handle, nickname, updated_at) VALUES (?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET handle=excluded.handle, nickname=excluded.nickname""",
                (author_id, handle, e.get("channel") or handle, ts))
    thumbs = [t.get("url") for t in e.get("thumbnails") or [] if t.get("url")]
    created = _i(e.get("timestamp"))
    desc = e.get("description") or e.get("title") or ""
    con.execute(
        """INSERT INTO videos (id, url, author_id, description, cover_url, music_title, duration_ms,
                               created_at, first_seen, last_seen, platform)
           VALUES (?,?,?,?,?,?,?,?,?,?,'tiktok')
           ON CONFLICT(id) DO UPDATE SET cover_url=COALESCE(excluded.cover_url, videos.cover_url),
             last_seen=excluded.last_seen""",
        (vid, e.get("url") or f"https://www.tiktok.com/@{handle}/video/{vid}", author_id, desc,
         thumbs[-1] if thumbs else None, e.get("track"), int((e.get("duration") or 0) * 1000) or None,
         ts_iso(created) if created else None, ts, ts))
    import re
    for t in set(re.findall(r"#([^\s#]+)", desc.lower())):
        con.execute("INSERT OR IGNORE INTO video_tags VALUES (?,?)", (vid, t))
    con.execute("INSERT OR IGNORE INTO video_sources VALUES (?,?,?)", (vid, source, niche))
    con.execute("INSERT OR REPLACE INTO snapshots VALUES (?,?,?,?,?,?,?)",
                (vid, ts, _i(e.get("view_count")), _i(e.get("like_count")), _i(e.get("comment_count")),
                 _i(e.get("repost_count")), _i(e.get("save_count"))))
    return vid
