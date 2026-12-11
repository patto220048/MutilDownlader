"""🤖 AI analysis: why a video went viral + 3 ideas for a similar video (ported from TVV analyzer.py).

Sent to Claude: ~6 frames cut from the preview copy with the bundled ffmpeg, the video's own subtitles
when it has any (no Whisper: too heavy to bundle), title / hashtags / numbers. Nothing else from the
machine. Runs only when the user presses the button; each run is a paid API call.

Credentials: the key pasted in Settings, else whatever the SDK finds (ANTHROPIC_API_KEY, `ant auth login`).
"""
from __future__ import annotations

import base64
import re
import subprocess

from core import http
from core.errors import DownloadError
from viral import db

# $ per 1M tokens (input, output), only to show an estimate after each analysis
PRICES = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50),
          "claude-opus-5": (5.0, 25.0), "claude-opus-4-8": (5.0, 25.0), "claude-sonnet-5": (2.0, 10.0)}
MODELS = {"claude-opus-5-5": "Claude Opus 5.5 (kỹ nhất)", "claude-sonnet-5-5": "Claude Sonnet 5.5",
          "claude-haiku-5-5": "Claude Haiku 5.5 (rẻ ~40 lần)"}
NO_FALLBACK = {"claude-haiku-5-5"}  # Haiku 5.5 has no server-side refusal fallback

SYSTEM = """Bạn là chuyên gia chiến lược video ngắn (TikTok, YouTube Shorts) cho nhà sáng tạo nội dung Việt Nam.
Nhiệm vụ: giải thích vì sao một video cụ thể đang viral và giúp người dùng làm video tương tự theo cách của riêng họ
(không sao chép nguyên nội dung của người khác).

Chỉ dựa vào bằng chứng được cung cấp: các khung hình (theo thứ tự thời gian), lời thoại / phụ đề, tiêu đề, hashtag, số liệu.
Khi thiếu dữ liệu (ví dụ không có lời thoại), nói rõ phần nào là suy luận. Viết tiếng Việt, ngắn gọn, cụ thể,
dùng Markdown với đúng các mục sau:

## 🎯 Vì sao video này viral
2–3 câu kết luận chính.
## 🪝 Hook (0–3 giây đầu)
Video mở bằng gì, vì sao giữ chân người xem.
## 🎬 Cấu trúc & nhịp
Các đoạn chính theo thời gian, nhịp cắt, chữ trên màn hình.
## 💬 Vì sao người xem tương tác (like / bình luận / chia sẻ / lưu)
## 🏷 Hashtag, âm thanh, lời kêu gọi
## 💡 3 ý tưởng cho bạn
Mỗi ý: **tên ý tưởng**, hook mở đầu (một câu), kịch bản 4–6 cảnh ngắn, câu kết / CTA."""


class NoCredentials(RuntimeError):
    pass


def saved(video_id: str) -> dict | None:
    r = db.connect().execute("SELECT * FROM ai_analyses WHERE video_id=?", (video_id,)).fetchone()
    return dict(r) if r else None


def _video_row(video_id: str) -> dict:
    con = db.connect()
    v = con.execute("""SELECT v.*, au.handle, au.followers, s.views, s.likes, s.comments, s.shares, s.saves,
                              s.score, s.velocity, s.outlier
                       FROM videos v LEFT JOIN authors au ON au.id=v.author_id LEFT JOIN scores s ON s.id=v.id
                       WHERE v.id=?""", (video_id,)).fetchone()
    if not v:
        raise DownloadError("Không có video này trong dữ liệu.")
    out = dict(v)
    out["tags"] = " ".join("#" + r[0] for r in con.execute("SELECT tag FROM video_tags WHERE video_id=?", (video_id,)))
    return out


def frames(path: str, duration_s: float, n: int, ffmpeg: str) -> list[bytes]:
    """n JPEG frames spread over the clip (skipping the very first/last frame)."""
    out = []
    dur = max(duration_s, 1.0)
    for i in range(n):
        t = dur * (i + 0.5) / n
        try:
            r = subprocess.run([ffmpeg, "-v", "error", "-ss", f"{t:.2f}", "-i", path, "-frames:v", "1",
                                "-vf", "scale='min(720,iw)':-2", "-q:v", "4", "-f", "image2pipe", "-vcodec", "mjpeg",
                                "pipe:1"], capture_output=True, timeout=30, creationflags=0x08000000)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if r.returncode == 0 and r.stdout[:2] == b"\xff\xd8":
            out.append(r.stdout)
    return out


