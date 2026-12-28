"""Renaming a project, and the notice when the queue has run empty."""
import json
import time
from pathlib import Path

from test_core import pmgr  # noqa: F401 - fixture


def _all_files(mgr):
    return [f for r in mgr.store.places() for f in json.loads(r["files"] or "[]")] + [f for j in mgr._jobs.values() for f in j.files]


def test_rename_moves_folder_and_every_record(pmgr):  # noqa: F811
    from core import projects
    projects.assign(pmgr, [{"p": "tiktok", "m": "1"}], "Cũ")
    base = Path(pmgr.settings["out_dir"])
    (base / "Cũ" / "ghi chú.txt").write_text("x")
    pmgr.apply_settings(pmgr.store.save_settings({"dl_project": "Cũ", "project_names": ["Cũ"]}))
    r = projects.rename(pmgr, "cũ", " Mới: 1 ")
    assert (r["name"], r["files"]) == ("Mới 1", 1)
    assert not (base / "Cũ").exists() and (base / "Mới 1" / "ghi chú.txt").is_file()
    assert all(Path(f).is_file() for f in _all_files(pmgr))
    assert projects.names(pmgr) == ["Mới 1"] and pmgr.settings["dl_project"] == "Mới 1"
    assert pmgr.store.in_history("tiktok", "2")["project"] == ""
    assert projects.rename(pmgr, "Mới 1", "mới 1")["name"] == "mới 1"  # only the case
    assert "mới 1" in [p.name for p in base.iterdir()]


def test_rename_refuses_and_changes_nothing(pmgr):  # noqa: F811
    from core import projects
    projects.assign(pmgr, [{"p": "tiktok", "m": "1"}], "A")
    projects.assign(pmgr, [{"p": "tiktok", "m": "2"}], "B")
    before = sorted(_all_files(pmgr))
    for new in ("b", " ", "TikTok"):
        assert "error" in projects.rename(pmgr, "A", new)
    assert "error" in projects.rename(pmgr, "Không có", "C")
    f = next(Path(x) for x in before if "v1" in x)
    with open(f, "rb"):  # playing somewhere
        assert "error" in projects.rename(pmgr, "A", "C")
    j = next(j for j in pmgr._jobs.values() if j.media_id == "1")
    j.status = "running"
    assert "error" in projects.rename(pmgr, "A", "C")
    j.status = "done"
    pmgr.store.set_places = lambda rows: (_ for _ in ()).throw(RuntimeError("disk full"))
    assert "error" in projects.rename(pmgr, "A", "C")
    assert sorted(_all_files(pmgr)) == before and all(Path(x).is_file() for x in before)


def test_rename_asks_when_capcut_uses_a_file(pmgr, monkeypatch):  # noqa: F811
    import ui_host
    from core import capcut, projects
    projects.assign(pmgr, [{"p": "tiktok", "m": "1"}], "A")
    api = ui_host.Api.__new__(ui_host.Api)
    api._mgr = pmgr
    monkeypatch.setattr(capcut, "used_in", lambda paths: {p: ["Phim"] for p in paths})
    assert api.rename_project("A", "C") == {"linked": 1, "in": ["Phim"]}
    assert projects.names(pmgr) == ["A"]
    assert api.rename_project("A", "C", True)["name"] == "C"


def test_queue_done_is_reported_once(tmp_path, monkeypatch):
    from core import jobs
    from core.errors import DownloadError
    from core.store import Store

    def route(url, platform, ctx):
        while "slow" in url and not ctx.cancelled():
            time.sleep(0.01)
        if "slow" in url:
            raise jobs.Cancelled()
        time.sleep(0.02)
        if "bad" in url:
            raise DownloadError("x")
        return {"files": [], "title": "T", "skipped": "old" in url}

    monkeypatch.setattr(jobs, "route", route)
    m = jobs.JobManager(Store(tmp_path / "d.db"))
    got = []
    m.on_done = got.append

    def settle():
        m.wait_all(0.01)
        time.sleep(0.15)

    m.add([f"https://x.test/{n}" for n in ("1", "2", "3", "bad", "old")])
    settle()
    assert got == [{"done": 3, "failed": 1, "skipped": 1, "title": "T"}]
    m.cancel(m.add(["https://x.test/slow"])[0])  # stopped by hand: nothing to announce
    settle()
    m.add(["https://x.test/9"])
    settle()
    assert got[1:] == [{"done": 1, "title": "T"}]


def test_notice_text():
    from core.notify_win import summary
    assert summary({}) is None
    assert summary({"done": 1, "title": "Mèo  con"}) == ("Đã tải xong 1 video", "Mèo con")
    assert summary({"done": 5, "failed": 2})[1].startswith("2 video lỗi")
    assert summary({"skipped": 3})[0] == "Không có video mới"
    assert summary({"failed": 1})[0] == "1 video tải lỗi"
