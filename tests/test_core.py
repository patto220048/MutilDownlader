"""Offline tests: classification, throttle/cooldown, link parsing, quality pick, retry loop."""
import json
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from core.errors import Blocked, NotFound  # noqa: E402
from core.ratelimit import Throttle  # noqa: E402
from engines.base import detect_platform, extract_urls, render_name  # noqa: E402
from engines.douyin import engine as dy  # noqa: E402
from engines.douyin.classify import Outcome, classify_detail  # noqa: E402


# ---------------------------------------------------------------- classify
@pytest.mark.parametrize("status,body,expected", [
    (200, json.dumps({"status_code": 0, "aweme_detail": {"aweme_id": "1"}}).encode(), Outcome.OK),
    (200, b"", Outcome.BLOCKED),                                     # quiet refusal
    (200, b"   ", Outcome.BLOCKED),
    (200, json.dumps({"status_code": 0, "aweme_detail": None}).encode(), Outcome.BLOCKED),
    (200, json.dumps({"status_code": 0, "aweme_detail": None,
                      "filter_detail": {"filter_reason": "status_deleted"}}).encode(), Outcome.NOT_FOUND),
    (200, json.dumps({"status_code": 2053, "aweme_detail": None}).encode(), Outcome.NOT_FOUND),
    (200, b"<html><div id='verify_center'>captcha</div></html>", Outcome.BLOCKED),
    (403, b"", Outcome.BLOCKED),
    (429, b"", Outcome.BLOCKED),
    (404, b"", Outcome.NOT_FOUND),
    (502, b"", Outcome.NETWORK),
])
def test_classify_detail(status, body, expected):
    assert classify_detail(status, body)[0] is expected


def test_video_description_mentioning_captcha_is_ok():
    body = json.dumps({"status_code": 0, "aweme_detail": {"aweme_id": "1", "desc": "captcha challenge"}}).encode()
    assert classify_detail(200, body)[0] is Outcome.OK


# ---------------------------------------------------------------- throttle
def test_throttle_burst_then_spacing():
    t = Throttle(per_minute=600, burst=3, jitter=0)  # 10/s
    waits = []
    t0 = time.monotonic()
    for _ in range(3):
        t.acquire(lambda: False, waits.append)
    assert time.monotonic() - t0 < 2.5  # burst passes without long waits


def test_cooldown_doubles_and_resets():
    t = Throttle(per_minute=60, burst=2, cooldown_base=10, cooldown_max=25)
    assert t.report_blocked() == 10
    assert t.report_blocked() == 20
    assert t.report_blocked() == 25  # capped
    assert t.cooldown_left() > 20
    t.report_ok()
    assert t.streak == 0


def test_acquire_reports_cooldown_wait_and_can_be_cancelled():
    from core.errors import Cancelled

    t = Throttle(per_minute=60, burst=2, cooldown_base=30)
    t.report_blocked()
    msgs = []
    stop = threading.Event()
    threading.Timer(1.2, stop.set).start()
    with pytest.raises(Cancelled):
        t.acquire(stop.is_set, msgs.append)
    assert msgs and msgs[0].startswith("Đang nghỉ")


# ---------------------------------------------------------------- links
def test_extract_urls_from_share_text():
    text = ("7.43 复制打开抖音，看看【作品】 https://v.douyin.com/iABCdef/ 看看 "
            "https://youtu.be/jNQXAC9IVRw, và 7706914352277121266")
    assert extract_urls(text) == ["https://v.douyin.com/iABCdef/", "https://youtu.be/jNQXAC9IVRw",
                                  "7706914352277121266"]


@pytest.mark.parametrize("url,platform", [
    ("https://www.douyin.com/video/7706914352277121266", "douyin"),
    ("https://v.douyin.com/abc/", "douyin"),
    ("7706914352277121266", "douyin"),
    ("https://www.tiktok.com/@a/video/1", "tiktok"),
    ("https://vt.tiktok.com/ZS/", "tiktok"),
    ("https://youtu.be/x", "youtube"),
    ("https://www.instagram.com/reel/x/", "instagram"),
    ("https://x.com/a/status/1", "x"),
    ("https://example.com/v.mp4", "other"),
])
def test_detect_platform(url, platform):
    assert detect_platform(url) == platform


def test_render_name_sanitizes():
    n = render_name("{author} - {title} [{id}]", platform="douyin", author='a/b', title='x:y*z?\n', media_id="1")
    assert n == "a b - x y z [1]"


# ---------------------------------------------------------------- quality pick
Q = [
    {"width": 1080, "height": 1920, "codec": "H.265", "data_size": 5, "bit_rate": 1, "label": "a"},
    {"width": 1080, "height": 1920, "codec": "H.264", "data_size": 9, "bit_rate": 1, "label": "b"},
    {"width": 720, "height": 1280, "codec": "H.264", "data_size": 4, "bit_rate": 1, "label": "c"},
]


def test_pick_quality():
    assert dy._pick_quality(Q, "best", True)["label"] == "b"
    assert dy._pick_quality(Q, "720", True)["label"] == "c"
    assert dy._pick_quality(Q[:1], "best", True)["label"] == "a"


# ---------------------------------------------------------------- retry loop
class _Ctx:
    def __init__(self):
        self.settings = {"douyin_per_minute": 600, "douyin_cookie": ""}
        self.notes = []

    def cancelled(self):
        return False

    def status(self, text):
        self.notes.append(text)


def test_blocked_then_recovers(monkeypatch):
    calls = {"n": 0}

    def fake(aweme_id, cookie, force_new_tokens=False):
        calls["n"] += 1
        if calls["n"] < 3:
            raise Blocked("empty")
        assert force_new_tokens  # retries mint a fresh guest identity
        return {"aweme_id": aweme_id}, "test"

    monkeypatch.setattr(dy, "fetch_detail", fake)
    monkeypatch.setattr(dy, "throttle", Throttle(per_minute=600, burst=5, cooldown_base=0.2))
    detail, _ = dy._fetch_with_backoff("1", _Ctx())
    assert detail["aweme_id"] == "1" and calls["n"] == 3
    assert dy.throttle.streak == 0


def test_not_found_is_not_retried(monkeypatch):
    calls = {"n": 0}

    def fake(*a, **k):
        calls["n"] += 1
        raise NotFound("gone")

    monkeypatch.setattr(dy, "fetch_detail", fake)
    monkeypatch.setattr(dy, "throttle", Throttle(per_minute=600, burst=5))
    with pytest.raises(NotFound):
        dy._fetch_with_backoff("1", _Ctx())
    assert calls["n"] == 1 and dy.throttle.streak == 0


def test_gives_up_after_max_blocks(monkeypatch):
    monkeypatch.setattr(dy, "fetch_detail", lambda *a, **k: (_ for _ in ()).throw(Blocked("x")))
    monkeypatch.setattr(dy, "throttle", Throttle(per_minute=600, burst=5, cooldown_base=0.05))
    with pytest.raises(Blocked):
        dy._fetch_with_backoff("1", _Ctx())
    assert dy.throttle.streak == dy.MAX_BLOCKS


# ---------------- viral TikTok search (offline parts)
def test_hashtag_candidates_vietnamese():
    from engines.tiktok_search import hashtag_candidates
    assert hashtag_candidates("decor phòng trọ")[0] == "decorphongtro"
    assert hashtag_candidates("#Mẹo Vặt")[0] == "meovat"
    assert "giadung" in hashtag_candidates("gia dụng thông minh")


def test_from_api_normalises_and_er():
    from engines.tiktok_search import _from_api
    v = _from_api([{"id": "1", "desc": "hi #a", "createTime": 5,
                    "stats": {"playCount": 1000, "diggCount": 80, "commentCount": 5, "shareCount": 10, "collectCount": 5},
                    "author": {"uniqueId": "u"}, "textExtra": [{"hashtagName": "a"}, {"hashtagName": "a"}],
                    "video": {"cover": "c"}}, {"bad": 1}], "#a")
    assert len(v) == 1 and v[0]["stats"]["engagementRate"] == 10.0
    assert v[0]["tags"] == ["a"] and v[0]["tiktokUrl"] == "https://www.tiktok.com/@u/video/1"


def test_tiktok_signer_vendored():
    from vendor.dtk_signing import tiktok_sign
    q, _ = tiktok_sign.sign([("aid", "1988"), ("browser_version", "5.0 (Windows)")], "UA")
    assert "browser_version=5.0%20(Windows)" in q and "X-Bogus=" in q


# ---------------- săn viral (GĐ 7a)
import pytest as _pytest


@_pytest.fixture
def vdb(tmp_path):
    from viral import db
    db.set_path(tmp_path / "viral.db")
    yield db
    db.set_path(None)


