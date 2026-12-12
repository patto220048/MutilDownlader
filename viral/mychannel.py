"""Track the user's own YouTube channels (tab 📈 Kênh tôi) and learn what works on each.

sync_all(): every collection pass, each channel at most once per SYNC_MIN_GAP: list the newest
uploads and snapshot the stats of videos published in the last TRACK_DAYS. A channel's first sync
back-fills up to BACKFILL uploads (only their current totals). Cost: ~2–4 quota units per channel.

summary(channel): views at 24 h / 48 h after publishing (interpolated between snapshots, publish
time = 0 views), each video against the channel's usual level, title phrases and posting hours that
do better or worse than the videos published around them. overview(): all channels side by side.
"""
from __future__ import annotations

import re
import statistics
import time
from collections import defaultdict
from datetime import datetime, timezone

from viral import db

TRACK_DAYS = 14
BACKFILL = 200
SYNC_MIN_GAP = 50 * 60
NEIGHBOURS = 10           # a settled video is compared with this many published around it
SETTLED_DAYS = 3          # patterns compare videos at least this old (their totals have mostly settled)
VN = 7 * 3600
H = 3600


def _iso_ts(iso: str) -> float:
    try:
        return datetime.strptime(iso[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
    except (TypeError, ValueError):
        return 0.0


def _secs(iso: str) -> int:
    m = re.fullmatch(r"P(?:\d+D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0) if m else 0


def channels() -> list[dict]:
    return [dict(r) for r in db.connect().execute("SELECT * FROM my_channels ORDER BY added_ts")]


def _migrate(s: dict) -> None:
    """The single channel of the first version (Settings my_channel_url) becomes the first tracked one."""
    con = db.connect()
    if con.execute("SELECT 1 FROM my_channels LIMIT 1").fetchone():
        return
    url = (s.get("my_channel_url") or "").strip()
    old = con.execute("SELECT value FROM yt_state WHERE key='my_channel'").fetchone()
    up = con.execute("SELECT value FROM yt_state WHERE key='my_uploads'").fetchone()
    if url and old and up:
        con.execute("INSERT OR IGNORE INTO my_channels (id, url, title, uploads, added_ts, synced_ts) VALUES (?,?,?,?,?,?)",
                    (old["value"], url, "", up["value"], time.time(), 0))
        con.commit()


def add(s: dict, url: str) -> dict:
    """Resolve a channel link and start tracking it (its first sync is done by the caller)."""
    from viral.youtube import YouTube
    if not s.get("yt_key"):
        raise RuntimeError("Cần YouTube API key (Cài đặt → YouTube).")
    url = (url or "").strip()
    m = re.search(r"@([\w.\-]+)", url)
    cid = re.search(r"channel/(UC[\w-]{22})", url)
    if not m and not cid:
        raise RuntimeError("Dán link kênh dạng https://www.youtube.com/@tenkenh")
    q = {"id": cid.group(1)} if cid else {"forHandle": "@" + m.group(1)}
    items = YouTube(s["yt_key"])._get("channels", 1, part="snippet,statistics,contentDetails", **q).get("items") or []
    if not items:
        raise RuntimeError("Không tìm thấy kênh này trên YouTube.")
    c = items[0]
    con = db.connect()
    con.execute("INSERT OR IGNORE INTO my_channels (id, url, title, uploads, added_ts, synced_ts) VALUES (?,?,?,?,?,0)",
                (c["id"], url, c["snippet"]["title"], c["contentDetails"]["relatedPlaylists"]["uploads"], time.time()))
    _save_meta(con, c)
    con.commit()
    return {"id": c["id"], "title": c["snippet"]["title"]}


def _save_meta(con, c: dict) -> None:
    sn, st = c.get("snippet", {}), c.get("statistics", {})
    th = sn.get("thumbnails") or {}
    con.execute("UPDATE my_channels SET title=?, thumb=?, subs=?, video_count=?, total_views=? WHERE id=?",
                (sn.get("title", ""), (th.get("default") or {}).get("url", ""), int(st.get("subscriberCount") or 0),
                 int(st.get("videoCount") or 0), int(st.get("viewCount") or 0), c["id"]))


def remove(channel_id: str) -> None:
    con = db.connect()
    ids = [r["id"] for r in con.execute("SELECT id FROM my_videos WHERE channel_id=?", (channel_id,))]
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        con.execute(f"DELETE FROM my_snaps WHERE video_id IN ({','.join('?' * len(chunk))})", chunk)
    con.execute("DELETE FROM my_videos WHERE channel_id=?", (channel_id,))
    con.execute("DELETE FROM my_channels WHERE id=?", (channel_id,))
    con.commit()


def sync_channel(s: dict, ch: dict, log=print) -> dict:
    from viral.youtube import YouTube
    yt = YouTube(s["yt_key"])
    cid, up = ch["id"], ch["uploads"]
    con = db.connect()
    meta = yt._get("channels", 1, part="snippet,statistics", id=cid).get("items") or []
    if meta:
        _save_meta(con, meta[0])
    first = not con.execute("SELECT 1 FROM my_videos WHERE channel_id=? LIMIT 1", (cid,)).fetchone()
    want = BACKFILL if first else 50
    ids, token = [], None
    while len(ids) < want:
        r = yt._get("playlistItems", 1, part="contentDetails", playlistId=up, maxResults=50, pageToken=token)
        ids += [i["contentDetails"]["videoId"] for i in r.get("items") or []]
        token = r.get("nextPageToken")
        if not token:
            break
    since = time.time() - TRACK_DAYS * 86400
    known = {r["id"] for r in con.execute("SELECT id FROM my_videos WHERE channel_id=?", (cid,))}
    recent = [r["id"] for r in con.execute("SELECT id FROM my_videos WHERE channel_id=? AND published_ts>=?", (cid, since))]
    todo = list(dict.fromkeys([i for i in ids if i not in known] + recent + ids[:20]))
    now = time.time()
    n = 0
    for v in yt.videos(todo):
        sn, st, cd = v["snippet"], v.get("statistics", {}), v.get("contentDetails", {})
        th = sn.get("thumbnails") or {}
        views, likes, comments = (int(st[k]) if st.get(k) is not None else None
                                  for k in ("viewCount", "likeCount", "commentCount"))
        con.execute("INSERT OR REPLACE INTO my_videos VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (v["id"], cid, sn.get("title", ""), _iso_ts(sn.get("publishedAt", "")), _secs(cd.get("duration", "")),
                     (th.get("medium") or th.get("default") or {}).get("url", ""), views, likes, comments, now))
        if views is not None:
            con.execute("INSERT OR REPLACE INTO my_snaps VALUES (?,?,?,?,?)", (v["id"], now, views, likes, comments))
        n += 1
    con.execute("UPDATE my_channels SET synced_ts=? WHERE id=?", (now, cid))
    con.commit()
    log(f"Kênh {ch.get('title') or cid}: cập nhật {n} video" + (" (lần đầu: lấy cả video cũ)" if first else ""))
    return {"channel": cid, "updated": n, "first": first}


def sync_all(s: dict, log=print, force: bool = False, only: str | None = None) -> list[dict]:
    if not s.get("yt_key"):
        return []
    _migrate(s)
    out = []
    for ch in channels():
        if only and ch["id"] != only:
            continue
        if not force and time.time() - (ch["synced_ts"] or 0) < SYNC_MIN_GAP:
            continue
        try:
            out.append(sync_channel(s, ch, log))
        except Exception as e:  # noqa: BLE001 — one channel failing must not stop the others
            log(f"Kênh {ch.get('title') or ch['id']} LỖI {e}")
            out.append({"channel": ch["id"], "error": str(e)})
    return out


def sync(s: dict, log=print, force: bool = False) -> list[dict]:  # the collector's entry point
    return sync_all(s, log, force)


# ------------------------------------------------------------------ analysis
def views_at(pub: float, snaps: list[tuple[float, int]], hours: float) -> int | None:
    """Views `hours` after publishing, linear between the two points around it (publish = 0 views).
    None when the nearest points are too far apart to say."""
    target = pub + hours * H
    pts = [(pub, 0)] + sorted(p for p in snaps if p[0] > pub)
    before = [p for p in pts if p[0] <= target]
    after = [p for p in pts if p[0] >= target]
    if not after:
        return None
    a, b = before[-1], after[0]
    if b[0] - a[0] > hours * H + 6 * H:  # e.g. only a snapshot 3 days later: no 24 h figure
        return None
    if b[0] == a[0]:
        return int(b[1])
    return int(a[1] + (b[1] - a[1]) * (target - a[0]) / (b[0] - a[0]))


def _words(title: str) -> list[str]:
    t = re.sub(r"#\S+", " ", title or "").lower()
    return re.findall(r"[0-9a-zà-ỹđ]+", t)


def _phrases(title: str) -> set[str]:
    w = _words(title)
    return {" ".join(w[i:i + n]) for n in (2, 3) for i in range(len(w) - n + 1)}


def _med(v: list) -> float | None:
    v = [x for x in v if x is not None]
    return statistics.median(v) if v else None


def summary(channel_id: str | None = None) -> dict:
    con = db.connect()
    cid = channel_id or next((c["id"] for c in channels()), None)
    if not cid:
        return {"videos": [], "tracked": 0}
    ch = con.execute("SELECT * FROM my_channels WHERE id=?", (cid,)).fetchone()
    rows = [dict(r) for r in con.execute("SELECT * FROM my_videos WHERE channel_id=? ORDER BY published_ts DESC", (cid,))]
    snaps: dict[str, list] = defaultdict(list)
    for r in con.execute("SELECT s.video_id, s.ts, s.views FROM my_snaps s JOIN my_videos v ON v.id=s.video_id "
                         "WHERE v.channel_id=?", (cid,)):
        snaps[r["video_id"]].append((r["ts"], r["views"]))
    now = time.time()
    for r in rows:
        r["age_h"] = (now - r["published_ts"]) / H if r["published_ts"] else None
        r["v24"] = views_at(r["published_ts"], snaps[r["id"]], 24) if r["published_ts"] else None
        r["v48"] = views_at(r["published_ts"], snaps[r["id"]], 48) if r["published_ts"] else None
        r["snaps"] = len(snaps[r["id"]])
    settled = [r for r in rows if r["age_h"] and r["age_h"] >= SETTLED_DAYS * 24 and r["views"] is not None]
    med_total = _med([r["views"] for r in settled])
    # a channel grows: compare each settled video with the ~10 settled videos published around it
    order = sorted(settled, key=lambda r: r["published_ts"])
    for i, r in enumerate(order):
        near = [x["views"] for x in order[max(0, i - NEIGHBOURS // 2): i] + order[i + 1: i + 1 + NEIGHBOURS // 2]]
        m = _med(near)
        r["rel"] = r["views"] / m if m else None
    med24 = _med([r["v24"] for r in rows])
    med48 = _med([r["v48"] for r in rows])
    for r in rows:
        # against the usual level: 48 h when known, else 24 h, else the settled total
        if r["v48"] is not None and med48:
            r["vs"], r["vs_basis"] = r["v48"] / med48, "48h"
        elif r["v24"] is not None and med24:
            r["vs"], r["vs_basis"] = r["v24"] / med24, "24h"
        elif r.get("rel") is not None:
            r["vs"], r["vs_basis"] = r["rel"], "tổng"
        else:
            r["vs"], r["vs_basis"] = None, ""
    # title phrases (settled videos, totals)
    by_phrase: dict[str, list] = defaultdict(list)
    for r in settled:
        if r.get("rel") is None:
            continue
        for p in _phrases(r["title"]):
            by_phrase[p].append(r)
    phrases = []
    if len(settled) >= 10:
        cap = len(settled) * 0.5
        for p, rs in by_phrase.items():
            if 3 <= len(rs) <= cap:
                phrases.append({"phrase": p, "n": len(rs), "median": _med([r["views"] for r in rs]),
                                "lift": round(_med([r["rel"] for r in rs]), 2), "_ids": frozenset(r["id"] for r in rs)})
        # phrases found in exactly the same videos ("khoảnh khắc hài" / "khắc hài hước"): keep the longest
        best: dict[frozenset, dict] = {}
        for x in phrases:
            k = x.pop("_ids")
            if k not in best or len(x["phrase"]) > len(best[k]["phrase"]):
                best[k] = x
        phrases = list(best.values())
    top = sorted([p for p in phrases if p["lift"] >= 1.2], key=lambda x: -x["lift"])[:10]
    low = sorted([p for p in phrases if p["lift"] <= 0.8], key=lambda x: x["lift"])[:6]
    # posting hour (Vietnam time), 3-hour slots
    slots: dict[int, list] = defaultdict(list)
    for r in settled:
        if r.get("rel") is not None:
            slots[int(((r["published_ts"] + VN) % 86400) // (3 * H))].append(r)
    slots = {k: v for k, v in slots.items() if len(v) >= 3}
    hours = [{"slot": f"{k * 3:02d}–{k * 3 + 3:02d}h", "n": len(v), "median": _med([r["views"] for r in v]),
              "lift": round(_med([r["rel"] for r in v]), 2)} for k, v in sorted(slots.items())]
    week = [r for r in rows if r["age_h"] is not None and r["age_h"] <= 7 * 24]
    return {"channel": cid, "tracked": len(rows), "settled": len(settled), "median_total": med_total,
            "median24": med24, "median48": med48, "n24": sum(r["v24"] is not None for r in rows),
            "n48": sum(r["v48"] is not None for r in rows), "week_count": len(week),
            "week_views": sum(r["views"] or 0 for r in week), "videos": rows[:150], "top_phrases": top,
            "low_phrases": low, "hours": hours, "synced": (ch["synced_ts"] if ch else 0) or 0,
            "info": dict(ch) if ch else {}}


def overview() -> list[dict]:
    """Every tracked channel side by side: size, last 7 / 30 days, usual views, best recent video."""
    con = db.connect()
    now = time.time()
    out = []
    for ch in channels():
        rows = [dict(r) for r in con.execute("SELECT id, title, published_ts, views FROM my_videos WHERE channel_id=?",
                                             (ch["id"],))]
        w7 = [r for r in rows if r["published_ts"] and now - r["published_ts"] <= 7 * 86400]
        w30 = [r for r in rows if r["published_ts"] and now - r["published_ts"] <= 30 * 86400]
        settled = [r["views"] for r in w30 if now - r["published_ts"] >= SETTLED_DAYS * 86400 and r["views"] is not None]
        best = max(w7, key=lambda r: r["views"] or 0) if w7 else None
        out.append({**ch, "tracked": len(rows), "n7": len(w7), "views7": sum(r["views"] or 0 for r in w7),
                    "n30": len(w30), "views30": sum(r["views"] or 0 for r in w30), "median30": _med(settled),
                    "best": {"id": best["id"], "title": best["title"], "views": best["views"]} if best else None})
    return out
