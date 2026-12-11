"""Find viral TikTok videos (ported from douyin-api/tiktok_viral_hunter.py).

Three ways in:
  * niche / #hashtag (default, no cookie): keyword -> hashtag candidates ->
    /api/challenge/detail/ -> /api/challenge/item_list/, signed with Evil0ctal's
    X-Bogus/X-Gnarly signer (vendor/dtk_signing/tiktok_sign.py).
  * @channel: listed through yt-dlp's TikTok user extractor. TikTok now refuses
    /api/user/detail/ to a guest (statusCode -1), which broke this path in the
    original tool; yt-dlp still returns every post with its counters.
  * exact keyword search: /api/search/item/full/ - needs a logged-in cookie.
"""
from __future__ import annotations

import json
import random
import re
import time
import unicodedata

from core import http
from core.errors import Blocked, NeedLogin, NetworkError, NotFound
from core.ratelimit import Throttle
from vendor.dtk_signing import tiktok_sign

API = "https://www.tiktok.com/api"
REGIONS = {
    "VN": ("Asia/Saigon", "vi-VN", "vi"), "US": ("America/Los_Angeles", "en-US", "en"),
    "GB": ("Europe/London", "en-GB", "en"), "JP": ("Asia/Tokyo", "ja-JP", "ja"),
    "KR": ("Asia/Seoul", "ko-KR", "ko"), "TH": ("Asia/Bangkok", "th-TH", "th"),
    "ID": ("Asia/Jakarta", "id-ID", "id"), "SG": ("Asia/Singapore", "en-SG", "en"),
}
# Search calls are cheap for us but count against the same guest as everything else.
throttle = Throttle(per_minute=20, burst=4)


def _device_id() -> str:
    return str(random.randint(1, 9)) + "".join(str(random.randint(0, 9)) for _ in range(18))


def _base_params(region: str) -> dict[str, str]:
    tz, browser_lang, lang = REGIONS.get(region, REGIONS["VN"])
    return {
        "aid": "1988", "app_language": lang, "app_name": "tiktok_web", "browser_language": browser_lang,
        "browser_name": "Mozilla", "browser_online": "true", "browser_platform": "Win32",
        "browser_version": "5.0 (Windows)", "channel": "tiktok_web", "cookie_enabled": "true",
        "device_id": _device_id(), "device_platform": "web_pc", "focus_state": "true",
        "from_page": "user", "history_len": "4", "is_fullscreen": "false", "is_page_visible": "true",
        "language": lang, "os": "windows", "priority_region": region, "referer": "",
        "region": region, "root_referer": "https://www.tiktok.com/", "screen_height": "1080",
        "screen_width": "1920", "tz_name": tz, "webcast_language": lang,
    }


def _cookie_value(cookie: str, key: str) -> str:
    for part in (cookie or "").split(";"):
        if "=" in part:
            k, v = part.strip().split("=", 1)
            if k.strip() == key:
                return v.strip()
    return ""


def _call(path: str, params: dict[str, str], cookie: str = "", penalize: bool = True) -> dict:
    throttle.acquire(lambda: False, lambda _msg: None)
    signed_query, _ = tiktok_sign.sign(list(params.items()), http.CHROME_UA,
                                       ms_token=_cookie_value(cookie, "msToken"))
    headers = {
        "User-Agent": http.CHROME_UA,
        "Referer": "https://www.tiktok.com/",
        "Origin": "https://www.tiktok.com",
        "Accept": "application/json, text/plain, */*",
    }
    if cookie:
        headers["Cookie"] = cookie
    r = http.api_get(f"{API}/{path}/?{signed_query}", headers, timeout=20)
    if r.status in (401, 403, 429) or not r.body.strip():
        if penalize:  # a refused comment read (bad cookie) must not stall the collector
            throttle.report_blocked()
        raise Blocked(f"TikTok từ chối ({r.status}, {len(r.body)} byte). Thử lại sau ít phút.")
    try:
        data = json.loads(r.body)
    except ValueError as e:
        raise NetworkError(f"TikTok trả về dữ liệu lạ ({r.status}).") from e
    throttle.report_ok()
    return data


