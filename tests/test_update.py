"""Updating the app: what counts as a new version, and the swap that must never leave a broken program."""
import hashlib
import json
import zipfile

import pytest

from core import downloader, update
from core.errors import DownloadError

FROM = update.SITE + "releases/download/"


def _rel(tag="v1.2.0-b50", **a):
    asset = {"name": "MutilDownlader-x-win64.zip", "size": 9, "digest": "sha256:" + "a" * 64, "browser_download_url": FROM + "x.zip", **a}
    return {"tag_name": tag, "assets": [asset], "body": "## Cài\r\n- không\r\n## Có gì mới\r\n\r\n- **A:** một\r\n- hai\r\n\r\n### Từ bản 49\r\n- cũ\r\n"}


def test_release_is_read():
    r = update.parse(_rel(), FROM)
    assert (r["build"], r["version"], r["news"]) == (50, "1.2.0", ["**A:** một", "hai"])


@pytest.mark.parametrize("rel", [_rel("v2"), _rel(digest=None), _rel(name="src.zip"), _rel(browser_download_url="https://evil.example/x.zip")])
def test_release_that_cannot_be_trusted_is_ignored(rel):
    assert update.parse(rel, FROM) is None


def test_only_a_higher_build_is_new(monkeypatch):
    monkeypatch.setattr(update, "latest", lambda: update.parse(_rel(), FROM))
    for now, new in ((49, True), (50, False), (51, False)):
        monkeypatch.setattr(update, "build_now", lambda n=now: n)
        assert bool(update.Updater().check()["new"]) is new


def _program(d, text):
    (d / "_internal" / "ui").mkdir(parents=True)
    (d / update.EXE).write_text(text)
    (d / "_internal" / "ui" / "a.js").write_text(text)
    (d / "_internal" / f"only-{text}").write_text(text)
    return d


def _tree(d):
    return {str(p.relative_to(d)): p.read_text() for p in d.rglob("*") if p.is_file()}


def test_swap_replaces_the_program_and_nothing_else(tmp_path):
    new, target = _program(tmp_path / "n", "new"), _program(tmp_path / "t", "old")
    (target / "ffmpeg").mkdir()
    (target / "ffmpeg" / "mine").write_text("x")
    assert update.swap(new, target) == ""
    assert _tree(target) == {**_tree(new), "ffmpeg\\mine": "x"}


def test_swap_keeps_the_old_program_while_it_is_open(tmp_path):
    new, target = _program(tmp_path / "n", "new"), _program(tmp_path / "t", "old")
    before = _tree(target)
    for f in (target / update.EXE, target / "_internal" / "ui" / "a.js"):
        with open(f):
            assert "đang chạy" in update.swap(new, target, patience=0)
        assert _tree(target) == before


def test_swap_puts_the_old_program_back_when_copying_fails(tmp_path, monkeypatch):
    new, target = _program(tmp_path / "n", "new"), _program(tmp_path / "t", "old")
    before = _tree(target)
    monkeypatch.setattr(update.shutil, "copy2", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    assert "disk full" in update.swap(new, target)
    assert _tree(target) == before


def _zip(p, names):
    with zipfile.ZipFile(p, "w") as z:
        for n in names:
            z.writestr(n, "x")


def test_prepare_refuses_a_changed_file(tmp_path, monkeypatch):
    monkeypatch.setattr(update, "home", lambda: tmp_path / "u")
    monkeypatch.setattr(update, "app_dir", lambda: tmp_path)
    good = [f"MutilDownlader/{update.EXE}", "MutilDownlader/_internal/a"]
    monkeypatch.setattr(downloader, "download", lambda url, dest, h, ctx: _zip(dest, good))
    rel = {"build": 50, "sha256": "0" * 64, "size": 1, "url": "u"}
    with pytest.raises(DownloadError):
        update.Updater()._prepare(rel)
    assert not list((tmp_path / "u").glob("*.zip"))
    _zip(tmp_path / "ok.zip", good)
    data = (tmp_path / "ok.zip").read_bytes()
    monkeypatch.setattr(downloader, "download", lambda url, dest, h, ctx: dest.write_bytes(data))
    assert (update.Updater()._prepare({**rel, "sha256": hashlib.sha256(data).hexdigest()}) / update.EXE).is_file()


def test_zip_outside_its_folder_is_refused(tmp_path):
    _zip(tmp_path / "z.zip", [f"MutilDownlader/{update.EXE}", "MutilDownlader/../../x"])
    with pytest.raises(DownloadError):
        update.unpack(tmp_path / "z.zip", tmp_path / "o")


def test_result_is_told_once(tmp_path, monkeypatch):
    monkeypatch.setattr(update, "home", lambda: tmp_path)
    (tmp_path / "result.json").write_text(json.dumps({"error": "", "build": 50}))
    assert update.result()["build"] == 50 and update.result() is None
