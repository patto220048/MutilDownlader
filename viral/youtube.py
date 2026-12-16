"""YouTube Shorts through the official Data API v3 (ported from TVV yt_client.py / yt_collect.py).

Free quota: 10,000 units per Pacific day. search.list = 100 units, videos.list / channels.list = 1 unit
per 50 ids. Usage is counted in yt_quota, and searches stop before the last SEARCH_RESERVE units so the
cheap stat refreshes keep working.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
from datetime import datetime, timedelta, timezone

from core import http
from core.errors import NetworkError
from viral import db

API = "https://www.googleapis.com/youtube/v3"
DAILY_LIMIT = 10_000
SEARCH_RESERVE = 1_500
MAX_SECONDS = 180
TRENDING_NICHE = "YouTube thịnh hành"
# The trending chart per category holds far more Shorts than the overall chart (~270 per country for
# ~10 units, measured 2026-12-16): film, music, pets, sport, people, comedy, entertainment, howto, science.
TREND_CATS = (None, "1", "10", "15", "17", "22", "23", "24", "26", "28")
REGIONS = {"VN": ("Việt Nam", "🇻🇳", "vi"), "US": ("Mỹ", "🇺🇸", "en"), "GB": ("Anh", "🇬🇧", "en"),
           "JP": ("Nhật", "🇯🇵", "ja"), "KR": ("Hàn", "🇰🇷", "ko"), "TH": ("Thái Lan", "🇹🇭", "th"),
           "ID": ("Indonesia", "🇮🇩", "id"), "SG": ("Singapore", "🇸🇬", "en"), "PH": ("Philippines", "🇵🇭", "en"),
           "IN": ("Ấn Độ", "🇮🇳", "hi"), "TW": ("Đài Loan", "🇹🇼", "zh-Hant"), "BR": ("Brazil", "🇧🇷", "pt"),
           "MX": ("Mexico", "🇲🇽", "es"), "DE": ("Đức", "🇩🇪", "de"), "FR": ("Pháp", "🇫🇷", "fr")}
MAX_EXTRA = 6
REFRESH_LIMIT = 2000


def region_niche(region: str) -> str:
    name, flag, _ = REGIONS.get(region, (region, "", None))
    return f"{flag} Thịnh hành {name}".strip()


def extra_regions(s: dict) -> list[str]:
    """The other countries to watch (setting viral_regions_extra, 'US,JP'), primary excluded."""
    raw = s.get("viral_regions_extra") or ""
    items = raw if isinstance(raw, list) else str(raw).replace(";", ",").split(",")
    primary = (s.get("viral_region") or "VN").upper()
    out = []
    for r in items:
        r = str(r).strip().upper()
        if len(r) == 2 and r.isalpha() and r != primary and r not in out:
            out.append(r)
    return out[:MAX_EXTRA]


class YtError(RuntimeError):
    def __init__(self, status: int, reason: str, message: str):
        super().__init__(f"HTTP {status} {reason}: {message}" if status else message)
        self.status, self.reason = status, reason


def _pt_day() -> str:
    # Google resets the quota at midnight Pacific time; PST (UTC-8) is close enough all year
    return (datetime.now(timezone.utc) - timedelta(hours=8)).strftime("%Y-%m-%d")


def quota_used() -> int:
    r = db.connect().execute("SELECT units FROM yt_quota WHERE day=?", (_pt_day(),)).fetchone()
    return r["units"] if r else 0


def _spend(units: int) -> None:
    con = db.connect()
    con.execute("INSERT INTO yt_quota VALUES (?, ?) ON CONFLICT(day) DO UPDATE SET units = units + ?",
                (_pt_day(), units, units))
    con.commit()


def iso_duration_ms(d: str | None) -> int | None:
    """'PT1M5S' -> 65000."""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return None
    days, h, mi, s = (int(g or 0) for g in m.groups())
    return ((days * 24 + h) * 3600 + mi * 60 + s) * 1000


class YouTube:
    def __init__(self, key: str):
        self.key = (key or "").strip()
        if not self.key:
            raise YtError(0, "NO_KEY", "Chưa có API key YouTube (Cài đặt → Săn viral).")

    def _get(self, resource: str, cost: int, **params) -> dict:
        params = {k: v for k, v in params.items() if v is not None}
        params["key"] = self.key
        try:
            r = http.urllib_request(f"{API}/{resource}?{urllib.parse.urlencode(params)}", timeout=30)
        except NetworkError as e:
            raise YtError(0, "UNREACHABLE", f"Không kết nối được YouTube: {e}") from e
        finally:
            _spend(cost)
        try:
            body = json.loads(r.body or b"{}")
        except ValueError:
            body = {}
        if r.status != 200:
            err = body.get("error", {})
            reason = (err.get("errors") or [{}])[0].get("reason", "error")
            raise YtError(r.status, reason, err.get("message", ""))
        return body

    def can_search(self) -> bool:
        return quota_used() + 100 <= DAILY_LIMIT - SEARCH_RESERVE

    def search_shorts(self, query: str, region: str, after: str) -> list[str]:
        r = self._get("search", 100, part="id", q=query, type="video", videoDuration="short", regionCode=region,
                      relevanceLanguage=REGIONS.get(region, (0, 0, None))[2], order="viewCount",
                      publishedAfter=after, maxResults=50)
        return [it["id"]["videoId"] for it in r.get("items", []) if it.get("id", {}).get("videoId")]

    def most_popular(self, region: str, category: str | None = None) -> list[dict]:
        r = self._get("videos", 1, part="snippet,statistics,contentDetails", chart="mostPopular",
                      regionCode=region, videoCategoryId=category, maxResults=50)
        return r.get("items", [])

    def videos(self, ids: list[str]) -> list[dict]:
        out = []
        for i in range(0, len(ids), 50):
            out += self._get("videos", 1, part="snippet,statistics,contentDetails",
                             id=",".join(ids[i:i + 50])).get("items", [])
        return out

    def channels(self, ids: list[str]) -> dict[str, dict]:
        out, ids = {}, list(dict.fromkeys(i for i in ids if i))
        for i in range(0, len(ids), 50):
            r = self._get("channels", 1, part="snippet,statistics", id=",".join(ids[i:i + 50]))
            out.update({c["id"]: c for c in r.get("items", [])})
        return out


def save_youtube(con, v: dict, channel: dict | None, source: str | None, niche: str | None, ts: str) -> None:
    """One videos.list item (+ its channels.list item when known) and a stats snapshot."""
    sn, st, cd = v.get("snippet", {}), v.get("statistics", {}), v.get("contentDetails", {})
    ch_id = sn.get("channelId")
    cst = (channel or {}).get("statistics", {})
    handle = ((channel or {}).get("snippet", {}).get("customUrl") or sn.get("channelTitle") or "").lstrip("@")
    con.execute(
        """INSERT INTO authors (id, handle, nickname, followers, video_count, total_likes, verified, updated_at)
           VALUES (?,?,?,?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET
             handle=CASE WHEN ? THEN excluded.handle ELSE authors.handle END, nickname=excluded.nickname,
             followers=COALESCE(excluded.followers, authors.followers),
             video_count=COALESCE(excluded.video_count, authors.video_count), updated_at=excluded.updated_at""",
        (ch_id, handle, sn.get("channelTitle"),
         None if cst.get("hiddenSubscriberCount") else db._i(cst.get("subscriberCount")),
         db._i(cst.get("videoCount")), None, 0, ts, int(channel is not None)))
    thumbs = sn.get("thumbnails", {})
    cover = next((thumbs[k]["url"] for k in ("maxres", "standard", "high", "medium", "default") if k in thumbs), None)
    vid = v["id"]
    con.execute(
        """INSERT INTO videos (id, url, author_id, description, cover_url, music_id, music_title,
                               duration_ms, created_at, first_seen, last_seen, platform)
           VALUES (?,?,?,?,?,?,?,?,?,?,?, 'youtube')
           ON CONFLICT(id) DO UPDATE SET cover_url=COALESCE(excluded.cover_url, videos.cover_url),
             description=excluded.description, last_seen=excluded.last_seen""",
        (vid, f"https://www.youtube.com/shorts/{vid}", ch_id, sn.get("title"), cover, None, None,
         iso_duration_ms(cd.get("duration")), sn.get("publishedAt"), ts, ts))
    text = f"{sn.get('title', '')} {sn.get('description', '')}"
    tags = {t.lower().lstrip("#") for t in sn.get("tags") or []} | {m.lower() for m in re.findall(r"#(\w+)", text)}
    for tag in tags:
        if tag:
            con.execute("INSERT OR IGNORE INTO video_tags VALUES (?,?)", (vid, tag.replace(" ", "")))
    if source:
        con.execute("INSERT OR IGNORE INTO video_sources VALUES (?,?,?)", (vid, source, niche))
    con.execute("INSERT OR REPLACE INTO snapshots VALUES (?,?,?,?,?,?,?)",
                (vid, ts, db._i(st.get("viewCount")), db._i(st.get("likeCount")), db._i(st.get("commentCount")),
                 None, None))


def is_short(v: dict) -> bool:
    ms = iso_duration_ms(v.get("contentDetails", {}).get("duration"))
    return ms is not None and 0 < ms <= MAX_SECONDS * 1000


def _store(yt: YouTube, items: list[dict], source: str | None, niche: str | None, ts: str) -> set[str]:
    shorts = [v for v in items if is_short(v)]
    if not shorts:
        return set()
    chans = yt.channels([v["snippet"]["channelId"] for v in shorts])
    con = db.connect()
    for v in shorts:
        save_youtube(con, v, chans.get(v["snippet"]["channelId"]), source, niche, ts)
    con.commit()
    return {v["id"] for v in shorts}


def search_keyword(yt: YouTube, query: str, niche: str, ts: str, region: str = "VN", days: int = 7) -> set[str]:
    after = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    ids = yt.search_shorts(query, region, after)
    return _store(yt, yt.videos(ids), f"yt:{query}", niche, ts)


def parse_keywords(text: str) -> list[dict]:
    """'query | niche' per line ('#' starts a comment); the niche defaults to the query."""
    out = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        q, _, n = line.partition("|")
        if q.strip():
            out.append({"query": q.strip(), "niche": n.strip() or q.strip()})
    return out


def keywords(s: dict) -> list[dict]:
    kws = parse_keywords(s.get("yt_keywords", ""))
    if s.get("yt_watch_niches", True):
        for (niche,) in db.connect().execute(  # a niche followed for another country is a TikTok tag list
                "SELECT DISTINCT niche FROM watch WHERE enabled=1 AND niche != '' AND COALESCE(region, '')=''"):
            kws.append({"query": niche, "niche": niche})
    seen, out = set(), []
    for k in kws:
        if k["query"].lower() not in seen:
            seen.add(k["query"].lower())
            out.append(k)
    return out


def _yt_state(key: str, value: str | None = None) -> str | None:
    con = db.connect()
    if value is not None:
        con.execute("INSERT OR REPLACE INTO yt_state VALUES (?,?)", (key, value))
        con.commit()
        return value
    r = con.execute("SELECT value FROM yt_state WHERE key=?", (key,)).fetchone()
    return r["value"] if r else None


def run(s: dict, log=print, force_search: bool = False, progress=None) -> dict:
    """Trending chart (1 unit, every pass) + keyword searches (100 units each, every yt_search_hours)
    + stat refresh of recent Shorts (1 unit per 50)."""
    res = {"trending": 0, "searched": 0, "refreshed": 0, "errors": 0}
    if not (s.get("yt_enabled", True) and s.get("yt_key")):
        return res
    yt = YouTube(s["yt_key"])
    region = s.get("viral_region") or "VN"
    ts = db.now_iso()
    seen: set[str] = set()
    progress = progress or (lambda msg: None)
    res["regions"] = {}
    for rg in [region] + extra_regions(s):
        primary = rg == region
        niche, source = (TRENDING_NICHE, "yt:trending") if primary else (region_niche(rg), f"yt:trending:{rg}")
        progress(f"YouTube thịnh hành {rg}")
        got: set[str] = set()
        for cat in TREND_CATS:
            try:
                got |= _store(yt, yt.most_popular(rg, cat), source, niche, ts)
            except YtError as e:
                if cat is None:  # the overall chart failing means the key or the country is wrong
                    res["errors"] += 1
                    log(f"YouTube thịnh hành {rg} LỖI {e}")
                    if primary and (e.reason in {"keyInvalid", "API_KEY_INVALID", "badRequest", "forbidden",
                                                 "accessNotConfigured"} or e.status in (400, 403)):
                        res["fatal"] = str(e)
                        return res
                    break
                if e.reason == "quotaExceeded":
                    break
                # some categories have no chart in some countries (404 / 400): skip quietly
        seen |= got
        res["regions"][rg] = len(got)
        res["trending"] += len(got)
        log(f"YouTube thịnh hành {rg}: {len(got)} Shorts")
    last = db.iso_ts(_yt_state("last_search"))
    if force_search or not last or time.time() - last >= float(s.get("yt_search_hours") or 6) * 3600:
        for k in keywords(s):
            if not yt.can_search():
                log("YouTube: gần hết quota hôm nay — dừng tìm kiếm, mai tiếp tục")
                break
            progress(f"YouTube '{k['query']}'")
            try:
                got = search_keyword(yt, k["query"], k["niche"], ts, region)
                seen |= got
                res["searched"] += len(got)
                log(f"YouTube '{k['query']}': {len(got)} Shorts")
            except YtError as e:
                res["errors"] += 1
                log(f"YouTube '{k['query']}' LỖI {e}")
                if e.reason in {"quotaExceeded", "keyInvalid", "forbidden"}:
                    break
        _yt_state("last_search", ts)
    cutoff = db.ts_iso(time.time() - 7 * 86400)
    ids = [r["id"] for r in db.connect().execute(
        "SELECT id FROM videos WHERE platform='youtube' AND created_at >= ? ORDER BY last_seen DESC LIMIT ?",
        (cutoff, REFRESH_LIMIT)) if r["id"] not in seen]
    if ids:
        progress("YouTube làm mới số liệu")
        try:
            items = yt.videos(ids)
            con = db.connect()
            for v in items:
                save_youtube(con, v, None, None, None, ts)  # channel stats kept from first sight
            con.commit()
            res["refreshed"] = len(items)
        except YtError as e:
            res["errors"] += 1
            log(f"YouTube làm mới LỖI {e}")
    log(f"YouTube xong: {res['trending']} thịnh hành, {res['searched']} từ tìm kiếm, {res['refreshed']} làm mới, "
        f"{res['errors']} lỗi · quota hôm nay {quota_used()}/{DAILY_LIMIT}")
    return res


def hunt(s: dict, query: str, niche: str) -> int:
    """One keyword search for the hunt box (100 units)."""
    yt = YouTube(s.get("yt_key", ""))
    if not yt.can_search():
        raise YtError(0, "quota", "YouTube: gần hết quota hôm nay, mai thử lại.")
    return len(search_keyword(yt, query, niche, db.now_iso(), s.get("viral_region") or "VN"))
