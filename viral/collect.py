"""One collection pass, hunting a niche, and the background schedule.

Every TikTok call goes through engines.tiktok_search._call (native X-Bogus/X-Gnarly signing,
shared throttle), so the search box and the collector never stack up on the same guest.
"""
from __future__ import annotations

import json
import re
import threading
import time
import unicodedata
from collections import Counter

from core.errors import Blocked, DownloadError, NetworkError, NotFound
from engines import tiktok_search as tts
from viral import db, scoring

# Tags that ride on everything and say nothing about the niche (from TVV hunt.py).
GENERIC = {
    "fyp", "fy", "fypシ", "foryou", "foryoupage", "fypage", "xuhuong", "xuhuongtiktok", "xh", "viral",
    "trending", "trend", "tiktok", "tiktokviral", "viralvideo", "fpy", "capcut", "learnontiktok",
    "vairal", "foryourpage", "explore", "tiktokvietnam", "vietnam", "funny", "tiktoker", "duet",
}
DEFAULTS = {"pages": 3, "page_size": 20, "refresh_days": 7, "refresh_limit": 60, "region": "VN", "trends": True}


class RunAborted(Exception):
    pass


class Breaker:
    """Stop the pass after N blocked/network failures in a row instead of hammering TikTok."""

    def __init__(self, limit: int = 3):
        self.limit, self.streak = limit, 0

    def ok(self):
        self.streak = 0

    def fail(self, e: Exception):
        self.streak = self.streak + 1 if isinstance(e, (Blocked, NetworkError)) else 0
        if self.streak >= self.limit:
            raise RunAborted(f"{self.streak} lần liên tiếp bị chặn / mất mạng: {e}")


def to_tag(text: str) -> str:
    """'#Ẩm Thực' -> 'amthuc' (Vietnamese hashtags are written without accents); other scripts are kept
    as they are ('#料理' -> '料理', '#อาหาร' -> 'อาหาร')."""
    out = []
    for c in text.strip().lstrip("#").lower().replace("đ", "d"):
        o = ord(c)
        if o < 0x250 or 0x1E00 <= o <= 0x1EFF:  # Latin (incl. Vietnamese): strip accents, keep a-z 0-9 _
            out += [x for x in unicodedata.normalize("NFKD", c) if x.isascii() and (x.isalnum() or x == "_")]
        elif c.isalnum() or unicodedata.category(c) in ("Mn", "Mc"):  # CJK, Thai, Hangul... with their marks
            out.append(c)
    return "".join(out)


# ------------------------------------------------------------------ state shown in the UI
def _state(**kw) -> None:
    cur = state()
    cur.update(kw, updated=time.time())
    db.set_meta("collect_state", json.dumps(cur, ensure_ascii=False))


def state() -> dict:
    try:
        return json.loads(db.get_meta("collect_state", "{}") or "{}")
    except ValueError:
        return {}


# ------------------------------------------------------------------ TikTok calls
def resolve_hashtag(con, name: str, region: str) -> str:
    r = con.execute("SELECT hashtag_id FROM hashtags WHERE name=?", (name,)).fetchone()
    if r and r["hashtag_id"]:
        return r["hashtag_id"]
    info = tts._call("challenge/detail", {**tts._base_params(region), "challengeName": name}).get("challengeInfo") or {}
    ch, st = info.get("challenge") or {}, info.get("statsV2") or info.get("stats") or {}
    if not ch.get("id"):
        raise NotFound(f"Không có hashtag #{name}")
    con.execute("INSERT OR REPLACE INTO hashtags VALUES (?,?,?,?,?)",
                (name, str(ch["id"]), db._i(st.get("viewCount")), db._i(st.get("videoCount")), db.now_iso()))
    con.commit()
    return str(ch["id"])


def collect_tag(con, name: str, niche: str | None, ts: str, pages: int, region: str,
                page_size: int = 20) -> set[str]:
    hid = resolve_hashtag(con, name, region)
    cursor, seen = 0, set()
    for _ in range(max(1, pages)):
        d = tts._call("challenge/item_list", {**tts._base_params(region), "challengeID": hid,
                                              "cursor": str(cursor), "count": str(page_size), "coverFormat": "2"})
        for it in d.get("itemList") or []:
            vid = db.save_web_item(con, it, name, niche, ts)
            if vid:
                seen.add(vid)
        con.commit()
        if not d.get("hasMore"):
            break
        cursor = d.get("cursor") or cursor + page_size
    return seen