def _vtt_text(raw: str) -> str:
    lines, last = [], ""
    for ln in raw.splitlines():
        ln = ln.strip()
        if not ln or ln == "WEBVTT" or "-->" in ln or ln.isdigit() or ln.startswith(("NOTE", "Kind:", "Language:")):
            continue
        ln = re.sub(r"<[^>]+>", "", ln).strip()
        if ln and ln != last:  # auto captions repeat each line while it scrolls
            lines.append(ln)
            last = ln
    return " ".join(lines)


def transcript(url: str, proxy: str = "") -> str:
    """The video's own subtitles (uploaded or automatic), Vietnamese first; '' when it has none."""
    from engines.ytdlp_engine import _yt_dlp
    from viral.media import ytdlp_opts

    yt_dlp = _yt_dlp()
    opts = {**ytdlp_opts(proxy), "skip_download": True}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception:  # noqa: BLE001 — subtitles are optional
        return ""
    for auto, pool in ((False, info.get("subtitles") or {}), (True, info.get("automatic_captions") or {})):
        rank = lambda k: (not k.endswith("-orig"), not k.lower().startswith("vi"), not k.lower().startswith("en"), k)  # noqa: E731
        langs = sorted(pool, key=rank)
        if auto:  # YouTube machine-translates captions into every language: keep the original, vi, en
            langs = [k for k in langs if rank(k)[:3] != (True, True, True)]
        for lang in langs:
            for f in pool[lang]:
                if f.get("ext") == "vtt" and f.get("url"):
                    try:
                        r = http.urllib_request(f["url"], timeout=20)
                    except Exception:  # noqa: BLE001
                        continue
                    if r.status == 200:
                        text = _vtt_text(r.text())
                        if text:
                            return text[:6000]
    return ""


def _facts(v: dict, text: str, n_frames: int) -> str:
    yt = v.get("platform") == "youtube"
    num = lambda x: "–" if x is None else f"{int(x):,}"  # noqa: E731
    return (
        f"Nền tảng: {'YouTube Shorts' if yt else 'TikTok'}\n"
        f"Kênh: @{v.get('handle')} · {num(v.get('followers'))} {'người đăng ký' if yt else 'follower'}\n"
        f"Đăng lúc: {v.get('created_at')} · độ dài {round((v.get('duration_ms') or 0) / 1000)} giây\n"
        f"Lượt xem {num(v.get('views'))} · like {num(v.get('likes'))} · bình luận {num(v.get('comments'))}"
        + ("" if yt else f" · chia sẻ {num(v.get('shares'))} · lưu {num(v.get('saves'))}") + "\n"
        f"Viral Score {v.get('score') or 0:.0f}/100 · {num(v.get('velocity'))} view/giờ · "
        f"{v.get('outlier') or 0:.1f}× view so với follower\n"
        f"Tiêu đề / mô tả: {v.get('description') or '(không có)'}\n"
        f"Hashtag: {v.get('tags') or '(không có)'}\n"
        f"Âm thanh: {v.get('music_title') or '(không rõ)'}\n\n"
        f"Khung hình: {n_frames} ảnh theo thứ tự thời gian ở trên" + (" (chỉ có ảnh bìa)" if n_frames <= 1 else "")
        + ".\n\n"
        f"Lời thoại / phụ đề của video (có thể không đầy đủ):\n{text or '(video không có phụ đề — không có lời thoại)'}"
    )


def _client(s: dict):
    import anthropic

    kw: dict = {"timeout": 300.0}
    if (s.get("ai_key") or "").strip():
        kw["api_key"] = s["ai_key"].strip()
    if http.get_proxy():
        kw["http_client"] = anthropic.DefaultHttpxClient(proxy=http.get_proxy())
    try:
        return anthropic.Anthropic(**kw)
    except anthropic.AnthropicError as e:
        raise NoCredentials("Chưa có key Claude API: dán key trong Cài đặt → Săn viral "
                            "(hoặc đăng nhập bằng `ant auth login`).") from e


def gather(video_id: str, s: dict, log=print, with_frames: bool = True) -> tuple[list, int, str, dict]:
    """Frames (or the cover) as image blocks, the transcript, and the video row."""
    from engines.base import find_ffmpeg
    from viral import media

    v = _video_row(video_id)
    proxy = s.get("proxy", "")
    content: list[dict] = []
    if with_frames:
        log("Đang lấy video…")
        try:
            path = media.fetch_preview(video_id, v["url"], proxy)
        except Exception as e:  # noqa: BLE001 — fall back to the cover image
            log(f"Không tải được video ({e}), dùng ảnh bìa.")
            path = None
        ffmpeg = find_ffmpeg(s.get("ffmpeg_path", ""))
        if path and ffmpeg:
            log("Đang cắt khung hình…")
            for jpg in frames(str(path), (v.get("duration_ms") or 15000) / 1000, int(s.get("ai_frames") or 6), ffmpeg):
                content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                            "data": base64.standard_b64encode(jpg).decode()}})
        if not content and v.get("cover_url"):
            content.append({"type": "image", "source": {"type": "url", "url": v["cover_url"]}})
    n_frames = len(content)
    log("Đang lấy phụ đề…")
    text = transcript(v["url"], proxy)
    return content, n_frames, text, v


