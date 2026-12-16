"""Read side for the "Săn viral" tab: listing, overview, detail, CSV, Windows task."""
from __future__ import annotations

import csv
import os
import subprocess
import sys
import time
from pathlib import Path

from viral import db, scoring

SORTS = {
    "score": "s.score DESC",
    "momentum": "s.momentum DESC, s.score DESC",
    "velocity": "s.velocity DESC",
    "er": "s.engagement DESC",
    "views": "s.views DESC",
    "new": "s.created_ts DESC",
}
TASK_NAME = "MutilDownlader Viral"


def ensure_scores(max_age_s: float = 1800) -> None:
    """Scores age with the clock (freshness); recompute when the cache is old or empty."""
    con = db.connect()
    at = float(db.get_meta("scored_at", "0") or 0)
    have = con.execute("SELECT count(*) FROM scores").fetchone()[0]
    vids = con.execute("SELECT count(*) FROM videos").fetchone()[0]
    if (vids and not have) or (vids and time.time() - at > max_age_s):
        scoring.refresh()


def _where(f: dict, downloaded: set[str]) -> tuple[str, list]:
    w, a = ["1=1"], []
    plat = f.get("platform") or "tiktok"
    if plat != "all":
        w.append("s.platform=?")
        a.append(plat)
    region = f.get("region", "")
    if region != "all" and not f.get("niche"):  # '' = home country (default); a chosen niche wins
        w.append("COALESCE(s.region, '')=?")
        a.append(region or "")
    if f.get("niche"):
        w.append("EXISTS (SELECT 1 FROM video_sources vs WHERE vs.video_id=s.id AND vs.niche=?)")
        a.append(f["niche"])
    if f.get("days"):
        w.append("s.created_ts >= ?")
        a.append(time.time() - float(f["days"]) * 86400)
    if f.get("trend") in ("up", "down"):
        w.append("s.trend=?")
        a.append(f["trend"])
    score_col = "s.niche_score" if f.get("by_niche") else "s.score"
    if f.get("min_score"):
        w.append(f"{score_col} >= ?")
        a.append(float(f["min_score"]))
    if f.get("min_views"):
        w.append("s.views >= ?")
        a.append(int(f["min_views"]))
    if f.get("q"):
        w.append("(v.description LIKE ? OR au.handle LIKE ?)")
        a += [f"%{f['q']}%"] * 2
    if f.get("not_downloaded") and downloaded:
        w.append(f"s.id NOT IN ({','.join('?' * len(downloaded))})")
        a += list(downloaded)
    return " AND ".join(w), a


def list_videos(f: dict, downloaded: set[str]) -> dict:
    ensure_scores()
    con = db.connect()
    where, args = _where(f, downloaded)
    sort = f.get("sort") or "score"
    order = SORTS.get(sort, SORTS["score"])
    if f.get("by_niche") and sort == "score":
        order = "s.niche_score DESC"
    base = f"""FROM scores s JOIN videos v ON v.id=s.id LEFT JOIN authors au ON au.id=v.author_id
               WHERE {where}"""
    total = con.execute(f"SELECT count(*) {base}", args).fetchone()[0]
    limit, offset = min(int(f.get("limit") or 60), 500), int(f.get("offset") or 0)
    rows = con.execute(
        f"""SELECT s.*, v.url, v.description, v.cover_url, v.duration_ms, v.music_title,
                   au.handle, au.nickname, au.followers
            {base} ORDER BY {order} LIMIT ? OFFSET ?""", args + [limit, offset]).fetchall()
    now = time.time()
    from viral.ideas import saved_video_ids
    saved = saved_video_ids()
    out = []
    for r in rows:
        d = dict(r)
        d["age_h"] = round((now - d["created_ts"]) / 3600, 1) if d["created_ts"] else None
        d["downloaded"] = d["id"] in downloaded
        d["saved"] = d["id"] in saved
        d["engagement"] = round(100 * (d["engagement"] or 0), 2)
        d["velocity"] = round(d["velocity"] or 0)
        d["accel"] = round(d["accel"], 2) if d["accel"] is not None else None
        out.append(d)
    return {"total": total, "rows": out}


def videos_by_ids(ids: list[str], downloaded: set[str]) -> list[dict]:
    if not ids:
        return []
    con = db.connect()
    rows = {r["id"]: dict(r) for r in con.execute(
        f"""SELECT s.*, v.url, v.description, v.cover_url, a.handle FROM scores s JOIN videos v ON v.id=s.id
            LEFT JOIN authors a ON a.id=v.author_id WHERE s.id IN ({','.join('?' * len(ids))})""", ids)}
    out = []
    for i in ids:
        if i in rows:
            rows[i]["downloaded"] = i in downloaded
            out.append(rows[i])
    return out