def refresh_video(con, vid: str, ts: str, region: str) -> bool:
    d = tts._call("item/detail", {**tts._base_params(region), "itemId": vid})
    it = (d.get("itemInfo") or {}).get("itemStruct") or {}
    if not it.get("id"):
        return False  # deleted / private / TikTok Shop: expected
    db.save_web_item(con, it, None, None, ts)
    con.commit()
    return True


# ------------------------------------------------------------------ one pass
def run_once(opts: dict | None = None, log=print, settings: dict | None = None) -> dict:
    """`settings` (the app settings) turns on the optional parts: YouTube Shorts and Telegram."""
    o = {**DEFAULTS, **(opts or {})}
    st = settings or {}
    if not db.try_lock("collect", ttl=3 * 3600):
        return {"ok": False, "error": "Đang có một lượt thu thập khác chạy."}
    con = db.connect()
    ts = db.now_iso()
    run_id = con.execute("INSERT INTO runs (started_at) VALUES (?)", (ts,)).lastrowid
    con.commit()
    tags = [(r["tag"], r["niche"]) for r in con.execute("SELECT tag, niche FROM watch WHERE enabled=1 ORDER BY tag")]
    seen: set[str] = set()
    errors, refreshed, note, note_tr = 0, 0, "", ""
    breaker = Breaker()
    try:
        for i, (tag, niche) in enumerate(tags):
            _state(running=True, phase="hashtag", done=i, total=len(tags), msg=f"#{tag}", started=time.time())
            try:
                got = collect_tag(con, tag, niche, ts, int(o["pages"]), o["region"], int(o["page_size"]))
                seen |= got
                breaker.ok()
                log(f"#{tag:<16} {len(got):>3} video")
            except DownloadError as e:
                errors += 1
                log(f"#{tag:<16} LỖI {e}")
                breaker.fail(e)
        # re-snapshot promising recent videos this pass did not see
        scoring.refresh()
        cutoff = time.time() - float(o["refresh_days"]) * 86400
        cand = [r["id"] for r in con.execute(
            "SELECT id FROM scores WHERE platform='tiktok' AND created_ts >= ? ORDER BY score DESC LIMIT ?",
            (cutoff, int(o["refresh_limit"]) + len(seen)))
            if r["id"] not in seen][: int(o["refresh_limit"])]
        for i, vid in enumerate(cand):
            _state(running=True, phase="refresh", done=i, total=len(cand), msg=f"chụp lại {vid}")
            try:
                refreshed += refresh_video(con, vid, ts, o["region"])
                breaker.ok()
            except NotFound:
                continue
            except DownloadError as e:
                errors += 1
                log(f"refresh {vid}: {e}")
                breaker.fail(e)
        # 🎵/#️⃣ trends: snapshot TikTok-wide video counts of the sounds/hashtags worth watching
        if o.get("trends"):
            from viral import trends
            scoring.refresh()
            _state(running=True, phase="trends", done=0, total=0, msg="âm thanh / hashtag")
            tracked = trends.track(o["region"], log=log, breaker=breaker)
            note_tr = f" trend={tracked}"
        else:
            note_tr = ""
    except RunAborted as e:
        note = str(e)
        note_tr = ""
        log(f"Dừng lượt: {e}")
    finally:
        note_yt = ""
        if st.get("yt_key") and st.get("yt_enabled", True):  # independent of TikTok: runs even after a block
            from viral import youtube
            try:
                yr = youtube.run(st, log, progress=lambda m: _state(running=True, phase="youtube", done=0,
                                                                    total=0, msg=m))
                note_yt = f" yt={yr['trending'] + yr['searched']}/{yr['refreshed']}"
                errors += yr["errors"]
            except Exception as e:  # noqa: BLE001
                errors += 1
                log(f"YouTube LỖI {e}")
        if st.get("yt_key"):  # the user's own channels (tab 📈 Kênh tôi): ~2-4 quota units each
            from viral import mychannel
            try:
                mychannel.sync(st, log)
                from viral import suggest
                for ch in mychannel.channels():  # 🎯 Gợi ý cho kênh: keyword searches, every 12 h
                    suggest.search(st, ch, log)
            except Exception as e:  # noqa: BLE001 — never fails the pass
                log(f"Kênh của tôi LỖI {e}")
        con.execute("UPDATE runs SET finished_at=?, videos_seen=?, errors=?, note=? WHERE id=?",
                    (db.now_iso(), len(seen) + refreshed, errors,
                     (note + " | " if note else "") + f"hashtag={len(seen)} refresh={refreshed}" + note_tr + note_yt,
                     run_id))
        con.commit()
        try:
            scoring.refresh()
        finally:
            _state(running=False, phase="", msg="", done=0, total=0, last_error="")  # a finished pass clears an old error
            db.unlock("collect")
    log(f"Xong: {len(seen)} video từ hashtag, {refreshed} video chụp lại, {errors} lỗi")
    if st.get("tg_token") and st.get("tg_chat"):
        from viral import notify
        # "down" only when TikTok could not be reached at all, not for a few failed hashtags
        down = bool(note) or (tags and not seen and errors >= len(tags))
        notify.after_run(st, not down, note or f"{errors} lỗi, không lấy được video nào.", log)
    return {"ok": not note, "seen": len(seen), "refreshed": refreshed, "errors": errors, "note": note}


