"""Does the Viral Score predict anything? Score the past, then look at what happened next.

For cutoffs T (every STEP hours per platform), the score is computed from the snapshots taken up to
T only (scoring.compute(T, as_of=True)). A video counts once, at the first T where:
  - it is at most 7 days old at T and its last snapshot is at most 12 h before T (a current score),
  - it has a later snapshot in the platform's outcome window after T.
Outcome = views gained in the OUT hours after T (linear between the two snapshots).
TikTok: every 12 h, outcome 48 h (window 36-72 h). YouTube is collected far more often and Shorts
move fast, so: every 6 h, outcome 24 h (window 18-36 h) -- which also gives a first answer sooner.
"Hit" = among the top 20 % of gains of its platform.

Caveat, shown in the UI: the app re-snapshots mostly high-score videos, so low-score videos are
under-represented. Spearman inside the sample still says whether a higher score means more growth.
"""
from __future__ import annotations

import json
import math
import time
from collections import defaultdict

from viral import db, scoring

H = 3600
FRESH_H = 12
# platform -> (warm-up before the first cutoff, step, outcome window min, max, outcome hours)
HORIZON = {"tiktok": (24, 12, 36, 72, 48), "youtube": (6, 6, 18, 36, 24)}
H_DEFAULT = HORIZON["tiktok"]
MAX_AGE_D = 7
HIT_TOP = 0.20
THRESHOLDS = (80, 85, 90, 93, 95, 96, 97, 98)
BUCKETS = ((95, 101, "≥ 95"), (85, 95, "85–95"), (70, 85, "70–85"), (0, 70, "< 70"))
FEATURES = (("score", "Viral Score"), ("velocity", "Tốc độ view/giờ"), ("outlier", "View / follower"),
            ("engagement", "Tương tác"), ("accel", "Gia tốc"), ("views", "Tổng view lúc đó"))


def spearman(xs: list, ys: list) -> float | None:
    pairs = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    if len(pairs) < 10:
        return None
    rx = scoring.pct_rank([p[0] for p in pairs])
    ry = scoring.pct_rank([p[1] for p in pairs])
    n = len(pairs)
    mx, my = sum(rx) / n, sum(ry) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    vy = math.sqrt(sum((b - my) ** 2 for b in ry))
    return round(cov / (vx * vy), 3) if vx and vy else None


def _median(v: list) -> float | None:
    v = sorted(v)
    if not v:
        return None
    m = len(v) // 2
    return v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2


def _snapshots(con) -> tuple[dict[str, list], dict[str, str]]:
    per: dict[str, list] = defaultdict(list)
    for vid, at, v in con.execute("SELECT video_id, captured_at, views FROM snapshots "
                                  "WHERE views IS NOT NULL ORDER BY video_id, captured_at"):
        per[vid].append((db.iso_ts(at), v))
    plat = {vid: p or "tiktok" for vid, p in con.execute("SELECT id, platform FROM videos")}
    return per, plat


def _cutoffs(per: dict, plat: dict) -> list[tuple[float, set]]:
    """Sorted (T, platforms scored at T): each platform on its own grid from its own first snapshot."""
    span: dict[str, list] = {}
    for vid, s in per.items():
        p = plat.get(vid, "tiktok")
        a = span.setdefault(p, [s[0][0], s[-1][0]])
        a[0], a[1] = min(a[0], s[0][0]), max(a[1], s[-1][0])
    grid: dict[float, set] = defaultdict(set)
    for p, (first, last) in span.items():
        warm, step, omin, _, _ = HORIZON.get(p, H_DEFAULT)
        t = first + warm * H
        while t <= last - omin * H:
            grid[round(t)].add(p)
            t += step * H
    return sorted(grid.items())


def samples(progress=None) -> list[dict]:
    con = db.connect()
    per, plat = _snapshots(con)
    if not per:
        return []
    cutoffs = _cutoffs(per, plat)
    done: set[str] = set()
    out = []
    for i, (T, plats) in enumerate(cutoffs):
        if progress:
            progress(i, len(cutoffs))
        for r in scoring.compute(T, as_of=True):
            vid = r["id"]
            if r["platform"] not in plats or vid in done or r.get("score") is None:
                continue
            if not r["created_ts"] or T - r["created_ts"] > MAX_AGE_D * 86400 or T - r["last_t"] > FRESH_H * H:
                continue
            _, _, omin, omax, oh = HORIZON.get(r["platform"], H_DEFAULT)
            later = [(t1, v1) for t1, v1 in per.get(vid, ()) if T + omin * H <= t1 <= T + omax * H]
            if not later:
                continue
            t1, v1 = min(later, key=lambda p: abs(p[0] - (T + oh * H)))
            gain = max(0.0, (v1 - (r["views"] or 0)) * oh * H / (t1 - r["last_t"]))
            done.add(vid)
            out.append({"id": vid, "platform": r["platform"], "T": T, "score": r["score"],
                        "velocity": r["velocity"], "outlier": r["outlier"], "engagement": r["engagement"],
                        "accel": r["accel"], "views": r["views"], "gain": gain})
    return out


def summarize(rows: list[dict]) -> dict:
    res = {"platforms": {}, "n": len(rows)}
    by: dict[str, list] = defaultdict(list)
    for r in rows:
        by[r["platform"]].append(r)
    for plat, g in by.items():
        gains = sorted(r["gain"] for r in g)
        hit_min = gains[int(len(gains) * (1 - HIT_TOP))] if gains else 0
        for r in g:
            r["hit"] = r["gain"] >= hit_min and r["gain"] > 0
        hits = sum(r["hit"] for r in g)
        _, step, _, _, oh = HORIZON.get(plat, H_DEFAULT)
        days = max(step / 24, (max(r["T"] for r in g) - min(r["T"] for r in g)) / 86400 + step / 24)
        base = hits / len(g) if g else 0
        rel = [r["gain"] / max(r["views"] or 0, 1000) for r in g]  # growth relative to size: "about to blow up"
        feats = [{"key": k, "label": lbl, "rho": spearman([r[k] for r in g], [r["gain"] for r in g]),
                  "rho_rel": spearman([r[k] for r in g], rel)} for k, lbl in FEATURES]
        buckets = []
        for lo, hi, lbl in BUCKETS:
            b = [r for r in g if lo <= r["score"] < hi]
            buckets.append({"label": lbl, "n": len(b), "median_gain": _median([r["gain"] for r in b]),
                            "hit_rate": round(sum(r["hit"] for r in b) / len(b), 3) if b else None})
        thr = []
        for t in THRESHOLDS:
            sel = [r for r in g if r["score"] >= t]
            got = sum(r["hit"] for r in sel)
            prec = got / len(sel) if sel else None
            thr.append({"t": t, "n": len(sel), "per_day": round(len(sel) / days, 1),
                        "precision": round(prec, 3) if prec is not None else None,
                        "recall": round(got / hits, 3) if hits else None,
                        "lift": round(prec / base, 2) if prec is not None and base else None})
        res["platforms"][plat] = {"n": len(g), "days": round(days, 1), "out_h": oh, "hit_min": hit_min, "base_rate": round(base, 3),
                                  "median_gain": _median(gains), "features": feats, "buckets": buckets,
                                  "thresholds": thr}
    return res


def run(progress=None) -> dict:
    t0 = time.time()
    res = summarize(samples(progress))
    res["at"] = db.now_iso()
    res["seconds"] = round(time.time() - t0, 1)
    db.set_meta("backtest", json.dumps(res, ensure_ascii=False))
    return res


def cached() -> dict | None:
    raw = db.get_meta("backtest")
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None
