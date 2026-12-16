"""🎵 / #️⃣ Sounds and hashtags about to trend (port of tiktok-video-virals trends.py + trend_collect.py).

Local signal: how many *new* videos (by post time) use a sound/hashtag per day in the collected data.
Global signal (overrides it when present): total TikTok videos using it, snapshotted each pass, so
two passes a few hours apart give videos/day and %/day across all of TikTok.
"""
from __future__ import annotations

import time
from collections import defaultdict

from core.errors import Blocked, DownloadError, NetworkError, NotFound
from engines import tiktok_search as tts
from viral import db
from viral.collect import GENERIC

ORIGINAL_SOUND = ("original sound", "âm thanh gốc", "nhạc nền", "som original", "sonido original", "原声")
STATUS_RANK = {"boom": 0, "new": 1, "up": 2, "flat": 3, "down": 4}


def _recent_items(kind: str, days: int, niche: str = "") -> list[tuple]:
    """(key, label, video_id, created_ts, velocity, views, score, handle) for videos posted in `days`."""
    con = db.connect()
    since = time.time() - days * 86400
    nf = ("AND EXISTS (SELECT 1 FROM video_sources vs WHERE vs.video_id=s.id AND vs.niche=?)" if niche else "")
    args = [since] + ([niche] if niche else [])
    if kind == "sound":
        q = f"""SELECT v.music_id, COALESCE(v.music_title, '(không tên)'), s.id, s.created_ts, s.velocity, s.views,
                       s.score, a.handle
                FROM scores s JOIN videos v ON v.id=s.id LEFT JOIN authors a ON a.id=v.author_id
                WHERE s.platform='tiktok' AND COALESCE(s.region, '')='' AND v.music_id IS NOT NULL AND v.music_id != '' AND s.created_ts >= ? {nf}"""
        return [tuple(r) for r in con.execute(q, args)]
    q = f"""SELECT t.tag, '#' || t.tag, s.id, s.created_ts, s.velocity, s.views, s.score, a.handle
            FROM scores s JOIN video_tags t ON t.video_id=s.id JOIN videos v ON v.id=s.id
            LEFT JOIN authors a ON a.id=v.author_id
            WHERE s.created_ts >= ? AND length(t.tag) > 1 AND COALESCE(s.region, '')='' {nf}"""
    return [tuple(r) for r in con.execute(q, args) if r[0] not in GENERIC]


def global_growth(kind: str, window_hours: float = 30) -> dict[str, dict]:
    since = db.ts_iso(time.time() - window_hours * 3600)
    first: dict[str, tuple] = {}
    last: dict[str, tuple] = {}
    for key, at, cnt, label in db.connect().execute(
            "SELECT key, captured_at, content_count, label FROM item_snapshots WHERE kind=? AND captured_at>=? "
            "ORDER BY captured_at", (kind, since)):
        if cnt is None:
            continue
        first.setdefault(key, (at, cnt))
        last[key] = (at, cnt, label)
    out = {}
    for key, (at1, c1, label) in last.items():
        at0, c0 = first[key]
        hours = ((db.iso_ts(at1) or 0) - (db.iso_ts(at0) or 0)) / 3600
        per_day = pct = None
        if hours >= 1.5:
            per_day = round((c1 - c0) / hours * 24)
            pct = round(100 * per_day / max(c0, 1), 1)
        out[key] = {"key": key, "label": label, "total": c1, "per_day": per_day, "pct_day": pct,
                    "hours": round(hours, 1)}
    return out