# ------------------------------------------------------------------ hunting
def related_tags(con, video_ids: set[str], exclude: set[str], top: int = 15) -> list[tuple[str, int]]:
    if not video_ids:
        return []
    ids = list(video_ids)
    cnt: Counter = Counter()
    for i in range(0, len(ids), 500):
        part = ids[i:i + 500]
        cnt.update(r[0] for r in con.execute(
            f"SELECT tag FROM video_tags WHERE video_id IN ({','.join('?' * len(part))})", part))
    return [(t, n) for t, n in cnt.most_common() if t not in exclude and t not in GENERIC and n >= 2][:top]


def hunt(keyword: str, region: str = "VN", pages: int = 3, expand: int = 3, label: str | None = None,
         mode: str = "auto", cookie: str = "") -> dict:
    """keyword -> its hashtag (+ up to `expand` related hashtags carrying the keyword), stored under
    niche `label`. '@handle' lists a channel (yt-dlp); mode 'keyword' uses the logged-in search."""
    keyword = keyword.strip()
    con = db.connect()
    ts = db.now_iso()
    out = {"keyword": keyword, "niche": label or keyword.lstrip("#"), "tags_done": [], "errors": [], "related": [],
           "video_ids": set()}
    if keyword.startswith("@"):
        handle = keyword.lstrip("@")
        out["niche"] = label or f"@{handle}"
        res = tts._channel_entries(handle, 0, pages * 20)
        for e in res:
            vid = db.save_flat_entry(con, e, f"@{handle}", out["niche"], ts)
            if vid:
                out["video_ids"].add(vid)
        con.commit()
    elif mode == "keyword":
        d = tts._keyword_raw(keyword, region, 0, 30, cookie)
        for it in d.get("item_list") or []:
            vid = db.save_web_item(con, it, f"q:{keyword}", out["niche"], ts)
            if vid:
                out["video_ids"].add(vid)
        con.commit()
    else:
        cands = [to_tag(keyword)] + [c for c in tts.hashtag_candidates(keyword) if c != to_tag(keyword)]
        tag = None
        for c in [c for c in cands if c]:
            try:
                out["video_ids"] |= collect_tag(con, c, out["niche"], ts, pages, region)
                tag = c
                break
            except NotFound:
                continue
        if not tag:
            raise NotFound(f"Không tìm thấy hashtag cho '{keyword}'. Thử từ ngắn hơn, vd. 'rubik', 'skincare'.")
        out["tags_done"].append(tag)
        for t, _n in [r for r in related_tags(con, out["video_ids"], {tag}) if tag in r[0]][:expand]:
            try:
                out["video_ids"] |= collect_tag(con, t, out["niche"], ts, max(1, pages - 1), region)
                out["tags_done"].append(t)
            except DownloadError as e:
                out["errors"].append(f"#{t}: {e}")
    out["related"] = related_tags(con, out["video_ids"], set(out["tags_done"]))
    scoring.refresh()
    out["count"] = len(out["video_ids"])
    out["video_ids"] = list(out["video_ids"])
    return out


