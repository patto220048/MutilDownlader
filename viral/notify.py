"""Telegram: hot-video alerts, collector health, 8:00 morning digest (ported from TVV notify.py / digest.py).

Settings: tg_token (from @BotFather) and tg_chat (found by setup() after the user presses Start in the bot).
Nothing is sent while either is empty.
"""
from __future__ import annotations

import html
import json
import time
import urllib.parse
from datetime import datetime, timedelta, timezone

from core import http
from core.errors import NetworkError
from viral import db

TZ = timezone(timedelta(hours=7))  # Việt Nam, no DST


class TgError(RuntimeError):
    pass


def _api(token: str, method: str, params: dict) -> dict:
    if not token:
        raise TgError("Chưa có token bot Telegram.")
    try:
        r = http.urllib_request(f"https://api.telegram.org/bot{token}/{method}",
                                data=urllib.parse.urlencode(params).encode(), timeout=30)
    except NetworkError as e:
        return {"ok": False, "description": f"Không kết nối được Telegram: {e}"}
    try:
        return json.loads(r.body or b"{}")
    except ValueError:
        return {"ok": False, "description": f"HTTP {r.status}"}


def send(s: dict, text: str, photo: str | None = None) -> bool:
    token, chat = s.get("tg_token", ""), s.get("tg_chat", "")
    if not token or not chat:
        return False
    if photo:
        r = _api(token, "sendPhoto", {"chat_id": chat, "photo": photo, "caption": text[:1024], "parse_mode": "HTML"})
        if r.get("ok"):
            return True  # else plain text: CDN cover links expire or get refused
    r = _api(token, "sendMessage", {"chat_id": chat, "text": text[:4096], "parse_mode": "HTML",
                                    "disable_web_page_preview": "true"})
    if not r.get("ok"):
        raise TgError(r.get("description") or "Telegram từ chối tin nhắn")
    return True


def setup(token: str) -> dict:
    """Find the chat of the last private message sent to the bot, then send a test message."""
    me = _api(token.strip(), "getMe", {})
    if not me.get("ok"):
        raise TgError(f"Token không hợp lệ: {me.get('description')}")
    bot = me["result"]["username"]
    upd = _api(token.strip(), "getUpdates", {})
    chats = [u["message"]["chat"] for u in upd.get("result", []) if (u.get("message") or {}).get("chat")]
    chats = [c for c in chats if c.get("type") == "private"]
    if not chats:
        raise TgError(f"Chưa thấy tin nhắn nào gửi tới @{bot}. Mở bot trên Telegram, bấm Start (hoặc gửi 1 tin "
                      "bất kỳ), rồi bấm lại nút này.")
    chat = chats[-1]
    s = {"tg_token": token.strip(), "tg_chat": str(chat["id"])}
    send(s, f"👋 Đã kết nối <b>MutilDownlader · Săn viral</b> với @{html.escape(bot)}.\n"
            "Bạn sẽ nhận tin khi có video nóng mới, bản tin 8:00 và khi việc thu thập gặp sự cố.")
    return {"chat": s["tg_chat"], "name": chat.get("first_name") or chat.get("username") or "", "bot": bot}


# ------------------------------------------------------------------ formatting
def fmt(n) -> str:
    n = float(n or 0)
    for unit, d in (("B", 1e9), ("M", 1e6), ("K", 1e3)):
        if abs(n) >= d:
            return f"{n / d:.1f}{unit}"
    return f"{n:.0f}"


def _short(s, n: int) -> str:
    s = " ".join(str(s or "").split())
    return html.escape(s if len(s) <= n else s[: n - 1] + "…")


def _rows(where: str, args: tuple, order: str, limit: int) -> list[dict]:
    q = f"""SELECT s.*, v.url, v.description, v.cover_url, au.handle, au.followers,
                   (SELECT group_concat(DISTINCT niche) FROM video_sources vs WHERE vs.video_id=s.id) AS niches
            FROM scores s JOIN videos v ON v.id=s.id LEFT JOIN authors au ON au.id=v.author_id
            WHERE {where} ORDER BY {order} LIMIT ?"""
    return [dict(r) for r in db.connect().execute(q, (*args, limit))]


