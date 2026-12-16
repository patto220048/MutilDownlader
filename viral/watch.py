"""The "Theo dõi tự động" page: niches (a label + a country) made of followed TikTok hashtags.

A niche only exists through its hashtags in the `watch` table; an empty new niche lives in the UI until
its first hashtag is added. Suggestions come for free from the hashtags that ride along on the niche's
own videos (video_tags), or -- on request, 2 TikTok calls -- from one page of a hashtag's feed.
"""
from __future__ import annotations

import re
import statistics
import time
from collections import Counter, defaultdict

from core.errors import NotFound
from engines import tiktok_search as tts
from viral import db
from viral.collect import GENERIC, check_add, follow, resolve_hashtag, to_tag

SPLIT = re.compile(r"[,;\n]+")


def split_tags(text: str) -> list[str]:
    """'skincare, #Dưỡng Da' -> ['skincare', 'Dưỡng Da'] (words of one tag join up: duongda);
    '#a #b #c' -> three tags."""
    out = []
    for part in SPLIT.split(text or ""):
        part = part.strip()
        out += part.split() if part.count("#") > 1 else [part]
    return [x for x in out if x.strip("# ")]


def overview() -> list[dict]:
    con = db.connect()
    week = time.time() - 7 * 86400
    per_tag = {r[0]: (r[1], r[2] or 0) for r in con.execute(
        """SELECT vs.hashtag, count(*), sum(CASE WHEN s.created_ts >= ? THEN 1 ELSE 0 END)
           FROM video_sources vs LEFT JOIN scores s ON s.id=vs.video_id GROUP BY vs.hashtag""", (week,))}
    sizes = {r[0]: (r[1], r[2]) for r in con.execute("SELECT name, view_count, content_count FROM hashtags")}
    per_niche = {r[0]: (r[1], r[2] or 0) for r in con.execute(
        """SELECT vs.niche, count(DISTINCT vs.video_id),
                  count(DISTINCT CASE WHEN s.created_ts >= ? THEN vs.video_id END)
           FROM video_sources vs LEFT JOIN scores s ON s.id=vs.video_id GROUP BY vs.niche""", (week,))}
    niches: dict[str, dict] = {}
    for w in con.execute("SELECT tag, niche, source, enabled, added_at, COALESCE(region, '') AS region "
                         "FROM watch ORDER BY added_at, tag"):
        n = w["niche"] or "(không nhãn)"
        d = niches.setdefault(n, {"niche": n, "regions": Counter(), "tags": []})
        d["regions"][w["region"]] += 1
        vids, recent = per_tag.get(w["tag"], (0, 0))
        tv, tc = sizes.get(w["tag"], (None, None))
        d["tags"].append({"tag": w["tag"], "enabled": bool(w["enabled"]), "source": w["source"] or "",
                          "region": w["region"], "videos": vids, "recent": recent, "tt_views": tv, "tt_videos": tc})
    out = []
    for n, d in niches.items():
        vids, recent = per_niche.get(n, (0, 0))
        out.append({"niche": n, "region": d["regions"].most_common(1)[0][0], "mixed": len(d["regions"]) > 1,
                    "enabled": sum(t["enabled"] for t in d["tags"]), "tags": d["tags"],
                    "videos": vids, "recent": recent})
    return sorted(out, key=lambda x: (x["region"] != "", -x["videos"]))


def niche_region(niche: str) -> str | None:
    r = db.connect().execute("SELECT COALESCE(region, '') FROM watch WHERE niche=? LIMIT 1", (niche,)).fetchone()
    return r[0] if r else None


def add_tags(niche: str, text: str, region: str = "") -> dict:
    """'skincare, #lamdep  duongda' -> follows each; a known niche keeps its own country."""
    niche = (niche or "").strip()
    if not niche:
        return {"ok": False, "error": "Chưa có tên ngách."}
    known = niche_region(niche)
    region = known if known is not None else (region or "").upper()
    added, errors = [], []
    for raw in split_tags(text):
        err = check_add(niche, raw, region)
        if err:
            errors.append(err)
        elif follow(niche, [raw], region):
            added.append(to_tag(raw))
    return {"ok": bool(added) or not errors, "added": added, "errors": errors}


def rename(old: str, new: str) -> dict:
    new = (new or "").strip()
    if not new or new == old:
        return {"ok": True}
    con = db.connect()
    target = niche_region(new)
    if target is not None and target != niche_region(old):
        return {"ok": False, "error": f"Đã có ngách “{new}” cho nước khác."}
    con.execute("UPDATE watch SET niche=? WHERE niche=?", (new, old))
    con.execute("UPDATE video_sources SET niche=? WHERE niche=?", (new, old))
    con.commit()
    return {"ok": True, "merged": target is not None}