def compute(kind: str = "sound", days: int = 7, min_recent: int = 3, niche: str = "", now: float | None = None) -> list[dict]:
    now = now or time.time()
    items = _recent_items(kind, days, niche)
    if not items:
        return []
    agg: dict[str, dict] = {}
    for key, label, vid, cts, vel, views, score, handle in items:
        a = agg.get(key)
        if a is None:
            a = agg[key] = {"key": key, "label": label, "ids": {}, "daily_ids": [set() for _ in range(days)],
                            "views": 0, "vph": 0.0, "creators": set()}
        if vid in a["ids"]:
            continue
        a["ids"][vid] = score or 0
        day = min(days - 1, max(0, int((now - cts) // 86400)))
        a["daily_ids"][day].add(vid)
        a["views"] += views or 0
        a["vph"] += vel or 0
        if handle:
            a["creators"].add(handle)
    gg = global_growth(kind)
    out = []
    for key, a in agg.items():
        counts = [len(s) for s in a["daily_ids"]]
        recent, prior = counts[0], counts[1:]
        base = sum(prior) / len(prior) if prior else 0
        growth = (recent + 1) / (base + 1)
        creators = len(a["creators"])
        if kind == "sound" and any(o in a["label"].lower() for o in ORIGINAL_SOUND) and creators < 3:
            continue
        if growth >= 3 and recent >= 5:
            status = "boom"
        elif sum(prior) == 0 and recent >= min_recent:
            status = "new"
        elif growth >= 1.5 and recent >= min_recent:
            status = "up"
        elif growth <= 0.5 and base >= 2:
            status = "down"
        else:
            status = "flat"
        g = gg.get(key) or {}
        per_day, pct = g.get("per_day"), g.get("pct_day")
        if per_day is not None:
            status = "boom" if pct >= 25 and per_day >= 200 else "up" if pct >= 5 and per_day >= 30 else "flat"
        videos = len(a["ids"])
        if videos < 2 and per_day is None:
            continue
        out.append({
            "key": key, "label": a["label"], "status": status, "recent": recent, "base": round(base, 2),
            "growth": round(growth, 2), "daily": counts[::-1], "videos": videos, "creators": creators,
            "views": a["views"], "vph": round(a["vph"]), "total": g.get("total"), "per_day": per_day,
            "pct_day": pct, "top_ids": [k for k, _ in sorted(a["ids"].items(), key=lambda x: -x[1])[:6]],
            "url": f"https://www.tiktok.com/music/x-{key}" if kind == "sound" else f"https://www.tiktok.com/tag/{key}",
        })
    out.sort(key=lambda r: (STATUS_RANK[r["status"]], -(r["per_day"] if r["per_day"] is not None else -1),
                            -r["growth"], -r["recent"], -r["vph"]))
    return out


# ------------------------------------------------------------------ collection side
def candidates(kind: str, n_new: int, n_keep: int) -> list[tuple[str, str]]:
    """Items carried by the fastest recent videos, plus the ones already rising across TikTok."""
    v: dict[str, float] = defaultdict(float)
    labels: dict[str, str] = {}
    for key, label, _vid, _c, vel, *_ in _recent_items(kind, 7):
        v[key] += vel or 0
        labels.setdefault(key, label)
    fresh = [(k, labels[k]) for k in sorted(v, key=lambda k: -v[k])[:n_new]]
    gg = sorted((g for g in global_growth(kind).values() if g["per_day"] and g["per_day"] > 0),
                key=lambda g: -g["per_day"])[:n_keep]
    keep = [(g["key"], g["label"]) for g in gg]
    return list(dict.fromkeys(fresh + keep))


def track(region: str = "VN", sounds=(30, 15), tags=(20, 10), log=print, breaker=None) -> int:
    ts = db.now_iso()
    con = db.connect()
    done = 0
    for kind, (n_new, n_keep) in (("sound", sounds), ("tag", tags)):
        for key, label in candidates(kind, n_new, n_keep):
            try:
                if kind == "sound":
                    d = tts._call("music/detail", {**tts._base_params(region), "musicId": key})
                    mi = d.get("musicInfo") or {}
                    st = mi.get("statsV2") or mi.get("stats") or {}
                    row = (kind, key, ts, db._i(st.get("videoCount")), None,
                           (mi.get("music") or {}).get("title") or label)
                else:
                    d = tts._call("challenge/detail", {**tts._base_params(region), "challengeName": key})
                    info = d.get("challengeInfo") or {}
                    st = info.get("statsV2") or info.get("stats") or {}
                    if not (info.get("challenge") or {}).get("id"):
                        continue
                    row = (kind, key, ts, db._i(st.get("videoCount")), db._i(st.get("viewCount")), "#" + key)
                if row[3] is None:
                    continue
                con.execute("INSERT OR REPLACE INTO item_snapshots VALUES (?,?,?,?,?,?)", row)
                con.commit()
                done += 1
                if breaker:
                    breaker.ok()
            except NotFound:
                continue
            except DownloadError as e:
                if breaker:
                    breaker.fail(e)  # raises RunAborted after a few blocks in a row
                elif isinstance(e, (Blocked, NetworkError)):
                    return done
    log(f"Trend: chụp {done} âm thanh/hashtag")
    return done
