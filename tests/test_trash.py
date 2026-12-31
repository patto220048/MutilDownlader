"""Trash: what is deleted can come back, and nothing outside the trash folder is ever deleted."""
import json
import os
import time
from pathlib import Path

from test_core import pmgr, vdb  # noqa: F401 - fixtures

from core import trash


def _state(m):
    jobs = sorted((r["id"], r["status"], r["files"], r["project"]) for r in m.store.jobs())
    hist = sorted((h["platform"], h["media_id"], h["files"], h["finished"], h["project"]) for h in m.store.history())
    files = sorted(str(p) for p in Path(m.settings["out_dir"]).rglob("*") if p.is_file())
    return jobs, hist, files, sorted(m._jobs)


def _box_empty(m):
    return not list((Path(m.settings["out_dir"]) / trash.DIR).iterdir())


def test_video_with_file_goes_and_comes_back(pmgr):  # noqa: F811
    before = _state(pmgr)
    r = trash.drop_videos(pmgr, [{"p": "tiktok", "m": "1"}])
    assert len(r["ids"]) == 1 and not r["busy"] and not r["locked"]
    assert pmgr.store.in_history("tiktok", "1") is None
    assert not [j for j in pmgr._jobs.values() if j.media_id == "1"]
    assert not (Path(pmgr.settings["out_dir"]) / "TikTok" / "v1.mp4").exists()
    row, = trash.listing(pmgr)["rows"]
    assert (row["kind"], row["size"], row["left"]) == ("video", 6, 30) and Path(row["file"]).read_bytes() == b"video1"
    assert trash.restore(pmgr, r["ids"]) == {"restored": 1, "failed": 0}
    assert _state(pmgr) == before and _box_empty(pmgr) and not pmgr.store.trash_rows()


def test_same_video_picked_twice_makes_one_entry(pmgr):  # noqa: F811
    ids = [j.id for j in pmgr._jobs.values() if j.media_id == "1"]
    assert len(ids) == 2
    assert len(trash.drop_videos(pmgr, [{"id": i} for i in ids])["ids"]) == 1


def test_list_and_history_entries_keep_the_file(pmgr):  # noqa: F811
    before = _state(pmgr)
    ids = trash.drop_finished(pmgr) + trash.drop_history(pmgr, [{"p": "tiktok", "m": "1"}])
    assert len(ids) == 4 and not pmgr._jobs and not pmgr.store.jobs()
    assert _state(pmgr)[2] == before[2]
    trash.restore(pmgr, ids)
    assert _state(pmgr) == before


def test_change_feed_brings_a_restored_entry_back(pmgr):  # noqa: F811
    jid = next(iter(pmgr._jobs))
    ids = trash.drop_jobs(pmgr, [jid])
    c = pmgr.changes(0)
    assert jid in c["removed"]
    trash.restore(pmgr, ids)
    c = pmgr.changes(c["rev"])
    assert [j["id"] for j in c["jobs"]] == [jid] and not c["removed"]


def test_open_file_stays_with_everything(pmgr):  # noqa: F811
    before = _state(pmgr)
    with open(Path(pmgr.settings["out_dir"]) / "TikTok" / "v1.mp4", "rb"):
        r = trash.drop_videos(pmgr, [{"p": "tiktok", "m": "1"}, {"p": "tiktok", "m": "2"}])
    assert (len(r["ids"]), r["locked"]) == (1, 1)
    trash.restore(pmgr, r["ids"])
    assert _state(pmgr) == before


def test_album_moves_all_or_nothing(pmgr):  # noqa: F811
    d = Path(pmgr.settings["out_dir"]) / "TikTok" / "album"
    d.mkdir()
    fs = [d / f"{i}.jpg" for i in range(3)]
    for f in fs:
        f.write_bytes(b"x")
    pmgr.store.add_history("tiktok", "9", "u9", "Album", "", [str(f) for f in fs])
    with open(fs[2], "rb"):
        assert trash.drop_videos(pmgr, [{"p": "tiktok", "m": "9"}])["locked"] == 1
    assert all(f.is_file() for f in fs) and not pmgr.store.trash_rows()
    ids = trash.drop_videos(pmgr, [{"p": "tiktok", "m": "9"}])["ids"]
    assert not d.exists()
    with open(trash.listing(pmgr)["rows"][0]["file"], "rb"):
        assert trash.restore(pmgr, ids) == {"restored": 0, "failed": 1}
    assert trash.restore(pmgr, ids)["restored"] == 1
    assert all(f.is_file() for f in fs) and _box_empty(pmgr)