def test_pct_rank_matches_pandas_average_ties():
    from viral.scoring import pct_rank
    assert pct_rank([10, 20, 20, None, 5]) == [0.5, 0.875, 0.875, None, 0.25]


def _item(vid, views, created, followers=1000, tag="abc"):
    return {"id": vid, "desc": f"v{vid} #{tag}", "createTime": created,
            "author": {"id": "a" + vid, "uniqueId": "u" + vid}, "authorStats": {"followerCount": followers},
            "stats": {"playCount": views, "diggCount": views // 10, "commentCount": 1, "shareCount": 1,
                      "collectCount": 1},
            "video": {"duration": 15, "cover": "c"}, "music": {"id": 9, "title": "m"},
            "textExtra": [{"hashtagName": tag}, {"hashtagName": "fyp"}]}


def test_scoring_velocity_trend_and_niche(vdb):
    from viral import scoring
    con = vdb.connect()
    now = 1_800_000_000
    created = now - 10 * 3600
    # video 1 accelerates: +1000 view/h, then +5000 view/h; video 2 stalls
    for k, (v1, v2) in enumerate([(1000, 50000), (11000, 52000), (61000, 53000)]):
        ts = vdb.ts_iso(now - (2 - k) * 10 * 3600 / 2)
        vdb.save_web_item(con, _item("1", v1, created), "abc", "N1", ts)
        vdb.save_web_item(con, _item("2", v2, created), "abc", "N1", ts)
    con.commit()
    rows = {r["id"]: r for r in scoring.compute(now)}
    assert rows["1"]["measured"] and rows["1"]["trend"] == "up"
    assert rows["2"]["trend"] == "down"
    assert rows["1"]["score"] > rows["2"]["score"]
    assert rows["1"]["best_niche"] == "N1" and rows["1"]["niche_rank"] == 1 and rows["1"]["niche_size"] == 2
    assert scoring.refresh(now) == 2


def test_save_web_item_and_related_tags(vdb):
    from viral import collect
    con = vdb.connect()
    for i in range(3):
        vdb.save_web_item(con, _item(str(i), 100, 1_700_000_000, tag="rubikcube"), "rubik", "rubik", "2026-12-01T00:00:00Z")
    con.commit()
    v = con.execute("SELECT url, duration_ms, created_at FROM videos WHERE id='0'").fetchone()
    assert v["url"] == "https://www.tiktok.com/@u0/video/0" and v["duration_ms"] == 15000
    assert collect.related_tags(con, {"0", "1", "2"}, {"rubik"}) == [("rubikcube", 3)]  # 'fyp' is generic


def test_db_lock_is_exclusive(vdb):
    assert vdb.try_lock("x") and not vdb.try_lock("x")
    vdb.unlock("x")
    assert vdb.try_lock("x")


def test_import_tvv_is_idempotent(vdb, tmp_path):
    import sqlite3
    from viral import importer
    root = tmp_path / "tvv"
    (root / "data").mkdir(parents=True)
    old = sqlite3.connect(root / "data" / "tiktok.db")
    old.executescript(vdb.SCHEMA)
    old.execute("INSERT INTO videos (id, created_at, platform) VALUES ('7', '2026-12-01T00:00:00Z', 'tiktok')")
    old.execute("INSERT INTO snapshots VALUES ('7', '2026-12-01T01:00:00Z', 5, 1, 0, 0, 0)")
    old.execute("INSERT INTO runs (started_at) VALUES ('2026-12-01T01:00:00Z')")
    old.commit()
    old.close()
    (root / "config.yaml").write_text("hashtags:\n  - { name: a, niche: Ẩm thực }  # x\ncollect:\n  pages: 3\n",
                                      encoding="utf-8")
    (root / "watchlist.yaml").write_text("hashtags:\n- name: rubik\n  niche: rubik\n", encoding="utf-8")
    first = importer.import_tvv(root / "data" / "tiktok.db")
    again = importer.import_tvv(root / "data" / "tiktok.db")
    assert first["videos"] == 1 and first["snapshots"] == 1 and first["runs"] == 1 and first["watch"] == 2
    assert all(v == 0 for v in again.values())
    assert {r["tag"]: r["niche"] for r in vdb.connect().execute("SELECT * FROM watch")} == {"a": "Ẩm thực", "rubik": "rubik"}


# ---------------- săn viral (GĐ 7b)
def test_trends_local_status_and_global_override(vdb):
    from viral import scoring, trends
    con = vdb.connect()
    now = 1_800_000_000
    ts = vdb.ts_iso(now - 600)
    # 4 videos posted today with tag 'newtag' (6 would already be 'boom': that rule comes first)
    for i in range(4):
        it = _item(str(100 + i), 1000, now - 3600, tag="newtag")
        it["author"]["uniqueId"] = f"c{i}"
        vdb.save_web_item(con, it, "x", "N", ts)
    for i in range(2):
        vdb.save_web_item(con, _item(str(200 + i), 1000, now - 3 * 86400, tag="oldtag"), "x", "N", ts)
    con.commit()
    scoring.refresh(now)
    tags = {r["key"]: r for r in trends.compute("tag", now=now)}
    assert tags["newtag"]["status"] == "new" and tags["newtag"]["recent"] == 4
    assert tags["newtag"]["daily"][-1] == 4 and len(tags["newtag"]["daily"]) == 7
    assert tags["oldtag"]["daily"][-4] == 2 and tags["oldtag"]["status"] == "flat"
    assert "fyp" not in tags  # generic tags are ignored
    # TikTok-wide counts 2 h apart take over the status: +1000 videos in 2 h on 10 000 = boom
    con.execute("INSERT INTO item_snapshots VALUES ('tag','newtag',?,10000,NULL,'#newtag')", (vdb.ts_iso(now - 7800),))
    con.execute("INSERT INTO item_snapshots VALUES ('tag','newtag',?,11000,NULL,'#newtag')", (vdb.ts_iso(now - 600),))
    con.commit()
    import time as _t
    real = _t.time
    _t.time = lambda: now  # global_growth's window is relative to the clock
    try:
        g = {r["key"]: r for r in trends.compute("tag", now=now)}["newtag"]
    finally:
        _t.time = real
    assert g["per_day"] == 12000 and g["status"] == "boom" and g["total"] == 11000


def test_ideas_quick_toggle_keeps_noted_ideas_and_exports(vdb, tmp_path):
    from viral import ideas
    con = vdb.connect()
    vdb.save_web_item(con, _item("5", 10, 1_700_000_000, tag="only"), None, None, "2026-12-01T00:00:00Z")
    con.execute("UPDATE videos SET description='#only #tags' WHERE id='5'")
    con.commit()
    assert ideas.toggle_quick("5") is True
    assert ideas.for_video("5")[0]["title"] == "#only #tags"  # nothing but hashtags: keep them
    ideas.add("Có ghi chú", "hook 3s", "5")
    assert ideas.toggle_quick("5") is True  # quick-save removed, the noted idea stays
    assert [i["title"] for i in ideas.for_video("5")] == ["Có ghi chú"]
    i = ideas.for_video("5")[0]["id"]
    ideas.update(i, status="doing", title="Sửa")
    ideas.update(i, status="bogus")  # ignored
    assert ideas.for_video("5")[0]["status"] == "doing"
    md = ideas.export_markdown(tmp_path)
    text = open(md, encoding="utf-8").read()
    assert "## 🎬 Đang làm (1)" in text and "### Sửa" in text and "hook 3s" in text


def test_comments_need_cookie_and_preview_rejects_bad_id():
    from core.errors import NeedLogin
    from viral import media
    with _pytest.raises(NeedLogin):
        media.comments("123", cookie="")
    with _pytest.raises(ValueError):
        media.fetch_preview("../../etc", "https://x")


# ---------------- săn viral (GĐ 7c)
def _yt_item(vid, views, published="2026-12-10T00:00:00Z", dur="PT45S"):
    return {"id": vid, "snippet": {"channelId": "UC1", "channelTitle": "Kênh A", "title": f"Clip {vid} #rubik",
                                   "description": "", "publishedAt": published, "tags": ["Cube Tips"],
                                   "thumbnails": {"high": {"url": "https://i.ytimg.com/x.jpg"}}},
            "statistics": {"viewCount": str(views), "likeCount": "10", "commentCount": "2"},
            "contentDetails": {"duration": dur}}


