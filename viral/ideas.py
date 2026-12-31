"""⭐ Idea notebook: reference videos + notes, Ý tưởng → Đang làm → Đã đăng (same table as TVV)."""
from __future__ import annotations

import time
from pathlib import Path

from viral import db

STATUSES = ["idea", "doing", "done"]
STATUS_LABEL = {"idea": "💡 Ý tưởng", "doing": "🎬 Đang làm", "done": "✅ Đã đăng"}


def all_ideas(q: str = "") -> list[dict]:
    sql = """SELECT i.*, v.url, v.cover_url, v.description, a.handle
             FROM ideas i LEFT JOIN videos v ON v.id=i.video_id LEFT JOIN authors a ON a.id=v.author_id"""
    args: list = []
    if q:
        sql += " WHERE i.title LIKE ? OR i.note LIKE ? OR a.handle LIKE ?"
        args = [f"%{q}%"] * 3
    return [dict(r) for r in db.connect().execute(sql + " ORDER BY i.updated_at DESC", args)]


def saved_video_ids() -> set[str]:
    return {r[0] for r in db.connect().execute("SELECT DISTINCT video_id FROM ideas WHERE video_id IS NOT NULL")}


def for_video(video_id: str) -> list[dict]:
    return [dict(r) for r in db.connect().execute(
        "SELECT * FROM ideas WHERE video_id=? ORDER BY created_at", (video_id,))]


def add(title: str, note: str = "", video_id: str | None = None, source: str = "video", status: str = "idea") -> int:
    ts = db.now_iso()
    con = db.connect()
    i = con.execute("INSERT INTO ideas (video_id, title, note, status, source, created_at, updated_at) "
                    "VALUES (?,?,?,?,?,?,?)",
                    (video_id or None, (title or "").strip() or "(không tiêu đề)", note or "",
                     status if status in STATUSES else "idea", source, ts, ts)).lastrowid
    con.commit()
    return i


def update(idea_id: int, **fields) -> None:
    fields = {k: v for k, v in fields.items() if k in {"title", "note", "status"} and v is not None}
    if fields.get("status") not in (None, *STATUSES):
        fields.pop("status")
    if not fields:
        return
    fields["updated_at"] = db.now_iso()
    con = db.connect()
    con.execute(f"UPDATE ideas SET {', '.join(f'{k}=?' for k in fields)} WHERE id=?", (*fields.values(), int(idea_id)))
    con.commit()


def delete(idea_id: int) -> dict | None:
    """Returns the deleted row, for the trash."""
    con = db.connect()
    r = con.execute("SELECT * FROM ideas WHERE id=?", (int(idea_id),)).fetchone()
    con.execute("DELETE FROM ideas WHERE id=?", (int(idea_id),))
    con.commit()
    return dict(r) if r else None


def put_back(row: dict) -> None:
    con = db.connect()
    con.execute(f"INSERT OR IGNORE INTO ideas ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", tuple(row.values()))
    con.commit()


def toggle_quick(video_id: str) -> bool:
    """☆ on a card: save the video as an idea, or remove the quick-saves (those without a note).
    Returns whether the video is saved afterwards."""
    con = db.connect()
    if video_id in saved_video_ids():
        con.execute("DELETE FROM ideas WHERE video_id=? AND source='video' AND COALESCE(note,'')=''", (video_id,))
        con.commit()
        return video_id in saved_video_ids()  # ideas with notes stay
    r = con.execute("SELECT v.description, a.handle FROM videos v LEFT JOIN authors a ON a.id=v.author_id "
                    "WHERE v.id=?", (video_id,)).fetchone()
    desc = ((r["description"] if r else "") or "").strip()
    title = " ".join(w for w in desc.split() if not w.startswith("#"))[:90] or desc[:90]
    if not title:
        title = f"Video của @{r['handle']}" if r and r["handle"] else f"Video {video_id}"
    add(title, video_id=video_id, source="video")
    return True


def export_markdown(out_dir: Path) -> str:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"y_tuong_{time.strftime('%Y%m%d_%H%M%S')}.md"
    items = all_ideas()
    lines = ["# Sổ ý tưởng", ""]
    for st in STATUSES:
        group = [i for i in items if i["status"] == st]
        lines += [f"## {STATUS_LABEL[st]} ({len(group)})", ""]
        for i in group:
            lines.append(f"### {i['title']}")
            if i.get("url"):
                lines.append(f"- Video tham khảo: {i['url']}" + (f" (@{i['handle']})" if i.get("handle") else ""))
            lines.append(f"- Cập nhật: {i['updated_at']}")
            if (i.get("note") or "").strip():
                lines += ["", i["note"].strip()]
            lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return str(path)