def test_downloaded_again_meanwhile(pmgr):  # noqa: F811
    f = Path(pmgr.settings["out_dir"]) / "TikTok" / "v1.mp4"
    ids = trash.drop_videos(pmgr, [{"p": "tiktok", "m": "1"}])["ids"]
    f.write_bytes(b"newer")
    pmgr.store.add_history("tiktok", "1", "u", "t1", "", [str(f)])
    trash.restore(pmgr, ids)
    assert f.read_bytes() == b"newer" and json.loads(pmgr.store.in_history("tiktok", "1")["files"]) == [str(f)]
    old = {x for j in pmgr._jobs.values() if j.media_id == "1" for x in j.files}
    assert [Path(x).read_bytes() for x in old] == [b"video1"]


def test_entry_follows_a_file_moved_since(pmgr):  # noqa: F811
    from core import projects
    ids = trash.drop_jobs(pmgr, [j.id for j in list(pmgr._jobs.values()) if j.media_id == "1"])
    projects.assign(pmgr, [{"p": "tiktok", "m": "1"}], "Rubik")
    trash.restore(pmgr, ids)
    j = next(j for j in pmgr._jobs.values() if j.media_id == "1")
    assert os.path.isfile(j.files[0]) and j.project == "Rubik"


def test_purge_only_touches_the_trash_folder(pmgr):  # noqa: F811
    keep = Path(pmgr.settings["out_dir"]) / "TikTok" / "v2.mp4"
    a = trash.drop_videos(pmgr, [{"p": "tiktok", "m": "1"}])["ids"]
    b = trash.drop_history(pmgr, [{"p": "tiktok", "m": "2"}])
    pmgr.store.trash_files(b[0], [{"from": str(keep), "to": str(keep)}])  # a damaged entry
    gone = trash.listing(pmgr)["rows"][-1]["file"]
    assert trash.purge(pmgr, a + b) == {"purged": 2, "failed": 0}
    assert keep.is_file() and not Path(gone).exists() and _box_empty(pmgr)


def test_expires_after_the_chosen_days(pmgr):  # noqa: F811
    ids = trash.drop_videos(pmgr, [{"p": "tiktok", "m": "1"}, {"p": "tiktok", "m": "2"}])["ids"]
    pmgr.store._exec("UPDATE trash SET deleted=? WHERE id=?", (time.time() - 31 * 86400, ids[0]))
    pmgr.settings["trash_days"] = "0"
    trash.expire(pmgr)
    assert len(pmgr.store.trash_rows()) == 2
    pmgr.settings["trash_days"] = "30"
    trash.expire(pmgr)
    assert [r["id"] for r in pmgr.store.trash_rows()] == [ids[1]]


def test_unfinished_downloads_are_left_alone(pmgr):  # noqa: F811
    j = next(iter(pmgr._jobs.values()))
    j.status = "paused"
    assert trash.drop_videos(pmgr, [{"id": j.id}]) == {"ids": [], "busy": 1, "locked": 0}


def test_capcut_file_asks_first(pmgr, monkeypatch):  # noqa: F811
    import ui_host
    from core import capcut
    api = ui_host.Api.__new__(ui_host.Api)
    api._mgr = pmgr
    monkeypatch.setattr(capcut, "used_in", lambda paths: {p: ["Phim"] for p in paths})
    assert api.delete_videos([{"p": "tiktok", "m": "1"}]) == {"linked": 1, "in": ["Phim"]}
    assert pmgr.store.in_history("tiktok", "1")
    assert len(api.delete_videos([{"p": "tiktok", "m": "1"}], True)["ids"]) == 1


def test_idea_comes_back(pmgr, vdb):  # noqa: F811
    import ui_host
    from viral import ideas
    api = ui_host.Api.__new__(ui_host.Api)
    api._mgr = pmgr
    i = ideas.add("Ý tưởng", "ghi chú")
    before = ideas.all_ideas()
    ids = api.v_idea_delete(i)["ids"]
    assert i not in [x["id"] for x in ideas.all_ideas()]
    trash.restore(pmgr, ids)
    assert ideas.all_ideas() == before


def test_clean_up_leaves_downloads_alone(pmgr, vdb, tmp_path, monkeypatch):  # noqa: F811
    import ui_host
    from viral import media
    box = tmp_path / "preview"
    box.mkdir()
    (box / "a.mp4").write_bytes(b"12345")
    monkeypatch.setattr(media, "preview_dir", lambda: box)
    api = ui_host.Api.__new__(ui_host.Api)
    api._mgr = pmgr
    trash.drop_videos(pmgr, [{"p": "tiktok", "m": "1"}])
    pmgr.store.mark_used("tiktok", "2")
    s = api.space()
    assert (s["trash"], s["preview"], s["videos"], s["used"]) == ([1, 6], 5, [1, 6], [1, 6])
    assert 0 < s["disk"]["free"] <= s["disk"]["total"]
    assert api.clean(["preview"]) == {"freed": 5, "left": 0} and pmgr.store.trash_rows()
    assert api.clean(["trash"]) == {"freed": 6, "left": 0} and not pmgr.store.trash_rows()
    assert (Path(pmgr.settings["out_dir"]) / "TikTok" / "v2.mp4").is_file()
