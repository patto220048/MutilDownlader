"""🎯 Gợi ý cho kênh: videos from the hunt that suit one of the user's channels (tab 📈 Kênh tôi).

keywords(): topic keywords picked from the channel's own titles (two-syllable words and loanwords like
"rubik" that recur in its titles, videos that beat the channel's usual level count double), editable.
search(): each collection pass, at most every SEARCH_HOURS, a YouTube Shorts search per keyword
(100 quota units each) so the pool has fresh videos on the channel's topics.
suggestions(): videos of the last 7 days (TikTok + YouTube) that mention a keyword, ranked by
"Độ hợp kênh" = 50% topic match (more keywords = closer) + 40% Viral Score + 10% length close to the channel's usual one.
Free: no AI call.
"""
from __future__ import annotations

import math
import re
import time
import unicodedata
from collections import Counter

from viral import db

AUTO_N = 5
SEARCH_HOURS = 12
DAYS = 7
# Vietnamese syllables that say nothing about a topic (a keyword needs two syllables outside this list)
STOP = set("""khi khiến không một của và cả này đã bạn chỉ trong sau cũng phải hai được trên làm là bằng cách
thế biết với cho có những các người ra vào lên đến mà thì nhưng rồi lại đi vì như bị sẽ đang rất quá nhất ai
gì nào đây đó kia tôi em anh chị ông bà cô cậu chàng bé giây màn pha cực ngờ nhìn đứng hình mắt tay cái kết
khắc khoảnh thể ngay luôn mới cùng nhau từ về nói xem thấy muốn còn hết vẫn nữa nên ở tại theo qua lúc
shorts short video clip phần tập""".split())


def _words(t: str) -> list[str]:
    t = re.sub(r"#\S+", " ", t or "").lower()
    return re.findall(r"[0-9a-zà-ỹđ]+", t)


def _flat(t: str) -> str:
    """Lowercase, no accents, letters and digits only: 'Thần Đồng' and '#thandong' both -> 'thandong'."""
    t = unicodedata.normalize("NFD", (t or "").lower().replace("đ", "d"))
    return re.sub(r"[^0-9a-z]", "", "".join(c for c in t if unicodedata.category(c) != "Mn"))


def _terms(title: str) -> set[str]:
    """Two-syllable words with no filler syllable: "thần đồng", "tuyển thủ"."""
    w = _words(title)
    return {f"{a} {b}" for a, b in zip(w, w[1:]) if a not in STOP and b not in STOP and not a.isdigit() and not b.isdigit()}


def auto_keywords(channel_id: str, n: int = AUTO_N) -> list[tuple[str, float]]:
    """(keyword, weight 0.4-1) from the channel's titles."""
    from viral import mychannel
    vids = [v for v in mychannel.summary(channel_id)["videos"] if v.get("title")]
    if len(vids) < 5:
        return []
    cnt, good, uni = Counter(), Counter(), Counter()
    for v in vids:
        better = (v.get("vs") or 0) >= 1
        for t in _terms(v["title"]):
            cnt[t] += 1
            good[t] += better
        for w in set(_words(v["title"])):
            # a loanword / name (no Vietnamese accents) in many titles, e.g. "rubik"
            if w.isascii() and len(w) >= 4 and not w.isdigit() and w not in STOP:
                uni[w] += 1
    cands = [(good[t] + 0.5 * (c - good[t]), t) for t, c in cnt.items() if c >= 3]
    cands += [(c, w) for w, c in uni.items() if c >= max(5, 0.15 * len(vids))]
    cands.sort(reverse=True)
    picked: list[tuple[float, str]] = []
    for sc, t in cands:
        if any(p in t.split() or p == t for _, p in picked):  # "giải rubik" adds nothing once "rubik" is in
            continue
        picked.append((sc, t))
        if len(picked) >= n:
            break
    top = picked[0][0] if picked else 1
    return [(t, round(max(0.4, sc / top), 2)) for sc, t in picked]


def keywords(channel_id: str) -> list[dict]:
    """The channel's keywords; the auto ones are picked the first time. Removed ones stay removed."""
    con = db.connect()
    if not con.execute("SELECT 1 FROM my_kw WHERE channel_id=? LIMIT 1", (channel_id,)).fetchone():
        for kw, w in auto_keywords(channel_id):
            con.execute("INSERT OR IGNORE INTO my_kw VALUES (?,?,?,1,?)", (channel_id, kw, w, time.time()))
        con.commit()
    return [{"query": r["query"], "weight": r["weight"]} for r in con.execute(
        "SELECT query, weight FROM my_kw WHERE channel_id=? AND enabled=1 ORDER BY weight DESC, added_ts", (channel_id,))]


def add_keyword(channel_id: str, query: str) -> None:
    q = " ".join((query or "").lower().split())[:60]
    if len(_flat(q)) < 3:
        raise ValueError("Từ khoá quá ngắn")
    con = db.connect()
    keywords(channel_id)  # seed the auto ones first, so they are not added on top later
    con.execute("INSERT OR REPLACE INTO my_kw VALUES (?,?,1,1,?)", (channel_id, q, time.time()))
    con.commit()


def remove_keyword(channel_id: str, query: str) -> None:
    con = db.connect()
    con.execute("UPDATE my_kw SET enabled=0 WHERE channel_id=? AND query=?", (channel_id, query))
    con.commit()


