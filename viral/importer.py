"""Import F:\\tiktok-video-virals\\data\\tiktok.db (read-only) + its hashtag lists into viral.db.

INSERT OR IGNORE everywhere: running it twice changes nothing.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from viral import db

TABLES = [  # (table, columns) - same layout on both sides
    ("authors", "id, handle, nickname, followers, video_count, total_likes, verified, updated_at"),
    ("videos", "id, url, author_id, description, cover_url, music_id, music_title, duration_ms, "
               "created_at, first_seen, last_seen, platform"),
    ("video_tags", "video_id, tag"),
    ("video_sources", "video_id, hashtag, niche"),
    ("snapshots", "video_id, captured_at, views, likes, comments, shares, saves"),
    ("hashtags", "name, hashtag_id, view_count, content_count, updated_at"),
    ("runs", "started_at, finished_at, videos_seen, errors, note"),
    ("downloads", "video_id, path, size_bytes, downloaded_at"),
    ("item_snapshots", "kind, key, captured_at, content_count, view_count, label"),
    ("ideas", "video_id, title, note, status, source, created_at, updated_at"),
    # GĐ 7c: videos already announced on Telegram are not announced again; saved AI analyses
    ("alerts", "video_id, sent_at, score"),
    ("notify_state", "key, value"),
    ("ai_analyses", "video_id, created_at, model, has_transcript, frames, transcript, result_md, "
                    "input_tokens, output_tokens, cost_usd"),
]
DEFAULT_GUESS = Path(r"F:\tiktok-video-virals\data\tiktok.db")


def parse_hashtag_yaml(text: str) -> list[tuple[str, str]]:
    """Only the two shapes TVV writes, under a top-level `hashtags:` key:
         - { name: vietnam, niche: Du lịch }        and        - name: rubik
                                                                  niche: rubik
    Avoids bundling pyyaml for two lists."""
    out, cur, inside = [], None, False
    for raw in text.splitlines():
        line = raw.split(" #", 1)[0].rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not raw.startswith((" ", "-", "\t")):  # a top-level key
            inside = line.startswith("hashtags:")
            continue
        if not inside:
            continue
        s = line.strip()
        m = re.match(r"-\s*\{(.*)\}\s*$", s)
        if m:
            d = dict((k.strip(), v.strip().strip("'\"")) for k, v in
                     (p.split(":", 1) for p in m.group(1).split(",") if ":" in p))
            if d.get("name"):
                out.append((d["name"], d.get("niche") or d["name"]))
            continue
        m = re.match(r"(-\s*)?(name|niche):\s*(.*)$", s)
        if m:
            key, val = m.group(2), m.group(3).strip().strip("'\"")
            if m.group(1):  # new list item
                cur = {}
                out.append(cur)
            if cur is not None:
                cur[key] = val
    res = []
    for x in out:
        if isinstance(x, tuple):
            res.append(x)
        elif x.get("name"):
            res.append((x["name"], x.get("niche") or x["name"]))
    return res


def import_tvv(path: str | Path, progress=lambda pct, msg: None) -> dict:
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Không thấy {path}")
    con = db.connect()
    con.commit()
    uri = "file:" + path.resolve().as_posix() + "?mode=ro"
    old = sqlite3.connect(uri, uri=True)
    old_tables = {r[0] for r in old.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    counts: dict[str, int] = {}
    for i, (table, cols) in enumerate(TABLES):
        if table not in old_tables:
            continue
        have = {r[1] for r in old.execute(f"PRAGMA table_info({table})")}
        use = [c.strip() for c in cols.split(",") if c.strip() in have]
        progress(int(100 * i / len(TABLES)), f"Đang nhập {table}…")
        before = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        verb = "INSERT OR IGNORE"
        if table == "runs":  # no natural key: skip rows already imported (same started_at)
            existing = {r[0] for r in con.execute("SELECT started_at FROM runs")}
        if table == "ideas":  # ids are local; dedupe on what the idea is
            existing_ideas = {tuple(r) for r in con.execute("SELECT video_id, title, created_at FROM ideas")}
        cur = old.execute(f"SELECT {', '.join(use)} FROM {table}")
        marks = ",".join("?" * len(use))
        while True:
            rows = cur.fetchmany(5000)
            if not rows:
                break
            if table == "runs":
                rows = [r for r in rows if r[0] not in existing]
            if table == "ideas":
                rows = [r for r in rows if (r[0], r[1], r[5]) not in existing_ideas]
            con.executemany(f"{verb} INTO {table} ({', '.join(use)}) VALUES ({marks})", rows)
        con.commit()
        counts[table] = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0] - before
    old.close()

    # hashtag lists: config.yaml (defaults) + watchlist.yaml (hunted niches)
    root = path.parent.parent
    added = 0
    for name, src in (("config.yaml", "default"), ("watchlist.yaml", "hunt")):
        f = root / name
        if f.is_file():
            for tag, niche in parse_hashtag_yaml(f.read_text(encoding="utf-8")):
                cur = con.execute("INSERT OR IGNORE INTO watch (tag, niche, source, enabled, added_at) "
                                  "VALUES (?,?,?,1,?)", (tag.lstrip("#").lower(), niche, src, db.now_iso()))
                added += cur.rowcount
    con.commit()
    counts["watch"] = added
    progress(100, "Đã nhập xong")
    return counts