def test_youtube_store_parse_and_quota(vdb):
    from viral import youtube
    assert youtube.iso_duration_ms("PT1M5S") == 65000 and youtube.iso_duration_ms("P0D") == 0
    assert youtube.is_short(_yt_item("a", 1)) and not youtube.is_short(_yt_item("b", 1, dur="PT4M"))
    con = vdb.connect()
    chan = {"snippet": {"customUrl": "@kenha"}, "statistics": {"subscriberCount": "5000"}}
    youtube.save_youtube(con, _yt_item("abcdefghijk", 900), chan, "yt:rubik", "rubik", "2026-12-10T01:00:00Z")
    youtube.save_youtube(con, _yt_item("abcdefghijk", 1500), None, None, None, "2026-12-10T02:00:00Z")
    con.commit()
    v = con.execute("SELECT platform, url FROM videos").fetchone()
    a = con.execute("SELECT handle, followers FROM authors").fetchone()
    assert tuple(v) == ("youtube", "https://www.youtube.com/shorts/abcdefghijk")
    assert tuple(a) == ("kenha", 5000)  # a stats refresh (no channel) keeps the @handle
    assert {r[0] for r in con.execute("SELECT tag FROM video_tags")} == {"rubik", "cubetips"}
    assert con.execute("SELECT count(*) FROM snapshots").fetchone()[0] == 2
    assert youtube.parse_keywords("# note\nreview đồ ăn | Ẩm thực\nskincare\n\n") == [
        {"query": "review đồ ăn", "niche": "Ẩm thực"}, {"query": "skincare", "niche": "skincare"}]
    youtube._spend(100)
    youtube._spend(1)
    assert youtube.quota_used() == 101
    con.execute("UPDATE yt_quota SET units=8450")
    con.commit()
    assert not youtube.YouTube("k").can_search()  # keeps the last 1,500 units for refreshes


def test_telegram_alerts_once_health_on_change_and_digest_once_a_day(vdb, monkeypatch):
    from viral import notify, scoring
    con = vdb.connect()
    now = time.time()
    for i, ts in enumerate((now - 7200, now - 600)):  # two snapshots -> velocity measured
        for k in range(12):
            it = _item(str(500 + k), 1000 * (k + 1) * (i + 1) ** 3, now - 5 * 3600, tag="rubik")
            it["author"]["uniqueId"] = f"c{k}"
            vdb.save_web_item(con, it, "rubik", "rubik", vdb.ts_iso(ts))
    con.commit()
    scoring.refresh()
    sent = []
    monkeypatch.setattr(notify, "send", lambda s, text, photo=None: sent.append(text) or True)
    s = {"tg_token": "t", "tg_chat": "1", "tg_min_score": 0, "tg_max_age_h": 24, "tg_max_per_run": 3}
    assert notify.send_hot_alerts(s, log=lambda *_: None) == 3
    assert notify.send_hot_alerts(s, log=lambda *_: None) == 3  # the next 3, never the same video twice
    assert len({t for t in sent}) == 6 and con.execute("SELECT count(*) FROM alerts").fetchone()[0] == 6
    assert notify.hot_candidates({**s, "tg_followed_only": True}) == []  # niche 'rubik' is not followed
    sent.clear()
    notify.report_health(s, True)
    notify.report_health(s, False, "bị chặn")
    notify.report_health(s, False, "bị chặn")
    notify.report_health(s, True)
    assert [t.split()[0] for t in sent] == ["⚠️", "✅"]
    sent.clear()

    class _DT:
        @staticmethod
        def now(tz=None):
            from datetime import datetime
            return datetime(2026, 12, 11, 9, 0, tzinfo=tz)
    monkeypatch.setattr(notify, "datetime", _DT)
    assert notify.maybe_digest(s, log=lambda *_: None) is True
    assert notify.maybe_digest(s, log=lambda *_: None) is False  # once a day
    assert sent[0].startswith("📬") and "11/12" in sent[0]


def test_ai_analyze_request_shape_and_saved_row(vdb, monkeypatch):
    from types import SimpleNamespace as NS
    from viral import ai, media
    con = vdb.connect()
    vdb.save_web_item(con, _item("777777", 5000, 1_700_000_000, tag="rubik"), "rubik", "rubik", "2026-12-01T00:00:00Z")
    con.commit()
    reqs = []

    def create(**kw):
        reqs.append(kw)
        return NS(stop_reason="end_turn", model=kw["model"], content=[NS(type="thinking"), NS(type="text", text="## 🎯 Vì sao")],
                  usage=NS(input_tokens=1000, output_tokens=500, cache_read_input_tokens=0, cache_creation_input_tokens=0))
    monkeypatch.setattr(ai, "_client", lambda s: NS(beta=NS(messages=NS(create=create))))
    monkeypatch.setattr(media, "fetch_preview", lambda *a, **k: (_ for _ in ()).throw(OSError("offline")))
    monkeypatch.setattr(ai, "transcript", lambda url, proxy="": "xin chào")
    row = ai.analyze("777777", {"ai_model": "claude-opus-5-5", "ai_effort": "low"}, log=lambda *_: None)
    r = reqs[0]
    assert r["fallbacks"] == "default" and r["betas"] == ["server-side-fallback-2026-07-01"]
    assert r["output_config"] == {"effort": "low"} and "thinking" not in r and "temperature" not in r
    text = r["messages"][0]["content"][-1]["text"]
    assert "xin chào" in text and "#rubik" in text
    assert row["cost_usd"] == round((1000 * 4 + 500 * 20) / 1e6, 4) and row["has_transcript"] == 1
    assert ai.analyze("777777", {}, log=lambda *_: None)["result_md"] == "## 🎯 Vì sao"  # saved: no 2nd call
    assert len(reqs) == 1
    ai.analyze("777777", {"ai_model": "claude-haiku-5-5"}, force=True, log=lambda *_: None)
    assert "fallbacks" not in reqs[1]  # Haiku 5.5 has no server-side fallback
    assert ai._vtt_text("WEBVTT\n\n1\n00:00.000 --> 00:01.000\n<c>xin</c> chào\n\n00:01.000 --> 00:02.000\nxin chào\nbạn") == "xin chào bạn"


def test_env_file_fills_empty_settings_only(tmp_path, monkeypatch):
    from core import store as st
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    p = st.ensure_env()
    assert "TELEGRAM_BOT_TOKEN=" in p.read_text(encoding="utf-8")
    p.write_text('# c\nTELEGRAM_BOT_TOKEN = "123:abc"\nYOUTUBE_API_KEY=AIzaX\nANTHROPIC_API_KEY=\n', encoding="utf-8")
    s = st.Store(tmp_path / "d.db")
    got = s.settings()
    assert got["tg_token"] == "123:abc" and got["yt_key"] == "AIzaX" and got["ai_key"] == ""
    assert sorted(got["_env"]) == ["tg_token", "yt_key"]
    s.save_settings({**got, "tg_token": ""})  # Settings saves the empty field, never the .env value
    assert s.settings()["tg_token"] == "123:abc"
    s.save_settings({"yt_key": "typed"})  # a value typed in Settings wins
    assert s.settings()["yt_key"] == "typed" and "yt_key" not in s.settings()["_env"]


