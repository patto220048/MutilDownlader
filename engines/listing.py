"""List the videos of a channel / playlist / profile so the Downloads tab can pick and queue many at once.

YouTube: the Data API when a key is set (views + upload dates, 1 quota unit per 50 videos),
otherwise yt-dlp's flat listing (titles, durations, usually views, no dates).
TikTok: yt-dlp's user extractor (the same path as the viral tab's @channel search).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from core import http

MAX_ITEMS = 500

YT_CHANNEL = re.compile(r"youtube\.com/(@[\w.\-]+|channel/UC[\w-]{22}|c/[\w.\-]+|user/[\w.\-]+)(/(shorts|videos|streams))?/?(\?.*)?$", re.I)
YT_PLAYLIST = re.compile(r"youtube\.com/playlist\?", re.I)
TT_PROFILE = re.compile(r"tiktok\.com/@([\w.\-]+)/?(\?.*)?$", re.I)


def kind(url: str) -> str | None:
    """'yt_channel' | 'yt_playlist' | 'tt_profile' | None (a single video or something else)."""
    u = (url or "").strip()
    if YT_PLAYLIST.search(u) and "list=" in u:  # a /watch?v=…&list=… link is one video: not listed
        return "yt_playlist"
    if YT_CHANNEL.search(u):
        return "yt_channel"
    if TT_PROFILE.search(u):
        return "tt_profile"
    return None


def _item(platform, vid, url, title, views, duration, ts, thumb, likes=None) -> dict:
    return {"platform": platform, "id": str(vid), "url": url, "title": (title or "").strip() or "(không tiêu đề)",
            "views": int(views) if views is not None else None, "likes": int(likes) if likes is not None else None,
            "duration": int(duration or 0), "ts": int(ts or 0), "thumb": thumb or ""}


def _iso_secs(iso: str) -> int:
    m = re.fullmatch(r"P(?:\d+D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0) if m else 0


def _ts(iso: str) -> int:
    try:
        return int(datetime.strptime(iso[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp())
    except (ValueError, TypeError):
        return 0


def _yt_api(url: str, k: str, key: str, limit: int) -> dict:
    from viral.youtube import YouTube
    yt = YouTube(key)
    title = ""
    if k == "yt_playlist":
        pid = re.search(r"[?&]list=([\w-]+)", url).group(1)
        p = yt._get("playlists", 1, part="snippet", id=pid).get("items") or []
        title = p[0]["snippet"]["title"] if p else "Playlist"
    else:
        m = YT_CHANNEL.search(url).group(1)
        q = {"forHandle": m} if m.startswith("@") else {"id": m.split("/")[1]} if m.startswith("channel/") \
            else {"forUsername": m.split("/")[1]}
        c = yt._get("channels", 1, part="snippet,contentDetails", **q).get("items") or []
        if not c:
            raise LookupError("Không tìm thấy kênh này trên YouTube.")
        title = c[0]["snippet"]["title"]
        pid = c[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, token = [], None
    while len(ids) < limit:
        r = yt._get("playlistItems", 1, part="contentDetails", playlistId=pid, maxResults=50, pageToken=token)
        ids += [i["contentDetails"]["videoId"] for i in r.get("items") or []]
        token = r.get("nextPageToken")
        if not token:
            break
    items = []
    for v in yt.videos(ids[:limit]):
        sn, st = v["snippet"], v.get("statistics", {})
        th = sn.get("thumbnails") or {}
        thumb = (th.get("medium") or th.get("default") or {}).get("url", "")
        items.append(_item("youtube", v["id"], f"https://www.youtube.com/watch?v={v['id']}", sn.get("title"),
                           st.get("viewCount"), _iso_secs(v["contentDetails"].get("duration", "")),
                           _ts(sn.get("publishedAt", "")), thumb, st.get("likeCount")))
    return {"title": title, "items": items, "source": "YouTube API"}


def _ytdlp_flat(url: str, limit: int) -> list[dict]:
    from engines.ytdlp_engine import _yt_dlp
    yt_dlp = _yt_dlp()
    opts = {"extract_flat": True, "quiet": True, "no_warnings": True, "skip_download": True,
            "playlistend": limit, "lazy_playlist": True,
            "extractor_args": {"youtube": {"lang": ["vi"]}}}  # keep original titles, not English auto-translations
    if http.get_proxy():
        opts["proxy"] = http.get_proxy()
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    return info or {}


def _yt_flat(url: str, k: str, limit: int) -> dict:
    if k == "yt_channel" and not YT_CHANNEL.search(url).group(3):
        url = url.split("?")[0].rstrip("/") + "/videos"  # the channel page itself lists tabs, not videos
    info = _ytdlp_flat(url, limit)
    items = []
    for e in info.get("entries") or []:
        if not e or not e.get("id"):
            continue
        if e.get("_type") == "playlist":  # a tab inside the channel page
            continue
        thumbs = [t.get("url") for t in e.get("thumbnails") or [] if t.get("url")]
        vurl = e.get("url") or f"https://www.youtube.com/watch?v={e['id']}"
        if "/shorts/" in vurl:
            vurl = f"https://www.youtube.com/watch?v={e['id']}"
        items.append(_item("youtube", e["id"], vurl, e.get("title"), e.get("view_count"), e.get("duration"),
                           e.get("timestamp"), thumbs[-1] if thumbs else ""))
    return {"title": info.get("channel") or info.get("title") or "", "items": items[:limit], "source": "yt-dlp"}


def _tiktok(url: str, limit: int) -> dict:
    from engines import tiktok_search
    handle = TT_PROFILE.search(url).group(1)
    entries = tiktok_search._channel_entries(handle, 0, limit)
    items = []
    for v in tiktok_search._from_ytdlp(entries, ""):
        items.append(_item("tiktok", v["id"], v["tiktokUrl"], v["desc"], v["stats"]["views"], v["duration"],
                           v["createTime"], v["coverUrl"], v["stats"]["likes"]))
    first = entries[0] if entries else {}
    return {"title": "@" + handle + (f" ({first.get('channel')})" if first.get("channel") else ""),
            "items": items, "source": "yt-dlp"}


def list_videos(url: str, settings: dict, limit: int = 100) -> dict:
    """{title, items:[{platform,id,url,title,views,likes,duration,ts,thumb}], source, kind}."""
    k = kind(url)
    if not k:
        raise ValueError("Đây không phải link kênh / playlist / trang cá nhân.")
    limit = max(1, min(int(limit or 100), MAX_ITEMS))
    if k == "tt_profile":
        res = _tiktok(url, limit)
    elif settings.get("yt_key"):
        try:
            res = _yt_api(url, k, settings["yt_key"], limit)
        except LookupError:
            raise
        except Exception:  # noqa: BLE001 — quota / key trouble: the slower path still works
            res = _yt_flat(url, k, limit)
    else:
        res = _yt_flat(url, k, limit)
    res["kind"] = k
    return res
