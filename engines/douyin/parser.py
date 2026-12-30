"""Normalise a Douyin aweme_detail into one dict (ported verbatim from douyin-api)."""
from __future__ import annotations


def _first_url(obj: dict | None) -> str:
    if not obj or not isinstance(obj, dict):
        return ""
    urls = obj.get("url_list") or []
    return urls[0] if urls else ""


def _all_urls(obj: dict | None) -> list[str]:
    if not obj or not isinstance(obj, dict):
        return []
    return [u for u in (obj.get("url_list") or []) if isinstance(u, str) and u]


def parse_aweme_detail(detail: dict, source_engine: str = "Evil0ctal Native ABogus") -> dict:
    """Chuẩn hóa dữ liệu aweme_detail thành cấu trúc rõ ràng cho CLI & Web UI."""
    aweme_id = str(detail.get("aweme_id") or "")
    desc = (detail.get("desc") or "").strip()
    create_time = int(detail.get("create_time") or 0)
    aweme_type = int(detail.get("aweme_type") or 0)

    author_raw = detail.get("author") or {}
    author = {
        "nickname": author_raw.get("nickname") or "Unknown",
        "unique_id": author_raw.get("unique_id") or author_raw.get("short_id") or "",
        "sec_uid": author_raw.get("sec_uid") or "",
        "uid": author_raw.get("uid") or "",
        "signature": author_raw.get("signature") or "",
        "avatar": _first_url(author_raw.get("avatar_thumb"))
        or _first_url(author_raw.get("avatar_larger")),
    }

    stats_raw = detail.get("statistics") or {}
    statistics = {
        "digg_count": int(stats_raw.get("digg_count") or 0),
        "comment_count": int(stats_raw.get("comment_count") or 0),
        "collect_count": int(stats_raw.get("collect_count") or 0),
        "share_count": int(stats_raw.get("share_count") or 0),
        "play_count": int(stats_raw.get("play_count") or 0),
    }

    music_raw = detail.get("music") or {}
    music = {
        "title": music_raw.get("title") or "",
        "author": music_raw.get("author") or "",
        "play_url": _first_url(music_raw.get("play_url")),
        "cover": _first_url(music_raw.get("cover_medium"))
        or _first_url(music_raw.get("cover_thumb")),
    }

    video_raw = detail.get("video") or {}
    play_addr = video_raw.get("play_addr") or {}
    # Đảm bảo URL không watermark (thay playwm -> play nếu xuất hiện)
    video_urls = [u.replace("/playwm/", "/play/") for u in _all_urls(play_addr)]
    primary_video_url = video_urls[0] if video_urls else ""

    cover_url = (
        _first_url(video_raw.get("origin_cover"))
        or _first_url(video_raw.get("cover"))
        or _first_url(video_raw.get("dynamic_cover"))
    )

    # Danh sách các mức chất lượng (bit_rate gears)
    qualities = []
    seen_gears = set()
    for br in video_raw.get("bit_rate") or []:
        if not isinstance(br, dict):
            continue
        pa = br.get("play_addr") or {}
        u_list = [u.replace("/playwm/", "/play/") for u in _all_urls(pa)]
        if not u_list:
            continue
        width = int(pa.get("width") or 0)
        height = int(pa.get("height") or 0)
        data_size = int(pa.get("data_size") or 0)
        fps = int(br.get("FPS") or 30)
        gear_name = br.get("gear_name") or f"{min(width, height)}p"
        is_h265 = bool(br.get("is_h265") or br.get("is_bytevc1"))
        codec = "H.265" if is_h265 else "H.264"
        res_label = f"{min(width, height)}p" if (width and height) else gear_name
        key = f"{res_label}_{codec}_{data_size}"
        if key in seen_gears:
            continue
        seen_gears.add(key)
        qualities.append(
            {
                "gear_name": gear_name,
                "resolution": f"{width}x{height}" if (width and height) else res_label,
                "label": f"{res_label} ({codec}, {fps}fps)",
                "width": width,
                "height": height,
                "fps": fps,
                "codec": codec,
                "bit_rate": int(br.get("bit_rate") or 0),
                "data_size": data_size,
                "url": u_list[0],
                "backup_urls": u_list,
            }
        )

    # Sắp xếp chất lượng từ cao nhất xuống thấp nhất (ưu tiên độ phân giải + dung lượng)
    qualities.sort(
        key=lambda q: (max(q["width"], q["height"]), q["data_size"], q["bit_rate"]),
        reverse=True,
    )

    # Nếu không có bit_rate list nhưng có play_addr
    if not qualities and primary_video_url:
        w = int(play_addr.get("width") or video_raw.get("width") or 0)
        h = int(play_addr.get("height") or video_raw.get("height") or 0)
        sz = int(play_addr.get("data_size") or 0)
        qualities.append(
            {
                "gear_name": "default",
                "resolution": f"{w}x{h}" if (w and h) else "HD",
                "label": f"{min(w, h)}p (Mặc định)" if (w and h) else "HD (Mặc định)",
                "width": w,
                "height": h,
                "fps": 30,
                "codec": "H.264",
                "bit_rate": 0,
                "data_size": sz,
                "url": primary_video_url,
                "backup_urls": video_urls,
            }
        )

    # Kiểm tra bài đăng dạng Album ảnh / Note
    images_raw = detail.get("images") or []
    images = []
    for idx, img in enumerate(images_raw):
        if not isinstance(img, dict):
            continue
        img_url = _first_url(img)
        live_video_url = _first_url((img.get("video") or {}).get("play_addr"))
        if img_url:
            images.append(
                {
                    "index": idx + 1,
                    "url": img_url,
                    "width": int(img.get("width") or 0),
                    "height": int(img.get("height") or 0),
                    "live_video_url": live_video_url,
                }
            )

    is_image_post = bool(images) and (aweme_type in (2, 68, 150) or not primary_video_url)
    best_video = qualities[0] if qualities else None

    return {
        "aweme_id": aweme_id,
        "aweme_type": aweme_type,
        "media_type": "images" if is_image_post else "video",
        "desc": desc,
        "create_time": create_time,
        "duration_ms": int(video_raw.get("duration") or 0),
        "video_uri": str(play_addr.get("uri") or ""),
        "author": author,
        "statistics": statistics,
        "music": music,
        "cover_url": cover_url,
        "video_url": best_video["url"] if best_video else primary_video_url,
        "video_backup_urls": best_video["backup_urls"] if best_video else video_urls,
        "width": int(play_addr.get("width") or video_raw.get("width") or 0),
        "height": int(play_addr.get("height") or video_raw.get("height") or 0),
        "data_size": int(
            (best_video["data_size"] if best_video else 0)
            or play_addr.get("data_size")
            or 0
        ),
        "qualities": qualities,
        "images": images,
        "share_url": f"https://www.douyin.com/video/{aweme_id}",
        "engine": source_engine,
    }