def follow(niche: str, tags: list[str], region: str | None = None) -> int:
    """region None keeps the niche's country (a hunt adding tags to a US niche stays US); '' = home."""
    con = db.connect()
    if region is None:
        r = con.execute("SELECT region FROM watch WHERE niche=? AND COALESCE(region, '') != '' LIMIT 1",
                        (niche,)).fetchone()
        region = r[0] if r else ""
    n = 0
    for t in tags:
        t = to_tag(t)
        if t:
            n += con.execute("INSERT OR REPLACE INTO watch (tag, niche, source, enabled, added_at, region) VALUES "
                             "(?,?,'hunt',1,?,?)", (t, niche, db.now_iso(), (region or "").upper())).rowcount
    con.commit()
    return n


def check_add(niche: str, tag: str, region: str) -> str:
    """Why a hashtag typed into the watch box cannot be added as asked ('' = fine).
    A TikTok hashtag is one worldwide feed: following it twice, or for two countries, gives nothing new."""
    con = db.connect()
    t = to_tag(tag)
    if not t:
        return "Hashtag không hợp lệ."
    region = (region or "").upper()
    old = con.execute("SELECT niche, COALESCE(region, '') FROM watch WHERE tag=?", (t,)).fetchone()
    if old:
        where = f"ngách “{old[0]}”" + (f" ({old[1]})" if old[1] else "")
        return (f"#{t} đã có trong {where}. Một hashtag TikTok cho cùng một danh sách video ở mọi nước, nên không "
                f"theo dõi lần nữa được. Muốn lấy video của nước khác, dùng hashtag viết bằng tiếng nước đó.")
    nr = con.execute("SELECT DISTINCT COALESCE(region, '') FROM watch WHERE niche=?", (niche,)).fetchall()
    if nr and {r[0] for r in nr} != {region}:
        return (f"Ngách “{niche}” đang tính cho nước khác. Đặt nhãn ngách mới, hoặc đổi nước của cả ngách "
                f"ở ô chọn bên phải tên ngách.")
    return ""


def set_niche_region(niche: str, region: str) -> int:
    con = db.connect()
    n = con.execute("UPDATE watch SET region=? WHERE niche=?", ((region or "").upper(), niche)).rowcount
    con.commit()
    return n


def unfollow_niche(niche: str) -> int:
    con = db.connect()
    n = con.execute("DELETE FROM watch WHERE niche=?", (niche,)).rowcount
    con.commit()
    return n


# ------------------------------------------------------------------ background schedule (app open)
class Scheduler:
    def __init__(self, settings_fn):
        self._settings = settings_fn
        self._kick = threading.Event()
        self._busy = False
        threading.Thread(target=self._loop, name="viral-collector", daemon=True).start()

    def run_now(self) -> bool:
        if self._busy or state().get("running"):
            return False
        self._kick.set()
        return True

    def next_due(self) -> float | None:
        s = self._settings()
        if not s.get("viral_auto"):
            return None
        last = db.iso_ts(db.connect().execute("SELECT max(finished_at) FROM runs").fetchone()[0])
        return (last or 0) + float(s.get("viral_interval_min") or 120) * 60

    def _loop(self):
        time.sleep(20)  # let the window come up first
        while True:
            forced = self._kick.wait(60)
            self._kick.clear()
            try:
                due = self.next_due()
                if forced or (due is not None and time.time() >= due):
                    s = self._settings()
                    self._busy = True
                    run_once({"pages": s.get("viral_pages") or 3, "region": s.get("viral_region") or "VN",
                              "trends": bool(s.get("viral_trends", True))},
                             log=lambda *_: None, settings=s)
            except Exception as e:  # never let the thread die
                _state(running=False, msg="", last_error=f"{type(e).__name__}: {e}")
            finally:
                self._busy = False