def overview() -> dict:
    ensure_scores()
    con = db.connect()
    niches = [dict(r) for r in con.execute(
        """SELECT vs.niche AS niche, count(DISTINCT vs.video_id) AS videos,
                  (SELECT count(*) FROM watch w WHERE w.niche=vs.niche AND w.enabled=1) AS watched
           FROM video_sources vs WHERE vs.niche IS NOT NULL AND vs.niche != ''
           GROUP BY vs.niche ORDER BY videos DESC""")]
    watch = [dict(r) for r in con.execute("SELECT * FROM watch ORDER BY niche, tag")]
    last = con.execute("SELECT * FROM runs WHERE finished_at IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    counts = {r[0]: r[1] for r in con.execute("SELECT platform, count(*) FROM scores GROUP BY 1")}
    regions = [r[0] for r in con.execute(
        "SELECT region FROM scores WHERE COALESCE(region, '') != '' GROUP BY 1 ORDER BY count(*) DESC")]
    return {
        "niches": niches, "watch": watch, "last_run": dict(last) if last else None, "counts": counts,
        "regions": regions,
        "videos": con.execute("SELECT count(*) FROM videos").fetchone()[0],
        "snapshots": con.execute("SELECT count(*) FROM snapshots").fetchone()[0],
    }


def leaders(top: int = 5, min_size: int = 10, platform: str = "tiktok") -> list[dict]:
    """🏆 Top videos of every niche by niche score, biggest niches first."""
    ensure_scores()
    con = db.connect()
    out = []
    for n in con.execute(
            """SELECT vs.niche, count(DISTINCT vs.video_id) AS size FROM video_sources vs JOIN scores s ON s.id=vs.video_id
               WHERE s.platform=? AND vs.niche IS NOT NULL AND vs.niche != '' GROUP BY vs.niche
               HAVING size >= ? ORDER BY size DESC""", (platform, min_size)).fetchall():
        rows = [dict(r) for r in con.execute(
            """SELECT s.id, s.score, s.niche_score, s.views, s.velocity, s.trend, s.created_ts, v.url,
                      v.description, v.cover_url, a.handle
               FROM scores s JOIN videos v ON v.id=s.id LEFT JOIN authors a ON a.id=v.author_id
               WHERE s.id IN (SELECT video_id FROM video_sources WHERE niche=?) AND s.platform=?
               ORDER BY s.niche_score DESC LIMIT ?""", (n["niche"], platform, top))]
        out.append({"niche": n["niche"], "size": n["size"], "rows": rows})
    return out


def detail(vid: str) -> dict:
    con = db.connect()
    s = con.execute("SELECT * FROM scores WHERE id=?", (vid,)).fetchone()
    v = con.execute("""SELECT v.*, au.handle, au.nickname, au.followers, au.video_count FROM videos v
                       LEFT JOIN authors au ON au.id=v.author_id WHERE v.id=?""", (vid,)).fetchone()
    if not v:
        return {}
    snaps = [dict(r) for r in con.execute(
        "SELECT captured_at, views, likes, comments, shares, saves FROM snapshots WHERE video_id=? ORDER BY captured_at",
        (vid,))]
    for x in snaps:
        x["t"] = db.iso_ts(x["captured_at"])
    tags = [r[0] for r in con.execute("SELECT tag FROM video_tags WHERE video_id=? ORDER BY tag", (vid,))]
    sources = [dict(r) for r in con.execute("SELECT hashtag, niche FROM video_sources WHERE video_id=?", (vid,))]
    from viral.ideas import for_video
    return {"video": dict(v), "score": dict(s) if s else None, "snaps": snaps, "tags": tags, "sources": sources,
            "ideas": for_video(vid)}


def export_csv(f: dict, downloaded: set[str], out_dir: Path) -> str:
    rows = list_videos({**f, "limit": 500, "offset": 0}, downloaded)["rows"]
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"san_viral_{time.strftime('%Y%m%d_%H%M%S')}.csv"
    cols = ["url", "handle", "description", "score", "niche_score", "best_niche", "trend", "velocity",
            "views", "likes", "comments", "shares", "saves", "engagement", "followers", "age_h"]
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for r in rows:
            w.writerow([r.get(c) for c in cols])
    return str(path)


# ------------------------------------------------------------------ Windows scheduled task
def _exe() -> str | None:
    return sys.executable if getattr(sys, "frozen", False) else None


def _schtasks(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["schtasks", *args], capture_output=True, text=True,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def task_status() -> dict:
    out = {"supported": os.name == "nt" and bool(_exe()), "enabled": False, "old_tvv": False}
    if os.name != "nt":
        return out
    r = _schtasks("/Query", "/TN", TASK_NAME, "/FO", "CSV", "/NH")
    out["enabled"] = r.returncode == 0 and "Disabled" not in r.stdout
    o = _schtasks("/Query", "/TN", "TikTokViralCollector", "/FO", "CSV", "/NH")
    out["old_tvv"] = o.returncode == 0 and "Disabled" not in o.stdout
    return out


def task_set(enable: bool, interval_min: int = 120) -> dict:
    exe = _exe()
    if not exe:
        return {"ok": False, "error": "Chỉ bản exe mới tạo được task Windows."}
    if enable:
        r = _schtasks("/Create", "/F", "/TN", TASK_NAME, "/SC", "MINUTE", "/MO", str(int(interval_min)),
                      "/TR", f'"{exe}" --collect')
    else:
        r = _schtasks("/Delete", "/F", "/TN", TASK_NAME)
    return {"ok": r.returncode == 0, "error": (r.stderr or r.stdout).strip()}