def video_message(r: dict) -> str:
    yt = r.get("platform") == "youtube"
    trend = f" · 🚀 tăng tốc ×{min(r['accel'] or 0, 99):.1f}" if r.get("trend") == "up" else ""
    niche = (str(r.get("best_niche") or r.get("niches") or "").split(",")[0]).strip()
    age = (time.time() - (r.get("created_ts") or time.time())) / 3600
    age_s = f"{age:.0f} giờ trước" if age < 48 else f"{age / 24:.0f} ngày trước"
    rank = (f"🗂 Hạng #{r['niche_rank']}/{r['niche_size']} trong ngách {html.escape(str(r['best_niche']))}\n"
            if r.get("niche_rank") and r.get("best_niche") else "")
    return (("▶️ <b>YouTube Shorts</b>\n" if yt else "")
            + f"🔥 <b>{r['score']:.0f}</b> điểm" + (f" · <b>{html.escape(niche)}</b>" if niche else "") + "\n"
            + f"{_short(r.get('description'), 140) or '(không có mô tả)'}\n\n"
            + f"👁 {fmt(r.get('views'))} view · ⚡ {fmt(r.get('velocity'))}/giờ{trend}\n"
            + f"👤 @{html.escape(str(r.get('handle') or '?'))} · {fmt(r.get('followers'))} "
            + f"{'người đăng ký' if yt else 'follower'} · <b>{(r.get('outlier') or 0):.0f}× kênh</b>\n"
            + f"🕒 Đăng {age_s}\n" + rank
            + f'<a href="{html.escape(str(r["url"]))}">▶ Xem trên {"YouTube" if yt else "TikTok"}</a>')


# ------------------------------------------------------------------ hot alerts
def hot_candidates(s: dict) -> list[dict]:
    col = "s.niche_score" if s.get("tg_niche_score") else "s.score"
    where = [f"{col} >= ?", "s.created_ts >= ?", "s.measured = 1",
             "s.id NOT IN (SELECT video_id FROM alerts)"]
    min_score = s.get("tg_min_score")
    args: list = [float(85 if min_score in (None, "") else min_score), time.time() - float(s.get("tg_max_age_h") or 24) * 3600]
    if s.get("tg_accel_only"):
        where.append("s.trend = 'up'")
    if s.get("tg_followed_only"):
        where.append("EXISTS (SELECT 1 FROM video_sources vs JOIN watch w ON w.niche = vs.niche "
                     "WHERE vs.video_id = s.id AND w.enabled = 1)")
    rows = _rows(" AND ".join(where), tuple(args), "s.momentum DESC", int(s.get("tg_max_per_run") or 5))
    if s.get("tg_niche_score"):
        for r in rows:
            r["score"] = r["niche_score"]
    return rows


def send_hot_alerts(s: dict, log=print) -> int:
    if not (s.get("tg_alerts", True) and s.get("tg_token") and s.get("tg_chat")):
        return 0
    con = db.connect()
    n = 0
    for r in hot_candidates(s):
        try:
            send(s, video_message(r), photo=r.get("cover_url"))
        except TgError as e:
            log(f"Telegram lỗi: {e}")
            break
        con.execute("INSERT OR REPLACE INTO alerts VALUES (?,?,?)", (r["id"], db.now_iso(), r["score"]))
        con.commit()
        n += 1
    if n:
        log(f"Telegram: đã báo {n} video nóng")
    return n


# ------------------------------------------------------------------ health (only on a change of state)
def _nstate(key: str, value: str | None = None) -> str | None:
    con = db.connect()
    if value is not None:
        con.execute("INSERT OR REPLACE INTO notify_state VALUES (?,?)", (key, value))
        con.commit()
        return value
    r = con.execute("SELECT value FROM notify_state WHERE key=?", (key,)).fetchone()
    return r["value"] if r else None


def report_health(s: dict, ok: bool, detail: str = "") -> None:
    if not (s.get("tg_token") and s.get("tg_chat")):
        return
    now = "ok" if ok else "down"
    if now == (_nstate("health") or "ok"):
        return
    try:
        if ok:
            send(s, "✅ <b>Thu thập đã hoạt động lại</b>\nMutilDownlader kết nối được TikTok bình thường.")
        else:
            send(s, "⚠️ <b>Thu thập bị dừng</b>\n" + html.escape(detail[:500]) +
                 "\n\nKiểm tra mạng / proxy. App sẽ tự thử lại ở lượt sau và báo khi hoạt động lại.")
    except TgError:
        return  # state unchanged: try again next pass
    _nstate("health", now)