def test_scoring_skips_snapshot_without_views(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from viral import db, scoring
    con = db.connect()
    con.execute("INSERT INTO videos(id, platform, created_at) VALUES('v1','tiktok','2026-12-10T00:00:00Z')")
    for at, v in [("2026-12-10T06:00:00Z", 100), ("2026-12-10T12:00:00Z", 500),
                  ("2026-12-10T18:00:00Z", 2000), ("2026-12-11T00:00:00Z", None)]:
        con.execute("INSERT INTO snapshots(video_id, captured_at, views) VALUES('v1',?,?)", (at, v))
    con.commit()
    rows = scoring.compute(db.iso_ts("2026-12-11T01:00:00Z"))
    assert rows and rows[0]["views"] == 2000


def test_backtest_scores_the_past_only(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from viral import db, backtest, scoring
    con = db.connect()
    t0 = db.iso_ts("2026-12-01T00:00:00Z")
    H = 3600
    for i in range(30):  # video i grows at i*100 view/h; the fast ones keep growing fast
        vid = f"bt{i}"
        con.execute("INSERT INTO videos(id, platform, created_at) VALUES(?,?,?)", (vid, "tiktok", db.ts_iso(t0)))
        for h in (6, 18, 30, 84):
            con.execute("INSERT INTO snapshots(video_id, captured_at, views) VALUES(?,?,?)",
                        (vid, db.ts_iso(t0 + h * H), i * 100 * h))
    con.commit()
    # as_of ignores later snapshots
    past = {r["id"]: r for r in scoring.compute(t0 + 31 * H, as_of=True)}
    assert past["bt5"]["views"] == 5 * 100 * 30
    res = backtest.run()
    d = res["platforms"]["tiktok"]
    assert d["n"] >= 30
    vel = next(f for f in d["features"] if f["key"] == "velocity")
    assert vel["rho"] > 0.9
    assert backtest.cached()["n"] == res["n"]


def test_backtest_youtube_uses_its_own_24h_horizon(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from viral import db, backtest
    db.set_path(tmp_path / "viral.db")  # own DB: earlier tests leave TikTok rows in the shared connection
    con = db.connect()
    t0 = db.iso_ts("2026-12-01T00:00:00Z")
    H = 3600
    for i in range(30):  # only ~1.5 days of YouTube data: TikTok's 48 h rule would give nothing
        vid = f"yt{i}"
        con.execute("INSERT INTO videos(id, platform, created_at) VALUES(?,?,?)", (vid, "youtube", db.ts_iso(t0)))
        for h in (2, 4, 8, 14, 20, 26, 32, 38):
            con.execute("INSERT INTO snapshots(video_id, captured_at, views) VALUES(?,?,?)",
                        (vid, db.ts_iso(t0 + h * H), i * 100 * h))
    con.commit()
    res = backtest.run()
    d = res["platforms"]["youtube"]
    assert d["out_h"] == 24 and d["n"] == 30
    assert "tiktok" not in res["platforms"]
    assert next(f for f in d["features"] if f["key"] == "velocity")["rho"] > 0.9
    db.set_path(None)


def test_score_formula_2_moves_old_default_threshold(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from core import store as st
    s = st.Store(tmp_path / "a.db")
    s._exec("INSERT OR REPLACE INTO settings VALUES ('tg_min_score', '85')")  # saved under formula 1
    assert s.settings()["tg_min_score"] == 96
    s.save_settings({"tg_min_score": 85})  # chosen again under formula 2: kept
    assert s.settings()["tg_min_score"] == 85
    s2 = st.Store(tmp_path / "b.db")
    s2._exec("INSERT OR REPLACE INTO settings VALUES ('tg_min_score', '90')")  # a custom value is kept
    assert s2.settings()["tg_min_score"] == 90


def test_script_uses_profile_and_saved_analysis_and_saves_idea(vdb, monkeypatch):
    from types import SimpleNamespace as NS
    from viral import ai, media, script
    con = vdb.connect()
    vdb.save_web_item(con, _item("888888", 5000, 1_700_000_000, tag="rubik"), "rubik", "rubik", "2026-12-01T00:00:00Z")
    con.execute("INSERT INTO ai_analyses VALUES ('888888','2026-12-01','m',1,6,'lời gốc','## 🎯 Vì sao viral\nbẻ góc',1,1,0.01)")
    con.commit()
    reqs = []
    md = "## Góc kể chuyện\nx\n## Tiêu đề\n1. **Gài Bẫy Rubik Và Cái Kết**\n2. Khác\n## Kịch bản\n| Giây | Hình | Chữ |\n|---|---|---|\n| 0–2 | a | b |"

    def create(**kw):
        reqs.append(kw)
        return NS(stop_reason="end_turn", model=kw["model"], content=[NS(type="text", text=md)],
                  usage=NS(input_tokens=2000, output_tokens=800, cache_read_input_tokens=0, cache_creation_input_tokens=0))
    monkeypatch.setattr(ai, "_client", lambda s: NS(beta=NS(messages=NS(create=create))))
    monkeypatch.setattr(media, "fetch_preview", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no frames needed")))
    monkeypatch.setattr(ai, "transcript", lambda url, proxy="": "")
    import pytest
    with pytest.raises(RuntimeError):
        script.write("888888", {"my_channel": ""}, log=lambda *_: None)
    s = {"my_channel": "Kênh Rubik 16 giây, hashtag #phatdochoi", "script_model": "claude-haiku-5-5", "script_seconds": 16}
    r = script.write("888888", s, log=lambda *_: None)
    req = reqs[0]
    assert req["model"] == "claude-haiku-5-5" and "fallbacks" not in req
    text = req["messages"][0]["content"][-1]["text"]
    assert "#phatdochoi" in text and "16 giây" in text and "bẻ góc" in text and "lời gốc" in text
    assert len(req["messages"][0]["content"]) == 1  # analysis saved: no images sent
    assert r["title"] == "Gài Bẫy Rubik Và Cái Kết"
    got = script.for_video("888888")
    assert len(got) == 1 and got[0]["title"] == r["title"] and "| 0–2 |" in got[0]["note"]
    assert script._clean("mail a@b.com xem https://x.y ok") == "mail  xem  ok"
    assert script._secs("PT1M5S") == 65 and script._secs("PT16S") == 16


def test_listing_kinds_and_downloaded_flag(tmp_path, monkeypatch):
    from engines import listing
    from core import store as st
    assert listing.kind("https://www.youtube.com/@phatdochoi") == "yt_channel"
    assert listing.kind("https://www.youtube.com/@phatdochoi/shorts") == "yt_channel"
    assert listing.kind("https://www.youtube.com/channel/UCabcdefghijklmnopqrstuv") == "yt_channel"
    assert listing.kind("https://youtube.com/playlist?list=PL123") == "yt_playlist"
    assert listing.kind("https://www.youtube.com/watch?v=abcdefghijk&list=PL1") is None  # one video
    assert listing.kind("https://www.youtube.com/shorts/abcdefghijk") is None
    assert listing.kind("https://www.tiktok.com/@rubik.vn") == "tt_profile"
    assert listing.kind("https://www.tiktok.com/@rubik.vn/video/123") is None
    assert listing._ts("2026-12-01T00:00:00Z") == 1796083200
    s = st.Store(tmp_path / "h.db")
    s.add_history("youtube", "aaa", "u", "t", "", [])
    assert s.downloaded_ids("youtube", ["aaa", "bbb"]) == {"aaa"} and s.downloaded_ids("tiktok", ["aaa"]) == set()


def test_mychannel_views_at_and_neighbour_comparison(vdb):
    from viral import mychannel as mc
    H = 3600
    pub = 1_000_000.0
    assert mc.views_at(pub, [(pub + 12 * H, 1200), (pub + 36 * H, 3600)], 24) == 2400
    assert mc.views_at(pub, [(pub + 20 * H, 2000)], 24) is None            # nothing after 24 h yet
    assert mc.views_at(pub, [(pub + 26 * H, 2600)], 24) == 2400            # from publish (0) to 26 h
    assert mc.views_at(pub, [(pub + 80 * H, 8000)], 24) is None            # too far apart to say
    con = vdb.connect()
    now = __import__("time").time()
    # a growing channel: views double every 5 videos; titles with "cái kết" do 3x their neighbours
    for i in range(30):
        base = 1000 * 2 ** (i / 5)
        title = f"Video {i} Và Cái Kết" if i % 6 == 0 else f"Video {i} thường ngày"
        con.execute("INSERT INTO my_videos VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (f"m{i}", "UCx", title, now - (40 - i) * 86400, 16, "", int(base * (3 if i % 6 == 0 else 1)), 0, 0, now))
    con.commit()
    r = mc.summary("UCx")
    assert r["tracked"] == 30 and r["settled"] == 30
    top = {p["phrase"]: p for p in r["top_phrases"]}
    assert "và cái kết" in top and top["và cái kết"]["lift"] > 2
    assert "thường ngày" not in top  # common to the rest: about the channel level, not a lift


def test_mychannel_overview_and_remove(vdb):
    from viral import mychannel as mc
    import time as _t
    con = vdb.connect()
    now = _t.time()
    con.execute("INSERT INTO my_channels (id, url, title, uploads, added_ts, synced_ts) VALUES ('UCa','u','A','UUa',?,0)", (now,))
    con.execute("INSERT INTO my_channels (id, url, title, uploads, added_ts, synced_ts) VALUES ('UCb','u2','B','UUb',?,0)", (now + 1,))
    for i in range(5):
        con.execute("INSERT INTO my_videos VALUES (?,?,?,?,?,?,?,?,?,?)", (f"oa{i}", "UCa", "t", now - i * 86400, 10, "", 100 * (i + 1), 0, 0, now))
        con.execute("INSERT INTO my_snaps VALUES (?,?,?,?,?)", (f"oa{i}", now, 100, 0, 0))
    con.commit()
    ov = {o["id"]: o for o in mc.overview()}
    assert ov["UCa"]["tracked"] == 5 and ov["UCa"]["best"]["id"] == "oa4" and ov["UCb"]["tracked"] == 0
    mc.remove("UCa")
    assert [c["id"] for c in mc.channels()] == ["UCb"]
    assert not con.execute("SELECT 1 FROM my_snaps WHERE video_id LIKE 'oa%'").fetchone()


def test_suggest_keywords_match_and_used(vdb):
    import time as _t
    from viral import suggest
    assert suggest._flat("Thần Đồng") == suggest._flat("#thandong") == "thandong"
    con = vdb.connect()
    now = _t.time()
    con.execute("INSERT INTO my_channels (id, url, title, uploads, added_ts, synced_ts) VALUES ('UCs','u','S','UUs',?,0)", (now,))
    titles = ["Thần đồng giải rubik siêu nhanh", "Cậu bé thần đồng rubik", "Tuyển thủ rubik thi đấu",
              "Thần đồng toán học", "Rubik và cái kết", "Rubik 3x3 trong 5 giây"]
    for i, t in enumerate(titles):
        con.execute("INSERT INTO my_videos VALUES (?,?,?,?,?,?,?,?,?,?)", (f"sv{i}", "UCs", t, now - (10 - i) * 86400, 16, "", 1000, 0, 0, now))
    kws = [k for k, _ in suggest.auto_keywords("UCs")]
    assert "rubik" in kws and "thần đồng" in kws and "giải rubik" not in kws
    pool = [("p1", "#thandong #rubik giải nhanh", 90, 15000), ("p2", "rubik speed", 95, 60000),
            ("p3", "nấu ăn ngon", 99, 15000), ("p4", "thần đồng rubik", 80, 15000)]
    for vid, desc, score, dur in pool:
        con.execute("INSERT INTO videos (id, url, author_id, description, duration_ms, platform) VALUES (?,?,?,?,?,'tiktok')",
                    (vid, "https://x/" + vid, "someone", desc, dur))
        con.execute("INSERT INTO scores (id, platform, score, created_ts, views) VALUES (?,?,?,?,?)", (vid, "tiktok", score, now - 3600, 1))
    con.execute("INSERT INTO meta VALUES ('scored_at', ?)", (str(now),))
    con.commit()
    r = suggest.suggestions("UCs", {"p4"})
    ids = [x["id"] for x in r["rows"]]
    assert "p3" not in ids and ids[0] == "p1"            # off-topic out; two keywords + usual length first
    assert next(x for x in r["rows"] if x["id"] == "p4")["downloaded"]
    suggest.mark_used("UCs", "p1")
    assert "p1" not in [x["id"] for x in suggest.suggestions("UCs", set())["rows"]]
    assert [x["id"] for x in suggest.suggestions("UCs", set(), only="thần đồng")["rows"]] == ["p4"]
    assert "p4" not in [x["id"] for x in suggest.suggestions("UCs", set(), used_files={"p4"})["rows"]]
    suggest.remove_keyword("UCs", "rubik")
    assert "rubik" not in [k["query"] for k in suggest.keywords("UCs")]  # stays removed


def test_channel_digest_marks_beating_and_lagging(vdb, monkeypatch):
    import time as _t
    from viral import notify
    con = vdb.connect()
    now = _t.time()
    con.execute("INSERT INTO my_channels (id, url, title, uploads, added_ts, synced_ts, subs) VALUES ('UCd','u','Kênh D','UUd',?,0,1000)", (now,))
    for i in range(8):  # usual level: 10K after 3+ days
        con.execute("INSERT INTO my_videos VALUES (?,?,?,?,?,?,?,?,?,?)", (f"dold{i}", "UCd", f"cũ {i}", now - (5 + i) * 86400, 16, "", 10000, 0, 0, now))
    con.execute("INSERT INTO my_videos VALUES ('dhot','UCd','Video nổ',?,16,'',40000,0,0,?)", (now - 20 * 3600, now))
    con.execute("INSERT INTO my_videos VALUES ('dlow','UCd','Video chìm',?,16,'',2000,0,0,?)", (now - 40 * 3600, now))
    con.commit()
    sent = []
    monkeypatch.setattr(notify, "send", lambda s, text, photo=None: sent.append(text) or True)
    text, _ = notify.build_channel_digest({"id": "UCd", "title": "Kênh D"})
    assert "Kênh D" in text and "×4.0" in text and "Video nổ" in text
    assert text.index("Video chìm") > text.index("Đang kém")
    assert notify.send_channel_digests({"tg_token": "t", "tg_chat": "c"}, log=lambda *_: None) == 1 and len(sent) == 1


def test_other_countries_ranked_apart_and_kept_out_of_home(vdb):
    import time as _t
    from viral import scoring, service, notify, youtube
    con = vdb.connect()
    now = _t.time()
    for i in range(10):  # home Shorts: modest; US Shorts: huge
        for vid, src, niche, mult in ((f"h{i}", "yt:trending", "YouTube thịnh hành", 1),
                                      (f"u{i}", "yt:trending:US", youtube.region_niche("US"), 1000)):
            con.execute("INSERT INTO videos(id, platform, created_at) VALUES(?,?,?)",
                        (vid, "youtube", vdb.ts_iso(now - 10 * 3600)))
            con.execute("INSERT INTO video_sources VALUES (?,?,?)", (vid, src, niche))
            con.execute("INSERT INTO snapshots(video_id, captured_at, views) VALUES(?,?,?)",
                        (vid, vdb.ts_iso(now - 3600), (i + 1) * 1000 * mult))
    con.execute("INSERT INTO video_sources VALUES ('u9', 'yt:rubik', 'rubik')")  # also found at home -> home
    con.commit()
    scoring.refresh()
    sc = {r["id"]: dict(r) for r in con.execute("SELECT id, score, region FROM scores")}
    assert sc["u3"]["region"] == "US" and sc["h3"]["region"] == "" and sc["u9"]["region"] == ""
    assert sc["h9"]["score"] > 80  # 2nd at home (after u9); ranked with the US giants it would be mid-table
    f = {"platform": "youtube", "days": 0}
    home = {r["id"] for r in service.list_videos(f, set())["rows"]}
    assert "u3" not in home and "h3" in home and "u9" in home
    assert {r["id"] for r in service.list_videos({**f, "region": "US"}, set())["rows"]} == {f"u{i}" for i in range(9)}
    assert len(service.list_videos({**f, "region": "all"}, set())["rows"]) == 20
    assert service.overview()["regions"] == ["US"]
    assert not any(r["id"].startswith("u") and r["id"] != "u9" for r in notify._rows("1=1", (), "s.score DESC", 50))


def test_extra_regions_setting_and_trending_per_country(vdb, monkeypatch):
    from viral import youtube
    assert youtube.extra_regions({"viral_region": "VN", "viral_regions_extra": "us, jp,VN,US,xx1"}) == ["US", "JP"]
    assert youtube.extra_regions({"viral_region": "GB", "viral_regions_extra": ["GB", "KR"]}) == ["KR"]
    calls = []

    class Fake:
        def __init__(self, key): pass
        def most_popular(self, rg, cat=None):
            calls.append((rg, cat))
            if rg == "JP" and cat == "22":
                raise youtube.YtError(404, "notFound", "no chart")
            return []
        def can_search(self): return False
        def videos(self, ids): return []

    monkeypatch.setattr(youtube, "YouTube", Fake)
    monkeypatch.setattr(youtube, "_yt_state", lambda k, v=None: vdb.now_iso())  # no keyword search this pass
    res = youtube.run({"yt_key": "k", "viral_region": "VN", "viral_regions_extra": "US,JP"}, log=lambda *_: None)
    assert [c for c in calls if c[1] is None] == [("VN", None), ("US", None), ("JP", None)]
    assert len(calls) == 3 * len(youtube.TREND_CATS)  # a missing category chart is skipped, not fatal
    assert set(res["regions"]) == {"VN", "US", "JP"} and res["errors"] == 0


def test_to_tag_keeps_non_latin_scripts():
    from viral.collect import to_tag
    assert to_tag("#Ẩm Thực") == "amthuc" and to_tag("Đà Lạt!") == "dalat"
    assert to_tag("#料理") == "料理" and to_tag("ペット") == "ペット" and to_tag("#อาหาร") == "อาหาร"
    assert to_tag("#먹방") == "먹방" and to_tag("LifeHack") == "lifehack"


def test_tiktok_niche_for_another_country(vdb):
    import time as _t
    from viral import collect, scoring, service, notify, youtube
    collect.follow("Ẩm thực", ["amthuc"])
    collect.follow("Nấu ăn Nhật", ["料理"], "jp")
    collect.follow("Nấu ăn Nhật", ["#和食"])  # a later hunt keeps the niche's country
    con = vdb.connect()
    assert dict(con.execute("SELECT tag, region FROM watch").fetchall()) == {"amthuc": "", "料理": "JP", "和食": "JP"}
    now = _t.time()
    for i in range(10):
        for vid, tag, niche, mult in ((f"v{i}", "amthuc", "Ẩm thực", 1), (f"j{i}", "料理", "Nấu ăn Nhật", 500)):
            con.execute("INSERT INTO videos(id, platform, created_at) VALUES(?,?,?)",
                        (vid, "tiktok", vdb.ts_iso(now - 10 * 3600)))
            con.execute("INSERT INTO video_sources VALUES (?,?,?)", (vid, tag, niche))
            con.execute("INSERT INTO snapshots(video_id, captured_at, views) VALUES(?,?,?)",
                        (vid, vdb.ts_iso(now - 3600), (i + 1) * 1000 * mult))
    con.commit()
    scoring.refresh()
    reg = dict(con.execute("SELECT id, region FROM scores").fetchall())
    assert reg["j3"] == "JP" and reg["v3"] == ""
    f = {"platform": "tiktok", "days": 0}
    assert {r["id"] for r in service.list_videos(f, set())["rows"]} == {f"v{i}" for i in range(10)}
    assert len(service.list_videos({**f, "region": "JP"}, set())["rows"]) == 10
    assert all(r["id"].startswith("v") for r in notify._rows("1=1", (), "s.score DESC", 50))
    assert "Nấu ăn Nhật" not in {k["query"] for k in youtube.keywords({"yt_watch_niches": True})}
    collect.set_niche_region("Nấu ăn Nhật", "")  # back home
    scoring.refresh()
    assert con.execute("SELECT region FROM scores WHERE id='j3'").fetchone()[0] == ""


def test_watch_box_refuses_duplicate_or_mixed_country(vdb):
    from viral import collect
    collect.follow("rubik", ["rubik", "speedcubing"])
    assert "đã có trong ngách “rubik”" in collect.check_add("rubik", "#Rubik", "US")
    assert "đang tính cho nước khác" in collect.check_add("rubik", "cubing", "US")
    assert collect.check_add("Rubik Mỹ", "cubing", "US") == ""
    assert collect.check_add("rubik", "cubing", "") == ""
    assert collect.check_add("x", "!!!", "") == "Hashtag không hợp lệ."


def test_watch_page_niches_tags_and_suggestions(vdb):
    from viral import watch, collect
    r = watch.add_tags("Làm đẹp", "skincare, #Dưỡng Da, lamdep", "")
    assert r["added"] == ["skincare", "duongda", "lamdep"] and not r["errors"]
    r = watch.add_tags("Làm đẹp", "skincare, serum", "US")  # a known niche keeps its country; dup refused
    assert r["added"] == ["serum"] and len(r["errors"]) == 1
    con = vdb.connect()
    assert con.execute("SELECT region FROM watch WHERE tag='serum'").fetchone()[0] == ""
    watch.add_tags("Beauty Mỹ", "kbeauty", "US")
    for i in range(4):  # videos of the niche carry #toner (not followed) and generic #fyp
        con.execute("INSERT INTO videos(id, platform) VALUES(?, 'tiktok')", (f"b{i}",))
        con.execute("INSERT INTO video_sources VALUES (?,?,?)", (f"b{i}", "skincare", "Làm đẹp"))
        for t in ("skincare", "toner", "fyp"):
            con.execute("INSERT INTO video_tags VALUES (?,?)", (f"b{i}", t))
    con.commit()
    assert [s["tag"] for s in watch.suggest("Làm đẹp")["items"]] == ["toner"]
    guess = watch.suggest("Mẹo vặt")
    assert guess["from"] == "name" and guess["items"][0]["tag"] == "meovat" and guess["items"][0]["guess"]
    ov = {n["niche"]: n for n in watch.overview()}
    assert ov["Làm đẹp"]["videos"] == 4 and len(ov["Làm đẹp"]["tags"]) == 4 and ov["Beauty Mỹ"]["region"] == "US"
    assert watch.overview()[-1]["niche"] == "Beauty Mỹ"  # foreign niches listed last
    assert not watch.rename("Làm đẹp", "Beauty Mỹ")["ok"]  # cannot merge into another country
    assert watch.rename("Làm đẹp", "Chăm da")["ok"]
    assert con.execute("SELECT count(*) FROM video_sources WHERE niche='Chăm da'").fetchone()[0] == 4
    watch.move_tag("skincare", "Beauty Mỹ")
    assert tuple(con.execute("SELECT niche, region FROM watch WHERE tag='skincare'").fetchone()) == ("Beauty Mỹ", "US")
    assert con.execute("SELECT count(*) FROM video_sources WHERE niche='Beauty Mỹ'").fetchone()[0] == 4
    watch.set_enabled("Chăm da", False)
    assert {n["niche"]: n["enabled"] for n in watch.overview()}["Chăm da"] == 0
    assert watch.add_tags("", "x")["ok"] is False


def test_split_tags():
    from viral.watch import split_tags
    assert split_tags("skincare, #Dưỡng Da;lamdep\n#a #b") == ["skincare", "#Dưỡng Da", "lamdep", "#a", "#b"]


# ---------------------------------------------------------------- cover pictures
JPG = b"\xff\xd8\xff\xe0" + b"0" * 40


def _thumb_env(monkeypatch, status=200, body=JPG, frame=b""):
    from core import http, thumbs
    calls = []

    def get(url, **k):
        calls.append(url)
        return http.Response(status, body, {}, url)

    monkeypatch.setattr(thumbs.http, "urllib_request", get)
    monkeypatch.setattr(thumbs, "_ffmpeg", lambda exe, before, src, vf, data=None: b"" if data is not None else frame)
    return thumbs, calls


def test_thumb_saved_once_from_link(tmp_path, monkeypatch):
    thumbs, calls = _thumb_env(monkeypatch)
    p = thumbs.ensure(tmp_path / "t", "youtube", "a/b?c", "https://x/1.jpg", [], None)
    assert p.read_bytes() == JPG and p.parent == tmp_path / "t"
    assert thumbs.ensure(tmp_path / "t", "youtube", "a/b?c", "https://x/1.jpg", [], None) == p
    assert len(calls) == 1
    assert thumbs.data_uri(p).startswith("data:image/jpeg;base64,")


def test_thumb_dead_link_uses_the_video_file(tmp_path, monkeypatch):
    thumbs, _ = _thumb_env(monkeypatch, status=403, body=b"no", frame=JPG)
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x")
    assert thumbs.ensure(tmp_path / "t", "tiktok", "1", "https://x/1", [str(v)], "ffmpeg").read_bytes() == JPG


def test_thumb_without_any_source_is_asked_once(tmp_path, monkeypatch):
    thumbs, calls = _thumb_env(monkeypatch, status=403, body=b"no", frame=JPG)
    gone = str(tmp_path / "gone.mp4")
    for _ in range(2):
        assert thumbs.ensure(tmp_path / "t", "tiktok", "1", "https://x/1", [gone], "ffmpeg") is None
    assert len(calls) == 1
    (tmp_path / "gone.mp4").write_bytes(b"x")  # the file is back
    assert thumbs.ensure(tmp_path / "t", "tiktok", "1", "https://x/1", [gone], "ffmpeg") is not None


def test_thumb_error_page_is_not_saved(tmp_path, monkeypatch):
    thumbs, _ = _thumb_env(monkeypatch, body=b"<html>login</html>")
    assert thumbs.ensure(tmp_path / "t", "instagram", "1", "https://x/1", [], None) is None
    assert not list((tmp_path / "t").glob("*.jpg"))


# ---------------------------------------------------------------- projects, many videos at once
@pytest.fixture
def pmgr(tmp_path):
    """Manager with two finished videos (one also in history twice in the list), nothing is downloaded."""
    from core.jobs import JobManager
    from core.store import Store
    s = Store(tmp_path / "d.db")
    out = tmp_path / "out"
    s.save_settings({"out_dir": str(out)})
    (out / "TikTok").mkdir(parents=True)
    for m in ("1", "2"):
        f = out / "TikTok" / f"v{m}.mp4"
        f.write_bytes(b"video" + m.encode())
        s.add_history("tiktok", m, f"https://www.tiktok.com/@a/video/{m}", f"t{m}", "", [str(f)])
        for _ in range(2 if m == "1" else 1):
            s.update_job(s.add_job(f"https://www.tiktok.com/@a/video/{m}", "tiktok"), status="done", media_id=m, files=[str(f)])
    return JobManager(s)


def _files(mgr, mid):
    return ({f for j in mgr._jobs.values() if j.media_id == mid for f in j.files}
            | set(json.loads(mgr.store.in_history("tiktok", mid)["files"])))


def test_project_moves_file_and_every_record(pmgr):
    from core import projects
    r = projects.assign(pmgr, [{"id": next(j.id for j in pmgr._jobs.values() if j.media_id == "1")}], " Rubik: tuần 1 ")
    assert (r["moved"], r["project"]) == (1, "Rubik tuần 1")
    (f,) = _files(pmgr, "1")
    assert Path(f).read_bytes() == b"video1" and Path(f).parent.name == "Rubik tuần 1"
    assert {j.project for j in pmgr._jobs.values() if j.media_id == "1"} == {"Rubik tuần 1"}
    assert projects.names(pmgr) == ["Rubik tuần 1"]
    projects.assign(pmgr, [{"p": "tiktok", "m": "2"}], "RUBIK TUẦN 1")  # same folder on Windows
    assert projects.names(pmgr) == ["Rubik tuần 1"]
    projects.assign(pmgr, [{"p": "tiktok", "m": "1"}], "")
    (f,) = _files(pmgr, "1")
    assert Path(f).parent.name == "TikTok" and Path(f).exists()


def test_project_never_overwrites_and_keeps_open_files(pmgr, monkeypatch):
    from core import projects
    out = Path(pmgr.settings["out_dir"])
    (out / "P").mkdir()
    (out / "P" / "v1.mp4").write_bytes(b"other")
    projects.assign(pmgr, [{"p": "tiktok", "m": "1"}], "P")
    assert (out / "P" / "v1.mp4").read_bytes() == b"other"
    assert (out / "P" / "v1 (2).mp4").read_bytes() == b"video1"

    def locked(a, b):
        raise PermissionError(32, "in use")
    monkeypatch.setattr(projects.os, "rename", locked)
    r = projects.assign(pmgr, [{"p": "tiktok", "m": "2"}], "P")
    assert (r["locked"], r["moved"]) == (1, 0)
    assert _files(pmgr, "2") == {str(out / "TikTok" / "v2.mp4")}
    assert pmgr.store.in_history("tiktok", "2")["project"] == ""


def test_project_album_moves_as_a_folder(pmgr):
    from core import projects
    out = Path(pmgr.settings["out_dir"])
    al = out / "Douyin" / "album [9]"
    al.mkdir(parents=True)
    fs = [al / "01.jpg", al / "02.jpg"]
    [f.write_bytes(b"i") for f in fs]
    pmgr.store.add_history("douyin", "9", "https://d/9", "a", "", [str(f) for f in fs])
    projects.assign(pmgr, [{"p": "douyin", "m": "9"}], "P")
    assert sorted(p.name for p in (out / "P" / "album [9]").iterdir()) == ["01.jpg", "02.jpg"]
    assert not al.exists() and (out / "Douyin").exists()


def test_project_skips_a_running_download_and_new_links_go_to_the_project(pmgr):
    from core import projects
    from core.jobs import _Ctx
    j = next(iter(pmgr._jobs.values()))
    j.status = "running"
    assert projects.assign(pmgr, [{"id": j.id}], "P")["busy"] == 1
    j.project = "P"
    assert _Ctx(pmgr, j, pmgr.settings).out_dir("tiktok") == Path(pmgr.settings["out_dir"]) / "P"


def test_copy_keeps_the_original_and_reports_missing(pmgr, tmp_path):
    from core import projects
    a, b = [json.loads(pmgr.store.in_history("tiktok", m)["files"])[0] for m in "12"]
    Path(b).unlink()
    items = [{"p": "tiktok", "m": "1"}, {"p": "tiktok", "m": "2"}]
    for _ in range(2):  # the second time nothing is duplicated
        r = projects.copy_to(pmgr, items, str(tmp_path / "x"))
        assert (r["copied"], r["missing"]) == (1, 1)
    assert Path(a).exists() and [p.name for p in (tmp_path / "x").iterdir()] == ["v1.mp4"]
    assert projects.missing([a, b]) == [b]
    assert "error" in projects.copy_to(pmgr, items, "abc")


def test_redownload_repairs_list_entries_with_a_lost_file(pmgr, monkeypatch, tmp_path):
    from core import jobs, projects
    Path(json.loads(pmgr.store.in_history("tiktok", "1")["files"])[0]).unlink()
    projects.assign(pmgr, [{"p": "tiktok", "m": "1"}], "P")
    new = tmp_path / "new.mp4"

    def fake(url, platform, ctx):
        new.write_bytes(b"n")
        return {"media_id": "1", "title": "t1", "files": [str(new)]}
    monkeypatch.setattr(jobs, "route", fake)
    assert projects.redownload(pmgr, [{"p": "tiktok", "m": "1"}]) == 1
    pmgr.wait_all(0.05)
    assert _files(pmgr, "1") == {str(new)}
    assert pmgr.store.in_history("tiktok", "1")["project"] == "P"


def test_old_database_gets_the_project_column(tmp_path):
    import sqlite3
    from core import store
    c = sqlite3.connect(tmp_path / "o.db")
    c.executescript(store.SCHEMA)
    c.execute("INSERT INTO history VALUES ('tiktok','1','u','t','','[]',1)")
    c.commit()
    c.close()
    assert store.Store(tmp_path / "o.db").history()[0]["project"] == ""


# ---------------------------------------------------------------- built-in player
def _get(url, **h):
    import urllib.error
    import urllib.request
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=5) as r:
            return r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, b"", e.headers


def test_player_serves_only_registered_downloads(tmp_path, monkeypatch):
    from viral import media
    monkeypatch.setattr(media, "preview_dir", lambda: tmp_path)
    f = tmp_path / "Tên có dấu #1.mp3"
    f.write_bytes(b"0123456789")
    u = media.local_url(f)
    st, body, head = _get(u, Range="bytes=2-4")
    assert (st, body, head["Content-Type"]) == (206, b"234", "audio/mpeg")
    assert _get(u)[1] == b"0123456789"
    assert _get(u[:-3] + "000")[0] == 404
    assert _get(u.split("/local/")[0] + "/local/../../x")[0] == 404
    assert _get(u.replace(media._Handler.token, "0" * 24))[0] == 404


def test_play_picks_the_original_or_a_copy(pmgr, monkeypatch, tmp_path):
    import ui_host
    from viral import media
    api = ui_host.Api.__new__(ui_host.Api)
    api._mgr = pmgr
    asked = []

    class Conv:
        key, error = "ab12", "hỏng"
        done = threading.Event()
    Conv.done.set()
    monkeypatch.setattr(ui_host, "find_ffmpeg", lambda *_: "ff")
    monkeypatch.setattr(media, "video_codec", lambda p, ff: "hevc" if p.name == "v2.mp4" else "h264")
    monkeypatch.setattr(media, "converted", lambda p: None)
    monkeypatch.setattr(media, "convert", lambda p, ff, alone=True: asked.append(alone) or Conv)
    one, two = {"p": "tiktok", "m": "1"}, {"p": "tiktok", "m": "2"}
    assert api.play(two)["copy"] is False           # raw: the window may be able to play it
    assert api.play(one, 0, "auto")["copy"] is False and not asked
    assert api.play(two, 0, "auto")["live"] and api.play(two, 0, "prepare")["live"]
    assert asked == [True, False]                   # preparing the next one must not stop the current one
    assert "hỏng" in api.play(two, 0, "wait")["error"]
    monkeypatch.setattr(media, "converted", lambda p: tmp_path / "c_1.mp4")
    assert api.play(two, 0, "auto")["src"].endswith("/c_1.mp4")
    assert api.play(one, 5)["gone"] and api.play({"p": "x", "m": "y"})["gone"]
    monkeypatch.setattr(ui_host, "find_ffmpeg", lambda *_: None)
    assert "ffmpeg" in api.play(two, 0, "copy")["error"]


@pytest.mark.skipif(not __import__("shutil").which("ffmpeg"), reason="needs ffmpeg")
def test_conversion_streams_while_running_and_can_be_stopped(tmp_path, monkeypatch):
    import subprocess
    from viral import media
    d = tmp_path / "p"
    d.mkdir()
    monkeypatch.setattr(media, "preview_dir", lambda: d)
    src = tmp_path / "a.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x240:d=2", str(src)], check=True)
    c = media.convert(src, "ffmpeg")
    assert media.convert(src, "ffmpeg", alone=False) is c or c.done.is_set()
    st, body, _ = _get(media.live_url(c))
    assert st == 200 and body[4:8] == b"ftyp"
    assert c.done.wait(20) and not c.error and media.converted(src)
    assert _get(media.preview_url(media.converted(src)))[0] == 200
    other = tmp_path / "b.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=1280x720:d=60", "-preset", "ultrafast", str(other)], check=True)
    c = media.convert(other, "ffmpeg")
    media.stop_conversions()
    assert c.done.wait(10) and c.error and not media.converted(other)
    media._prune()
    assert [p.suffix for p in d.iterdir()] == [".mp4"]


# ---------------------------------------------------------------- CapCut
def test_capcut_reads_ffmpeg_info():
    from core.capcut import parse_info
    r = parse_info("""  Duration: 00:01:20.76, start: 0.000000, bitrate: 2 kb/s
  Stream #0:0[0x1](und): Video: hevc (Main) (hvc1 / 0x31637668), yuv420p(tv), 1920x1080 [SAR 1:1 DAR 16:9], 2 kb/s, 59.94 fps, 60 tbr
      displaymatrix: rotation of -90.00 degrees
  Stream #0:1: Audio: aac (LC)""")
    assert r == {"us": 80_760_000, "w": 1080, "h": 1920, "fps": 59.94, "audio": True}


def test_capcut_project_is_added_next_to_the_others(tmp_path, monkeypatch):
    from core import capcut
    root = tmp_path / "drafts"
    (root / "Rubik").mkdir(parents=True)
    (root / "Rubik" / "draft_content.json").write_text("old")
    (root / "root_meta_info.json").write_text("index")
    fs = [tmp_path / n for n in ("a.mp4", "b.jpg", "c.mp3", "bad.mp4")]
    for f in fs:
        f.write_bytes(b"x")
    info = {"a.mp4": (2_000_000, 1080, 1920), "b.jpg": (40_000, 800, 1200), "c.mp3": (9_000_000, 0, 0), "bad.mp4": (0, 0, 0)}
    monkeypatch.setattr(capcut, "probe", lambda p, ff: dict(zip(("us", "w", "h"), info[p.name]), fps=30.0, audio=True))
    r = capcut.create([str(f) for f in fs] + [str(tmp_path / "gone.mp4")], "Rubik", "no-such-ffmpeg", root)
    assert (r["name"], r["clips"], r["skipped"]) == ("Rubik (2)", 3, 2)
    assert (root / "Rubik" / "draft_content.json").read_text() == "old" and (root / "root_meta_info.json").read_text() == "index"
    assert sorted(p.name for p in root.iterdir()) == ["Rubik", "Rubik (2)", "root_meta_info.json"]  # no temporary folder left
    c = json.loads((root / "Rubik (2)" / "draft_content.json").read_text("utf-8"))
    v, a = c["tracks"]
    assert [s["target_timerange"] for s in v["segments"]] == [{"start": 0, "duration": 2_000_000}, {"start": 2_000_000, "duration": 5_000_000}]
    assert a["type"] == "audio" and c["duration"] == 9_000_000 and c["canvas_config"]["ratio"] == "9:16"
    ids = {m["id"] for ms in c["materials"].values() for m in ms}
    assert all({s["material_id"], *s["extra_material_refs"]} <= ids for t in c["tracks"] for s in t["segments"])
    m = json.loads((root / "Rubik (2)" / "draft_meta_info.json").read_text("utf-8"))
    assert m["draft_name"] == "Rubik (2)" and [x["file_Path"] for x in m["draft_materials"][0]["value"]] == [f.as_posix() for f in fs[:3]]
    assert "error" in capcut.create([str(tmp_path / "gone.mp4")], "x", "ff", root)


def test_capcut_folder_setting(tmp_path, monkeypatch):
    from core import capcut
    monkeypatch.setattr(capcut, "_home", lambda: tmp_path / "CapCut")
    assert capcut.drafts_dir() is None
    std = tmp_path / "CapCut/User Data/Projects/com.lveditor.draft"
    std.mkdir(parents=True)
    assert capcut.drafts_dir() == std
    own = tmp_path / "Của tôi"
    own.mkdir()
    cfg = tmp_path / "CapCut/User Data/Config"
    cfg.mkdir()
    (cfg / "globalSetting").write_text("[General]\ncurrentCustomDraftPath=" + str(own).replace("\\", "\\\\") + "\n", encoding="utf-8")
    assert capcut.drafts_dir() == own


def test_to_capcut_moves_first_then_links(pmgr, monkeypatch):
    import ui_host
    from core import capcut, projects
    api = ui_host.Api.__new__(ui_host.Api)
    api._mgr = pmgr
    asked = {}
    monkeypatch.setattr(capcut, "drafts_dir", lambda: Path("x"))
    monkeypatch.setattr(capcut, "is_running", lambda: True)
    monkeypatch.setattr(capcut, "launch", lambda: pytest.fail("already open"))
    monkeypatch.setattr(capcut, "create", lambda files, name, ff: asked.update(files=files, name=name) or {"name": name, "clips": 2, "skipped": 0})
    r = api.to_capcut([{"p": "tiktok", "m": "2"}, {"p": "tiktok", "m": "1"}], "Tập 1")
    assert r["running"] and not r["opened"] and asked["name"] == "Tập 1"
    assert [Path(f).name for f in asked["files"]] == ["v2.mp4", "v1.mp4"]
    assert all(Path(f).is_file() and Path(f).parent.name == "Tập 1" for f in asked["files"])
    api.to_capcut([{"p": "tiktok", "m": "1"}])
    assert asked["name"] == "Tập 1"  # no name typed: the project the video is already in
    r = projects.create(pmgr, "Trống")
    assert r["new"] and Path(r["path"]).is_dir() and set(projects.names(pmgr)) == {"Tập 1", "Trống"}
    assert not projects.create(pmgr, "trống")["new"] and "error" in projects.create(pmgr, " ")
    Path(r["path"]).rmdir()
    assert projects.names(pmgr) == ["Tập 1"]


def test_capcut_used_in_follows_the_projects(tmp_path):
    import shutil
    from core import capcut
    root = tmp_path / "drafts"
    a, b = str(tmp_path / "Tên có dấu.mp4"), str(tmp_path / "b.mp4")
    for n, files in (("P1", [a]), ("P2", [a, b]), (".recycle_bin", [b])):
        (root / n).mkdir(parents=True)
        (root / n / "draft_content.json").write_text(json.dumps({"materials": {"videos": [{"path": Path(f).as_posix().upper()} for f in files]}}))
    before = sorted((str(p), p.stat().st_mtime_ns) for p in root.rglob("*"))
    assert capcut.used_in([a, b, "c.mp4"], root) == {a: ["P1", "P2"], b: ["P2"]}
    assert sorted((str(p), p.stat().st_mtime_ns) for p in root.rglob("*")) == before
    (root / "P1" / "draft_meta_info.json").write_text(json.dumps({"draft_materials": [{"value": [{"file_Path": "//?/" + Path(b).as_posix()}]}]}))
    shutil.rmtree(root / "P2")
    assert capcut.used_in([a, b], root) == {a: ["P1"], b: ["P1"]}
    assert capcut.used_in([a], tmp_path / "none") == {}


def test_moving_a_video_capcut_uses_is_asked_first(pmgr, monkeypatch, tmp_path):
    import ui_host
    from core import capcut
    api = ui_host.Api.__new__(ui_host.Api)
    api._mgr = pmgr
    root = tmp_path / "drafts"
    monkeypatch.setattr(capcut, "drafts_dir", lambda: root)
    (root / "Dựng").mkdir(parents=True)
    (f,) = _files(pmgr, "1")
    (root / "Dựng" / "draft_content.json").write_text(json.dumps({"path": Path(f).as_posix()}))
    one, two = {"p": "tiktok", "m": "1"}, {"p": "tiktok", "m": "2"}
    for r in (api.assign_project([one, two], "Tập 1"), api.to_capcut([one, two], "Tập 1")):
        assert r == {"linked": 1, "in": ["Dựng"]}
    assert Path(f).is_file() and [d.name for d in root.iterdir()] == ["Dựng"]  # nothing happened yet
    assert api.assign_project([two], "Tập 1")["moved"] == 1                     # not used: no question
    assert api.assign_project([one], "")["moved"] == 1                          # stays in its folder: no question
    assert api.assign_project([one], "Tập 1", True)["moved"] == 1 and not Path(f).exists()


def test_used_mark_survives_and_joins_channel_marks(pmgr, vdb):
    import ui_host
    from viral import db, suggest
    api = ui_host.Api.__new__(ui_host.Api)
    api._mgr = pmgr
    job = next(j for j in pmgr._jobs.values() if j.media_id == "1")
    r = api.mark_used([{"id": job.id}, {"p": "tiktok", "m": "1"}])
    first = r["used"]["tiktok/1"]
    assert set(r["used"]) == {"tiktok/1"} and first > 0
    assert api.mark_used([{"p": "tiktok", "m": "1"}])["used"]["tiktok/1"] == first  # keeps the first date
    pmgr.store.add_history("tiktok", "1", "u", "t", "", [])  # downloaded again
    pmgr.store.delete_history("tiktok", "1")
    assert "tiktok/1" in api.used_videos()
    con = db.connect()  # marked under Kênh tôi: shown here, and taken off from here
    con.execute("INSERT INTO videos (id, url, platform) VALUES ('2','u','tiktok')")
    con.commit()
    suggest.mark_used("UCx", "2")
    assert set(api.used_videos()) == {"tiktok/1", "tiktok/2"}
    assert set(api.mark_used([{"p": "tiktok", "m": "2"}], False)["used"]) == {"tiktok/1"}
    assert api.my_used("UCx", "1", False)["used"] == {}
    job.status = "running"
    r = api.mark_used([{"id": job.id}])
    assert (r["n"], r["skipped"], r["used"]) == (0, 1, {})
