"""Viral Score without pandas.

score = 100 * (0.80·rank(velocity) + 0.10·rank(outlier) + 0.10·freshness) / Σw

Weights from the backtest (viral/backtest.py, 2026-12-12, 790 TikTok videos over 13.5 days): view/h
alone predicted the next 48 h of views better (Spearman 0.82) than the formula inherited from
tiktok-video-virals (0.35 velocity, 0.25 outlier, 0.15 engagement, 0.10 freshness, 0.15 accel: 0.65);
acceleration predicted nothing (0.00). Chosen on the first half of the cutoffs, it held on the second
(0.63 -> 0.77). The score now spreads higher: the Telegram threshold moved from 85 to 96.
Engagement and acceleration are still computed and shown, just not weighted.
rank() = percentile rank (ties averaged, like pandas rank(pct=True)) within the platform;
niche_score = the same, ranked within (platform, niche), keeping the video's best niche.
"""
from __future__ import annotations

import math
import time
from collections import defaultdict

from viral import db

MIN_GAP_HOURS = 0.5      # snapshots closer than this are too noisy for a velocity
ACCEL_SMOOTH = 50        # view/h added to both speeds before comparing them
ACCEL_UP, ACCEL_DOWN = 1.3, 0.75
MIN_TREND_VPH = 200
WEIGHTS = {"velocity": 0.80, "outlier": 0.10, "engagement": 0.0, "freshness": 0.10, "acceleration": 0.0}
FORMULA = 2  # 1 = the tiktok-video-virals weights
HALF_LIFE_H = 72.0
MIN_FOLLOWERS = 100.0


def pct_rank(values: list) -> list:
    """Percentile rank of each value (None stays None), average rank for ties, divided by count."""
    idx = [i for i, v in enumerate(values) if v is not None]
    idx.sort(key=lambda i: values[i])
    n = len(idx)
    out = [None] * len(values)
    i = 0
    while i < n:
        j = i
        while j + 1 < n and values[idx[j + 1]] == values[idx[i]]:
            j += 1
        r = (i + j + 2) / 2 / n  # 1-based average rank
        for k in range(i, j + 1):
            out[idx[k]] = r
        i = j + 1
    return out


FOREIGN = "yt:trending:"


def region_of(srcs: str | None, tag_region: dict | None = None) -> str:
    """'' = the home country. A video only ever found abroad -- another country's YouTube chart
    (source 'yt:trending:US') or a hashtag followed for another country (watch.region) -- belongs to
    that country; seen at home too, it counts as home."""
    regs = []
    for p in (srcs or "").split(","):
        if not p:
            continue
        if p.startswith(FOREIGN):
            regs.append(p[len(FOREIGN):])
        elif tag_region and tag_region.get(p):
            regs.append(tag_region[p])
        else:
            return ""
    return sorted(regs)[0] if regs else ""


def _load(con, now: float, as_of: bool = False):
    """Per video: last snapshot, prev (>= MIN_GAP before last), prev2 (>= MIN_GAP before prev).
    as_of=True uses only snapshots taken up to `now` (scoring the past, for the backtest)."""
    gap = MIN_GAP_HOURS * 3600
    per: dict[str, list] = defaultdict(list)
    cut = db.ts_iso(now) if as_of else "9999"
    for vid, at, v, l, c, s, sv in con.execute(
            "SELECT video_id, captured_at, views, likes, comments, shares, saves FROM snapshots "
            "WHERE captured_at <= ? ORDER BY video_id, captured_at", (cut,)):
        if v is not None:  # a snapshot without a view count (API returned empty stats) carries no signal
            per[vid].append((at, v, l, c, s, sv))
    rows = []
    q = """SELECT v.id, v.platform, v.created_at, a.followers,
                  (SELECT group_concat(DISTINCT s.niche) FROM video_sources s WHERE s.video_id=v.id) AS niches,
                  (SELECT group_concat(DISTINCT s.hashtag) FROM video_sources s WHERE s.video_id=v.id) AS srcs
           FROM videos v LEFT JOIN authors a ON a.id=v.author_id"""
    tcache: dict[str, float] = {}
    tag_region = {t: r for t, r in con.execute("SELECT tag, region FROM watch WHERE COALESCE(region, '') != ''")}

    def ts(s):
        t = tcache.get(s)
        if t is None:
            t = tcache[s] = db.iso_ts(s)
        return t

    for vid, platform, created, followers, niches, srcs in con.execute(q):
        snaps = per.get(vid)
        if not snaps:
            continue
        last = snaps[-1]
        last_t = ts(last[0])

        def before(ref_t, upto):
            for k in range(upto, -1, -1):
                t = ts(snaps[k][0])
                if ref_t - t >= gap:
                    return k, t
            return None, None

        pk, pt = before(last_t, len(snaps) - 2)
        p2k, p2t = before(pt, pk - 1) if pk is not None else (None, None)
        rows.append({
            "id": vid, "platform": platform or "tiktok", "region": region_of(srcs, tag_region), "created_ts": db.iso_ts(created),
            "followers": followers, "niches": [n.strip() for n in (niches or "").split(",") if n.strip()],
            "last_t": last_t, "views": last[1], "likes": last[2], "comments": last[3], "shares": last[4],
            "saves": last[5], "snaps": len(snaps),
            "prev_t": pt, "prev_views": snaps[pk][1] if pk is not None else None,
            "prev2_t": p2t, "prev2_views": snaps[p2k][1] if p2k is not None else None,
        })
    return rows