# ------------------------------------------------------------------ morning digest
def build_digest() -> str:
    from viral import trends
    con = db.connect()
    since = db.ts_iso(time.time() - 86400)
    seen_24h = con.execute("SELECT count(*) FROM videos WHERE first_seen >= ?", (since,)).fetchone()[0]
    t48 = time.time() - 48 * 3600
    n_up = con.execute("SELECT count(*) FROM scores WHERE created_ts >= ? AND trend='up'", (t48,)).fetchone()[0]
    lines = [f"📬 <b>Bản tin săn viral · {datetime.now(TZ):%d/%m}</b>",
             f"📊 24 giờ qua: <b>{seen_24h:,}</b> video mới · <b>{n_up}</b> video đang 🚀 tăng tốc"]
    if n_up >= 3:
        top, title = _rows("s.created_ts >= ? AND s.trend='up'", (t48,), "s.momentum DESC", 5), "🚀 <b>Video tăng tốc trong đêm</b>"
    else:
        top, title = _rows("s.created_ts >= ?", (t48,), "s.score DESC", 5), "🔥 <b>Video nóng nhất 48 giờ</b>"
    if top:
        lines.append("\n" + title)
        for i, r in enumerate(top, 1):
            yt = "▶️ " if r["platform"] == "youtube" else ""
            accel = f" · ×{min(r['accel'] or 0, 99):.1f}" if r["trend"] == "up" else ""
            lines.append(f"{i}. {yt}🔥<b>{r['score']:.0f}</b> · @{_short(r['handle'], 20)} · {fmt(r['views'])} view · "
                         f"⚡{fmt(r['velocity'])}/giờ{accel}\n"
                         f'   <a href="{html.escape(str(r["url"]))}">{_short(r["description"], 60) or "xem video"}</a>')
    icons = {"boom": "🔥", "new": "🆕", "up": "📈"}
    for kind, title in (("sound", "🎵 <b>Âm thanh đang lên</b>"), ("tag", "#️⃣ <b>Hashtag đang lên</b>")):
        rising = [t for t in trends.compute(kind) if t["status"] in icons][:3]
        if not rising:
            continue
        lines.append("\n" + title)
        for t in rising:
            if t.get("per_day") is not None:
                speed = f"+{fmt(t['per_day'])} video/ngày ({t['pct_day']:+.0f}%) · {fmt(t['total'])} video"
            else:
                speed = f"{t['recent']} video mới/24h"
            url = (f"https://www.tiktok.com/music/x-{t['key']}" if kind == "sound"
                   else f"https://www.tiktok.com/tag/{urllib.parse.quote(t['key'])}")
            lines.append(f'• {icons[t["status"]]} <a href="{url}">{_short(t["label"], 40)}</a> · {speed}')
    hot = con.execute("""SELECT vs.niche, count(DISTINCT s.id) n FROM scores s JOIN video_sources vs ON vs.video_id=s.id
                         WHERE s.created_ts >= ? AND s.score >= 70 AND vs.niche IS NOT NULL AND vs.niche != ''
                         GROUP BY vs.niche ORDER BY n DESC LIMIT 1""", (time.time() - 86400,)).fetchone()
    if hot:
        lines.append(f"\n🗂 Ngách nóng nhất: <b>{html.escape(hot['niche'])}</b> ({hot['n']} video ≥70 điểm trong 24h)")
    return "\n".join(lines)[:4000]


def maybe_digest(s: dict, log=print, force: bool = False) -> bool:
    """Once a day, in the first pass after 8:00 (Việt Nam time)."""
    if not (s.get("tg_digest", True) and s.get("tg_token") and s.get("tg_chat")) and not force:
        return False
    now = datetime.now(TZ)
    day = now.strftime("%Y-%m-%d")
    if not force and (now.hour < 8 or _nstate("digest_date") == day):
        return False
    try:
        send(s, build_digest())
    except TgError as e:
        log(f"Bản tin Telegram lỗi: {e}")
        return False
    _nstate("digest_date", day)
    log("Telegram: đã gửi bản tin sáng")
    return True


def after_run(s: dict, ok: bool, detail: str, log=print) -> None:
    """Called at the end of every collection pass; never raises."""
    if not (s.get("tg_token") and s.get("tg_chat")):
        return
    try:
        report_health(s, ok, detail)
        send_hot_alerts(s, log)
        maybe_digest(s, log)
    except Exception as e:  # noqa: BLE001 — Telegram must never break a pass
        log(f"Telegram: {type(e).__name__}: {e}")
