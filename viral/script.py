"""Turn a viral video into a ready-to-shoot plan for the user's own channel (GĐ 8).

The channel profile (Settings → "Kênh của tôi") tells Claude the format: length, title style,
hashtags. It can be filled from the channel's public YouTube data (channel_profile). The result is
saved as an idea (source "ai_script") so it lands in the idea notebook.
"""
from __future__ import annotations

import re
import statistics
from collections import Counter

from viral import ai, db, ideas

SYSTEM = """Bạn là biên kịch YouTube Shorts / TikTok cho một kênh Việt Nam. Nhiệm vụ: từ MỘT video đang viral \
(video gốc), lên phương án làm MỘT video mới cho kênh của người dùng, đúng định dạng và giọng của kênh.

Nguyên tắc:
- Bám sát "Hồ sơ kênh": độ dài, kiểu tiêu đề (cách viết hoa, độ dài, mô-típ), giọng kể, hashtag cố định.
- Giữ cái đã làm video gốc viral (khoảnh khắc, mâu thuẫn, cú bất ngờ), nhưng kể theo góc của kênh. \
Luôn thêm phần sáng tạo riêng (lời bình, chữ trên màn hình, cách dựng, câu chốt) để video có giá trị \
mới, không chỉ đăng lại.
- Ngắn gọn, dùng được ngay. Không giải thích lý thuyết. Viết tiếng Việt có dấu.
- Không bịa số liệu về video gốc ngoài dữ kiện được đưa.

Trả lời bằng Markdown, đúng các mục sau:
## Góc kể chuyện
2–3 câu: nhân vật, mâu thuẫn, cú bất ngờ / khoảnh khắc đắt giá, vì sao người xem sẽ xem hết.
## Tiêu đề
Danh sách đánh số 5 tiêu đề theo đúng kiểu của kênh. Tiêu đề hay nhất để đầu tiên.
## Kịch bản
Bảng 3 cột: | Giây | Hình | Chữ trên màn hình / lời bình |, phủ đủ độ dài video. Dòng đầu là câu móc 0–2 giây.
## Mô tả & hashtag
Một khối mô tả đăng kèm, kết thúc bằng hashtag của kênh.
## Làm tiếp
2–3 ý cho phần 2 hoặc video cùng chuỗi."""


def _clean(text: str) -> str:
    """Drop e-mail addresses and links from public channel text before it goes into a prompt or settings."""
    text = re.sub(r"\S+@\S+", "", text or "")
    text = re.sub(r"https?://\S+", "", text)
    return re.sub(r"[ \t]+\n", "\n", text).strip()