# ------------------------------------------------------------------ normalise
def _strip_accents(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def hashtag_candidates(keyword: str) -> list[str]:
    raw = keyword.strip().lstrip("#")
    plain = _strip_accents(raw).lower()
    out: list[str] = []
    for c in (re.sub(r"[^a-z0-9_]+", "", plain), re.sub(r"\s+", "", raw.lower())):
        if c and c not in out:
            out.append(c)
    words = [w for w in re.split(r"[^a-z0-9]+", plain) if w]
    if len(words) > 2 and "".join(words[:2]) not in out:
        out.append("".join(words[:2]))
    return out


def _video(vid: str, desc: str, ts: int, duration: int, unique_id: str, nickname: str, avatar: str,
           followers: int, views: int, likes: int, comments: int, shares: int, saves: int,
           cover: str, tags: list[str], source: str, url: str = "") -> dict:
    eng = likes + comments + shares + saves
    return {
        "id": vid, "desc": desc or "(Không có mô tả)", "createTime": ts, "duration": duration,
        "author": {"uniqueId": unique_id, "nickname": nickname or unique_id, "avatar": avatar,
                   "followers": followers},
        "stats": {"views": views, "likes": likes, "comments": comments, "shares": shares, "saves": saves,
                  "engagementRate": round(eng * 100 / views, 2) if views else 0.0},
        "tags": tags, "coverUrl": cover, "source": source,
        "tiktokUrl": url or f"https://www.tiktok.com/@{unique_id}/video/{vid}",
    }


def _from_api(items: list, source: str) -> list[dict]:
    out = []
    for it in items or []:
        if not isinstance(it, dict) or not it.get("id"):
            continue
        st = it.get("statsV2") or it.get("stats") or {}
        au = it.get("author") or {}
        ast = it.get("authorStatsV2") or it.get("authorStats") or {}
        v = it.get("video") or {}
        uid = au.get("uniqueId") or "user"
        tags = []
        for ex in it.get("textExtra") or []:
            t = ex.get("hashtagName")
            if t and t not in tags:
                tags.append(t)
        out.append(_video(
            str(it["id"]), it.get("desc") or "", int(it.get("createTime") or 0), int(v.get("duration") or 0),
            uid, au.get("nickname") or "", au.get("avatarThumb") or "", int(ast.get("followerCount") or 0),
            int(st.get("playCount") or 0), int(st.get("diggCount") or 0), int(st.get("commentCount") or 0),
            int(st.get("shareCount") or 0), int(st.get("collectCount") or 0),
            v.get("originCover") or v.get("cover") or v.get("dynamicCover") or "", tags, source,
        ))
    return out


def _from_ytdlp(entries: list, source: str) -> list[dict]:
    out = []
    for e in entries or []:
        if not e or not e.get("id"):
            continue
        thumbs = [t.get("url") for t in (e.get("thumbnails") or []) if t.get("url")]
        uid = e.get("uploader") or e.get("uploader_id") or "user"
        desc = e.get("description") or e.get("title") or ""
        tags = list(dict.fromkeys(re.findall(r"#([^\s#]+)", desc)))
        out.append(_video(
            str(e["id"]), desc, int(e.get("timestamp") or 0), int(e.get("duration") or 0),
            uid, e.get("channel") or uid, "", 0,
            int(e.get("view_count") or 0), int(e.get("like_count") or 0), int(e.get("comment_count") or 0),
            int(e.get("repost_count") or 0), int(e.get("save_count") or 0),
            thumbs[-1] if thumbs else "", tags, source, e.get("url") or "",
        ))
    return out


# ------------------------------------------------------------------ strategies
def _channel_entries(handle: str, start: int, count: int) -> list[dict]:
    """Raw yt-dlp flat entries of a channel (TikTok refuses /api/user/detail/ to guests)."""
    from engines.ytdlp_engine import _yt_dlp

    yt_dlp = _yt_dlp()
    opts = {"extract_flat": True, "quiet": True, "no_warnings": True, "skip_download": True,
            "playliststart": start + 1, "playlistend": start + count}
    if http.get_proxy():
        opts["proxy"] = http.get_proxy()
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"https://www.tiktok.com/@{handle}", download=False)
    except yt_dlp.utils.DownloadError as e:
        msg = str(e)
        if "not exist" in msg.lower() or "404" in msg:
            raise NotFound(f"Không tìm thấy kênh @{handle}.") from e
        raise Blocked(msg) from e
    return [e for e in info.get("entries") or [] if e]