def call(client, model: str, system: str, content: list, s: dict, log=print, max_tokens: int = 16000) -> dict:
    """One Claude request; content ends with the text block. Returns text, model, tokens, cost, images_dropped."""
    import anthropic

    log(f"Đang gửi cho Claude ({MODELS.get(model, model)})…")
    req = dict(model=model, max_tokens=max_tokens, system=system,
               output_config={"effort": s.get("ai_effort") or "medium"},
               messages=[{"role": "user", "content": content}])
    if model not in NO_FALLBACK:
        # on a safety decline the API re-runs the request on a suitable model inside the same call
        req.update(betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    dropped = False
    try:
        resp = client.beta.messages.create(**req)
    except anthropic.AuthenticationError as e:
        raise NoCredentials("Key Claude API không hợp lệ hoặc đã hết hạn (Cài đặt → Săn viral).") from e
    except anthropic.PermissionDeniedError as e:
        raise DownloadError(f"Tài khoản Claude không được dùng model này: {e.message}") from e
    except anthropic.BadRequestError as e:
        if not content[0].get("source", {}).get("type") == "url":
            raise DownloadError(f"Claude từ chối yêu cầu: {e.message}") from e
        # an expired cover URL: retry with text only
        req["messages"] = [{"role": "user", "content": [content[-1]]}]
        resp = client.beta.messages.create(**req)
        dropped = True
    except anthropic.RateLimitError as e:
        raise DownloadError("Claude đang giới hạn số lượt gọi, thử lại sau ít phút.") from e
    except anthropic.APIStatusError as e:
        raise DownloadError(f"Lỗi Claude API ({e.status_code}): {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise DownloadError("Không kết nối được Claude API: kiểm tra mạng / proxy.") from e
    except TypeError as e:  # the SDK found no key / token / profile at all
        if "authentication" not in str(e).lower():
            raise
        raise NoCredentials("Chưa có key Claude API: dán key trong Cài đặt → Săn viral "
                            "(hoặc đăng nhập bằng `ant auth login`).") from e
    if resp.stop_reason == "refusal":
        raise DownloadError("Claude từ chối xử lý video này.")
    out = "\n".join(b.text for b in resp.content if b.type == "text").strip()
    if resp.stop_reason == "max_tokens":
        out += "\n\n_(Kết quả bị cắt vì quá dài.)_"
    u = resp.usage
    pin, pout = PRICES.get(resp.model, PRICES.get(model, (4.0, 20.0)))
    in_tok = (u.input_tokens or 0) + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0)
    out_tok = u.output_tokens or 0
    cost = (in_tok * pin + out_tok * pout) / 1e6
    log(f"Xong · {in_tok:,} token vào / {out_tok:,} token ra · ≈ ${cost:.3f}")
    return {"text": out, "model": resp.model, "input_tokens": in_tok, "output_tokens": out_tok,
            "cost_usd": round(cost, 4), "images_dropped": dropped}


def analyze(video_id: str, s: dict, force: bool = False, log=print) -> dict:
    """Run (or return the saved) analysis for one video."""
    if not force and (old := saved(video_id)):
        return old
    client = _client(s)  # fail before spending time on frames
    model = s.get("ai_model") or "claude-opus-5-5"
    content, n_frames, text, v = gather(video_id, s, log)
    content.append({"type": "text", "text": _facts(v, text, n_frames)})
    r = call(client, model, SYSTEM, content, s, log)
    row = {"video_id": video_id, "created_at": db.now_iso(), "model": r["model"], "has_transcript": int(bool(text)),
           "frames": 0 if r["images_dropped"] else n_frames, "transcript": text, "result_md": r["text"],
           "input_tokens": r["input_tokens"], "output_tokens": r["output_tokens"], "cost_usd": r["cost_usd"]}
    con = db.connect()
    con.execute("INSERT OR REPLACE INTO ai_analyses VALUES (:video_id,:created_at,:model,:has_transcript,:frames,"
                ":transcript,:result_md,:input_tokens,:output_tokens,:cost_usd)", row)
    con.commit()
    return row