def _secs(iso: str) -> int:
    m = re.fullmatch(r"P(?:\d+D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0) if m else 0


def channel_profile(s: dict, channel: str) -> dict:
    """Build the profile text from a channel's public data (YouTube Data API, ~3 quota units)."""
    from viral.youtube import YouTube
    if not s.get("yt_key"):
        raise RuntimeError("Cần YouTube API key (Cài đặt → YouTube) để đọc kênh.")
    m = re.search(r"@([\w.\-]+)", channel or "")
    cid = re.search(r"channel/(UC[\w-]{22})", channel or "")
    if not m and not cid:
        raise RuntimeError("Dán link kênh dạng https://www.youtube.com/@tenkenh")
    yt = YouTube(s["yt_key"])
    q = {"id": cid.group(1)} if cid else {"forHandle": "@" + m.group(1)}
    items = yt._get("channels", 1, part="snippet,statistics,contentDetails", **q).get("items") or []
    if not items:
        raise RuntimeError("Không tìm thấy kênh này trên YouTube.")
    c = items[0]
    sn, st = c["snippet"], c.get("statistics", {})
    up = c["contentDetails"]["relatedPlaylists"]["uploads"]
    pl = yt._get("playlistItems", 1, part="contentDetails", playlistId=up, maxResults=50).get("items") or []
    ids = [i["contentDetails"]["videoId"] for i in pl]
    vids = yt._get("videos", 1, part="snippet,statistics,contentDetails", id=",".join(ids)).get("items") if ids else []
    durs = [_secs(v["contentDetails"].get("duration", "")) for v in vids]
    durs = [d for d in durs if d]
    tags = Counter(t.lower() for v in vids for t in re.findall(r"#[\w\d_]+", v["snippet"].get("description", "")
                                                                + " " + v["snippet"]["title"]))
    common = [t for t, n in tags.most_common(8) if n >= max(2, len(vids) // 3)]
    top = sorted(vids, key=lambda v: -int(v.get("statistics", {}).get("viewCount") or 0))[:10]
    desc = _clean(sn.get("description", "")).split("\n\n")[0][:300]
    sec = int(statistics.median(durs)) if durs else 0
    dot = lambda n: f"{int(n or 0):,}".replace(",", ".")  # noqa: E731
    lines = [f"Kênh: {sn['title']} ({dot(st.get('subscriberCount'))} người đăng ký, {dot(st.get('videoCount'))} video)."]
    if desc:
        lines.append(f"Giới thiệu: {desc}")
    if sec:
        lines.append(f"Độ dài thường gặp: khoảng {sec} giây.")
    if common:
        lines.append("Hashtag luôn dùng: " + " ".join(common))
    if top:
        lines.append("Tiêu đề nhiều view nhất gần đây (để học kiểu đặt tên):")
        lines += [f"- {v['snippet']['title'].split('#')[0].strip()} ({dot(v['statistics'].get('viewCount'))} view)"
                  for v in top]
    return {"profile": "\n".join(lines), "seconds": sec or None, "title": sn["title"]}


def _first_title(md: str) -> str:
    sec = re.search(r"##\s*Tiêu đề\s*\n(.*?)(?:\n##|\Z)", md, re.S)
    for line in (sec.group(1) if sec else md).splitlines():
        m = re.match(r"\s*(?:\d+[.)]|[-*])\s+(.+)", line)
        if m:
            return m.group(1).strip().strip("*\"“”").strip()
    return ""


def _channel_learnings(url: str = "") -> list[str]:
    """Title phrases that did better / worse on the profile's channel (📈 Kênh tôi), if it is tracked."""
    try:
        from viral import mychannel
        chans = mychannel.channels()
        key = lambda u: (u or "").lower().rstrip("/").split("?")[0]  # noqa: E731
        cid = next((c["id"] for c in chans if url and key(c["url"]) == key(url)), None)
        if not cid:
            return []
        m = mychannel.summary(cid)
    except Exception:  # noqa: BLE001 — the script works without it
        return []
    up = [f"“{p['phrase']}” (×{p['lift']})" for p in m.get("top_phrases", [])[:8]]
    down = [f"“{p['phrase']}”" for p in m.get("low_phrases", [])[:5]]
    if not up and not down:
        return []
    out = ["Số liệu thật của kênh (so với các video đăng cùng thời):"]
    if up:
        out.append("Cụm từ trong tiêu đề thường được nhiều view hơn: " + ", ".join(up) + ".")
    if down:
        out.append("Cụm từ thường kém hơn: " + ", ".join(down) + ".")
    return out


def write(video_id: str, s: dict, log=print) -> dict:
    """Write a plan for one video and save it as an idea. Returns the idea row."""
    profile = (s.get("my_channel") or "").strip()
    if not profile:
        raise RuntimeError("Chưa có hồ sơ kênh: Cài đặt → Kênh của tôi.")
    client = ai._client(s)
    model = s.get("script_model") or s.get("ai_model") or "claude-opus-5-5"
    seconds = int(s.get("script_seconds") or 0)
    old = ai.saved(video_id)
    # with a saved analysis the frames are already described: skip them (cheaper, faster)
    content, n_frames, text, v = ai.gather(video_id, s, log, with_frames=not old)
    if old and not text:
        text = old.get("transcript") or ""
    parts = ["# Hồ sơ kênh của tôi", profile]
    if seconds:
        parts.append(f"Độ dài video cần làm: {seconds} giây.")
    parts += _channel_learnings(s.get("my_channel_url") or "")
    facts = ai._facts(v, text, n_frames)
    if old:
        facts = re.sub(r"Khung hình:[^\n]*\n", "Khung hình: không gửi (xem phần phân tích bên dưới).\n", facts)
    parts += ["", "# Video gốc", facts]
    if old:
        parts += ["", "# Phân tích đã có về video gốc", old["result_md"]]
    content.append({"type": "text", "text": "\n".join(parts)})
    r = ai.call(client, model, SYSTEM, content, s, log, max_tokens=8000)
    title = _first_title(r["text"]) or f"Kịch bản từ video {video_id}"
    note = (r["text"] + f"\n\n---\n_Viết bởi {ai.MODELS.get(r['model'], r['model'])} · "
            f"≈ ${r['cost_usd']:.3f} · {db.now_iso()[:10]}_")
    iid = ideas.add(title, note, video_id=video_id, source="ai_script")
    return {"id": iid, "title": title, "note": note, "cost_usd": r["cost_usd"], "model": r["model"]}


def for_video(video_id: str) -> list[dict]:
    return [i for i in ideas.for_video(video_id) if i.get("source") == "ai_script"]