def _by_channel(handle: str, cursor: int, count: int) -> dict:
    entries = _channel_entries(handle, cursor, count)
    first = entries[0] if entries else {}
    return {
        "strategy": "user_posts",
        "meta": {"channel": first.get("channel") or handle, "uniqueId": handle},
        "cursor": str(cursor + len(entries)), "hasMore": len(entries) >= count,
        "videos": _from_ytdlp(entries, f"Kênh @{handle}"),
    }


def _keyword_raw(keyword: str, region: str, cursor: int, count: int, cookie: str) -> dict:
    if not cookie:
        raise NeedLogin("Tìm chính xác cụm từ cần cookie TikTok đã đăng nhập (dán trong Cài đặt).")
    data = _call("search/item/full", {**_base_params(region), "keyword": keyword, "offset": str(cursor),
                                      "count": str(count), "search_source": "normal_search"}, cookie)
    if data.get("status_code") == 2483:
        raise NeedLogin("Cookie TikTok chưa đăng nhập hoặc đã hết hạn (lỗi 2483).")
    return data


def _by_keyword(keyword: str, region: str, cursor: int, count: int, cookie: str) -> dict:
    data = _keyword_raw(keyword, region, cursor, count, cookie)
    return {"strategy": "keyword_search", "meta": {}, "cursor": str(data.get("cursor") or 0),
            "hasMore": bool(data.get("has_more")), "videos": _from_api(data.get("item_list"), f"Từ khoá: {keyword}")}


def _by_hashtag(keyword: str, region: str, cursor: int, count: int, cookie: str, challenge_id: str) -> dict:
    meta: dict = {}
    if not challenge_id:
        for cand in hashtag_candidates(keyword):
            info = _call("challenge/detail", {**_base_params(region), "challengeName": cand}, cookie).get(
                "challengeInfo") or {}
            ch = info.get("challenge") or {}
            st = info.get("statsV2") or info.get("stats") or {}
            if ch.get("id"):
                challenge_id = str(ch["id"])
                meta = {"hashtag": ch.get("title") or cand, "challengeId": challenge_id,
                        "totalVideos": int(st.get("videoCount") or 0), "totalViews": int(st.get("viewCount") or 0)}
                break
        if not challenge_id:
            raise NotFound(f"Không tìm thấy hashtag phù hợp cho '{keyword}'. Thử từ ngắn hơn, "
                           "vd. 'skincare', 'decorphongtro'.")
    data = _call("challenge/item_list", {**_base_params(region), "challengeID": challenge_id,
                                         "cursor": str(cursor), "count": str(count), "coverFormat": "2"}, cookie)
    tag = meta.get("hashtag") or keyword.lstrip("#")
    meta.setdefault("challengeId", challenge_id)
    return {"strategy": "niche_hashtag", "meta": meta, "cursor": str(data.get("cursor") or 0),
            "hasMore": bool(data.get("hasMore")), "videos": _from_api(data.get("itemList"), f"#{tag}")}


def search(keyword: str, region: str = "VN", cursor: str | int = 0, count: int = 30, mode: str = "auto",
           cookie: str = "", challenge_id: str = "") -> dict:
    keyword = (keyword or "").strip()
    if not keyword:
        raise NotFound("Nhập từ khoá ngách, #hashtag hoặc @kênh.")
    region = (region or "VN").upper()
    cursor_i = int(str(cursor or 0) or 0)
    count = max(5, min(int(count or 30), 50))
    t0 = time.monotonic()
    if keyword.startswith("@") or mode == "user":
        res = _by_channel(keyword.lstrip("@").strip(), cursor_i, count)
    elif mode == "keyword":
        res = _by_keyword(keyword, region, cursor_i, count, cookie)
    else:
        res = _by_hashtag(keyword, region, cursor_i, count, cookie, challenge_id)
    res.update({"keyword": keyword, "region": region, "seconds": round(time.monotonic() - t0, 1)})
    return res