def _features(r: dict, now: float) -> None:
    views = float(r["views"] or 0) if r["views"] is not None else None
    age_h = max(1.0, (now - r["created_ts"]) / 3600) if r["created_ts"] else None
    measured = r["prev_views"] is not None and r["prev_t"] is not None and r["last_t"] - r["prev_t"] > 0
    if views is None:
        vel = None
    elif measured:
        vel = (views - (r["prev_views"] or 0)) / ((r["last_t"] - r["prev_t"]) / 3600)
    elif age_h:
        vel = views / age_h
    else:
        vel = None
    r["velocity"] = max(0.0, vel) if vel is not None else None
    r["measured"] = measured
    eng = (r["likes"] or 0) + 2 * (r["comments"] or 0) + 3 * (r["shares"] or 0) + 2 * (r["saves"] or 0)
    r["engagement"] = eng / views if views else 0.0
    r["outlier"] = views / max(float(r["followers"] or 0), MIN_FOLLOWERS) if views is not None else None
    r["freshness"] = math.exp(-math.log(2) * age_h / HALF_LIFE_H) if age_h else None
    r["age_h"] = age_h
    has_accel = (measured and r["velocity"] is not None and r["prev2_views"] is not None and r["prev2_t"] is not None
                 and r["prev_t"] - r["prev2_t"] > 0)
    if has_accel:
        v_before = max(0.0, (r["prev_views"] - r["prev2_views"]) / ((r["prev_t"] - r["prev2_t"]) / 3600))
        r["accel"] = (r["velocity"] + ACCEL_SMOOTH) / (v_before + ACCEL_SMOOTH)
        if r["accel"] >= ACCEL_UP and r["velocity"] >= MIN_TREND_VPH:
            r["trend"] = "up"
        elif r["accel"] <= ACCEL_DOWN:
            r["trend"] = "down"
        else:
            r["trend"] = "flat"
    else:
        r["accel"], r["trend"] = None, ""


def _combine(group: list[dict], fresh_key="freshness") -> list:
    w = WEIGHTS
    tw = sum(w.values())
    rv = pct_rank([r["velocity"] for r in group])
    ro = pct_rank([r["outlier"] for r in group])
    re_ = pct_rank([r["engagement"] for r in group])
    ra = pct_rank([r["accel"] for r in group])
    out = []
    for i, r in enumerate(group):
        if rv[i] is None or ro[i] is None or r[fresh_key] is None:
            out.append(None)
            continue
        s = (w["velocity"] * rv[i] + w["outlier"] * ro[i] + w["engagement"] * re_[i]
             + w["freshness"] * r[fresh_key] + w["acceleration"] * (ra[i] if ra[i] is not None else 0.5))
        out.append(round(100 * s / tw, 1))
    return out


def compute(now: float | None = None, as_of: bool = False) -> list[dict]:
    now = now or time.time()
    con = db.connect()
    rows = _load(con, now, as_of)
    for r in rows:
        _features(r, now)
    by_platform: dict[tuple, list] = defaultdict(list)  # ranked per platform AND country: a US hit
    for r in rows:                                       # must not push Vietnamese videos down
        by_platform[(r["platform"], r["region"])].append(r)
    for group in by_platform.values():
        for r, s in zip(group, _combine(group)):
            r["score"] = s
    # niche scores: rank inside (platform, niche); a video keeps its best niche
    groups: dict[tuple, list] = defaultdict(list)
    for r in rows:
        for n in r["niches"]:
            groups[(r["platform"], n)].append(r)
    niche_size: dict[str, int] = defaultdict(int)
    for (_p, n), g in groups.items():
        niche_size[n] += len(g)
    entries: dict[str, list] = defaultdict(list)  # niche -> [(score, order, row)]
    for (_p, n), g in groups.items():
        for r, s in zip(g, _combine(g)):
            if s is not None:
                entries[n].append((s, r))
    best: dict[str, tuple] = {}
    for n, lst in entries.items():
        for rank, (s, r) in enumerate(sorted(lst, key=lambda x: -x[0]), 1):
            if r["id"] not in best or s > best[r["id"]][0]:
                best[r["id"]] = (s, n, rank, niche_size[n])
    for r in rows:
        b = best.get(r["id"])
        r["niche_score"], r["best_niche"], r["niche_rank"], r["niche_size"] = \
            b if b else (r["score"], None, None, None)
        r["momentum"] = (r["score"] or 0) + (100 if r["trend"] == "up" else 0)
    return rows


def refresh(now: float | None = None) -> int:
    """Recompute and cache into `scores`. Returns the number of scored videos."""
    rows = [r for r in compute(now) if r.get("score") is not None]
    con = db.connect()
    with con:
        con.execute("DELETE FROM scores")
        con.executemany(
            "INSERT INTO scores VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [(r["id"], r["platform"], r["score"], r["niche_score"], r["best_niche"], r["niche_rank"],
              r["niche_size"], r["velocity"], int(r["measured"]), r["engagement"], r["outlier"], r["accel"],
              r["trend"], r["momentum"], r["views"], r["likes"], r["comments"], r["shares"], r["saves"],
              r["created_ts"], r["snaps"], r["region"]) for r in rows])
    db.set_meta("scored_at", time.time())
    return len(rows)