def mark_used(channel_id: str, video_id: str, used: bool = True) -> None:
    con = db.connect()
    if used:
        con.execute("INSERT OR REPLACE INTO my_used VALUES (?,?,?)", (channel_id, video_id, time.time()))
    else:
        con.execute("DELETE FROM my_used WHERE channel_id=? AND video_id=?", (channel_id, video_id))
    con.commit()


def used_anywhere() -> list[tuple]:
    """(platform, video id, time) of every video marked for any channel."""
    return [tuple(r) for r in db.connect().execute(
        "SELECT v.platform, u.video_id, min(u.ts) FROM my_used u JOIN videos v ON v.id=u.video_id GROUP BY u.video_id")]


def unmark_everywhere(video_id: str) -> None:
    con = db.connect()
    con.execute("DELETE FROM my_used WHERE video_id=?", (video_id,))
    con.commit()


def search(s: dict, ch: dict, log=print, force: bool = False) -> int:
    """YouTube Shorts search for each keyword of the channel (100 units each), at most every SEARCH_HOURS."""
    from viral import youtube
    if not s.get("yt_key"):
        return 0
    key = f"sg_{ch['id']}"
    last = float(youtube._yt_state(key) or 0)
    if not force and time.time() - last < SEARCH_HOURS * 3600:
        return 0
    yt = youtube.YouTube(s["yt_key"])
    ts, found = db.now_iso(), 0
    niche = "Kênh: " + (ch.get("title") or ch["id"])
    for k in keywords(ch["id"]):
        if not yt.can_search():
            log("Gợi ý cho kênh: gần hết quota YouTube hôm nay, để mai")
            break
        try:
            found += len(youtube.search_keyword(yt, k["query"], niche, ts, s.get("viral_region") or "VN"))
        except youtube.YtError as e:
            log(f"Gợi ý cho kênh '{k['query']}' LỖI {e}")
            break
    youtube._yt_state(key, str(time.time()))
    if found:
        from viral import scoring
        scoring.refresh()  # new videos get a Viral Score now, not at the next 30-min refresh
    log(f"Gợi ý cho kênh {ch.get('title') or ''}: tìm được {found} Shorts")
    return found


def suggestions(channel_id: str, downloaded: set[str], limit: int = 40, show_used: bool = False,
                only: str | None = None, used_files: set[str] = frozenset()) -> dict:
    """used_files: downloaded videos marked as used; those are used for every channel."""
    from viral.service import ensure_scores
    ensure_scores()
    con = db.connect()
    kws = keywords(channel_id)
    flat = [(k["query"], _flat(k["query"]), k["weight"]) for k in kws]
    flat = [x for x in flat if len(x[1]) >= 3]
    need = _flat(only) if only else ""
    mine = {r["id"] for r in con.execute("SELECT id FROM my_channels")}
    own = {r["id"] for r in con.execute("SELECT id FROM my_videos")}
    used = {r["video_id"] for r in con.execute("SELECT video_id FROM my_used WHERE channel_id=?", (channel_id,))} | used_files
    durs = sorted(r["duration"] for r in con.execute(
        "SELECT duration FROM my_videos WHERE channel_id=? AND duration>0", (channel_id,)))
    d0 = durs[len(durs) // 2] if durs else None
    out = []
    if flat:
        since = time.time() - DAYS * 86400
        rows = con.execute(
            """SELECT s.id, s.platform, s.score, s.velocity, s.views, s.likes, s.created_ts, s.trend,
                      v.url, v.description, v.cover_url, v.duration_ms, v.author_id, a.handle, a.followers
               FROM scores s JOIN videos v ON v.id=s.id LEFT JOIN authors a ON a.id=v.author_id
               WHERE s.created_ts >= ?""", (since,)).fetchall()
        now = time.time()
        for r in rows:
            if r["author_id"] in mine or r["id"] in own or (r["id"] in used and not show_used):
                continue
            text = _flat(r["description"])
            hit = sorted(((q, w) for q, f, w in flat if f in text), key=lambda h: -h[1])
            if not hit or (need and need not in text):
                continue
            topic = 1 - math.prod(1 - 0.8 * w for _, w in hit)  # each extra keyword adds, never past 1
            dur = (r["duration_ms"] or 0) / 1000
            dfit = max(0.0, 1 - abs(math.log(dur / d0)) / math.log(4)) if dur and d0 else 0.5
            fit = round(100 * (0.5 * topic + 0.4 * (r["score"] or 0) / 100 + 0.1 * dfit))
            d = dict(r)
            d.update(fit=fit, matched=[q for q, _ in hit], used=r["id"] in used, downloaded=r["id"] in downloaded,
                     age_h=round((now - r["created_ts"]) / 3600, 1) if r["created_ts"] else None,
                     velocity=round(r["velocity"] or 0))
            out.append(d)
    out.sort(key=lambda x: (-x["fit"], -(x["score"] or 0)))
    if not only:  # one strong keyword ("rubik") fills at most half the list, so the other topics show too
        cap, per, top, rest = max(1, limit // 2), Counter(), [], []
        for x in out:
            k = x["matched"][0]
            (top if per[k] < cap else rest).append(x)
            per[k] += 1
        out = sorted(top[:limit], key=lambda x: (-x["fit"], -(x["score"] or 0))) + top[limit:] + rest
    last = con.execute("SELECT value FROM yt_state WHERE key=?", (f"sg_{channel_id}",)).fetchone()
    return {"keywords": kws, "total": len(out), "only": only or "", "rows": out[:limit], "usual_seconds": d0,
            "searched": float(last["value"]) if last else 0, "search_hours": SEARCH_HOURS}