def set_enabled(niche: str, enabled: bool) -> None:
    con = db.connect()
    con.execute("UPDATE watch SET enabled=? WHERE niche=?", (int(bool(enabled)), niche))
    con.commit()


def move_tag(tag: str, niche: str) -> dict:
    """Move a hashtag (and the videos it brought) to another niche; it takes that niche's country."""
    niche = (niche or "").strip()
    if not niche:
        return {"ok": False, "error": "Chưa có tên ngách."}
    con = db.connect()
    region = niche_region(niche)
    if region is None:
        old = con.execute("SELECT COALESCE(region, '') FROM watch WHERE tag=?", (tag,)).fetchone()
        region = old[0] if old else ""
    con.execute("UPDATE watch SET niche=?, region=? WHERE tag=?", (niche, region, tag))
    con.execute("UPDATE video_sources SET niche=? WHERE hashtag=?", (niche, tag))
    con.commit()
    return {"ok": True}


NOISE = ("fyp", "foryou", "xuhuong", "trend", "viral", "tiktok", "shorts", "reels", "capcut", "douyin", "trending")


def _rank(cnt: Counter, views: dict, exclude: set, top: int) -> list[dict]:
    """Most frequent first; tags that ride on everything (fyp, xuhuong1212, hottrend, #shorts) are left out."""
    out = []
    for t, n in cnt.most_common():
        if (t in exclude or t in GENERIC or n < 2 or not to_tag(t) or to_tag(t) != t or t.isdigit()
                or any(w in t for w in NOISE)):
            continue
        v = views.get(t) or []
        out.append({"tag": t, "n": n, "median_views": int(statistics.median(v)) if v else None})
        if len(out) >= top:
            break
    return out


def suggest(niche: str, top: int = 24) -> dict:
    """Hashtags that keep showing up on this niche's videos but are not followed yet (no network)."""
    con = db.connect()
    followed = {r[0] for r in con.execute("SELECT tag FROM watch")}
    rows = con.execute(
        """SELECT t.tag, s.views FROM video_sources vs JOIN video_tags t ON t.video_id=vs.video_id
           LEFT JOIN scores s ON s.id=vs.video_id WHERE vs.niche=?""", (niche,)).fetchall()
    cnt: Counter = Counter()
    views: dict[str, list] = defaultdict(list)
    for t, v in rows:
        cnt[t] += 1
        if v is not None:
            views[t].append(v)
    items = _rank(cnt, views, followed, top)
    if not items:  # a brand-new niche: hashtags spelled from its name (not checked yet)
        items = [{"tag": c, "n": 0, "median_views": None, "guess": True}
                 for c in dict.fromkeys([to_tag(niche)] + tts.hashtag_candidates(niche))
                 if c and to_tag(c) == c and c not in followed]
    return {"ok": True, "items": items, "from": "data" if rows else "name"}


def suggest_online(seed: str, region: str = "VN", exclude_niche: str = "") -> dict:
    """One page (30 videos) of #seed on TikTok -> the hashtags on those videos (2 TikTok calls)."""
    con = db.connect()
    tag = to_tag(seed)
    if not tag:
        return {"ok": False, "error": "Hashtag không hợp lệ."}
    try:
        hid = resolve_hashtag(con, tag, region or "VN")
    except NotFound:
        return {"ok": False, "error": f"TikTok không có hashtag #{tag}."}
    d = tts._call("challenge/item_list", {**tts._base_params(region or "VN"), "challengeID": hid,
                                          "cursor": "0", "count": "30", "coverFormat": "2"})
    cnt: Counter = Counter()
    views: dict[str, list] = defaultdict(list)
    for it in d.get("itemList") or []:
        tags = {(x.get("hashtagName") or "").lower() for x in it.get("textExtra") or []} - {""}
        for t in tags:
            cnt[t] += 1
            views[t].append(int((it.get("stats") or {}).get("playCount") or 0))
    followed = {r[0] for r in con.execute("SELECT tag FROM watch")}
    return {"ok": True, "seed": tag, "items": _rank(cnt, views, followed | {tag}, 24)}


def sizes(tags: list[str], region: str = "VN") -> dict:
    """TikTok-wide video / view counts of up to 10 hashtags (1 call each, cached in `hashtags`)."""
    con = db.connect()
    out = {}
    for t in [to_tag(x) for x in tags][:10]:
        if not t:
            continue
        try:
            con.execute("DELETE FROM hashtags WHERE name=?", (t,))  # fetch fresh numbers
            resolve_hashtag(con, t, region or "VN")
            r = con.execute("SELECT view_count, content_count FROM hashtags WHERE name=?", (t,)).fetchone()
            out[t] = {"views": r[0], "videos": r[1]}
        except NotFound:
            out[t] = {"missing": True}
    return {"ok": True, "sizes": out}
