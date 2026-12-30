"""ffmpeg: found where installers put it, installed only from the exact file we expect."""
import hashlib
import zipfile

import pytest

from core import downloader, ffmpeg


@pytest.fixture
def bare(tmp_path, monkeypatch):
    """A PC without ffmpeg."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(ffmpeg, "app_dir", lambda: tmp_path / "app")
    monkeypatch.setattr(ffmpeg.shutil, "which", lambda *_: None)
    monkeypatch.setattr(ffmpeg, "places", lambda: [])
    monkeypatch.setattr(ffmpeg, "_scan", {"path": None, "at": 0.0})
    return tmp_path


def _zip(path, names=("bin/ffmpeg.exe", "bin/ffprobe.exe", "LICENSE")):
    with zipfile.ZipFile(path, "w") as z:
        for n in names:
            z.writestr("ffmpeg-x/" + n, n)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fake_download(monkeypatch, bare, sha=None):
    src = bare / "src.zip"
    real = _zip(src)
    monkeypatch.setattr(ffmpeg, "SHA256", sha or real)
    monkeypatch.setattr(downloader, "download", lambda url, dest, h, ctx: dest.write_bytes(src.read_bytes()))


def test_scan_finds_an_install_made_while_the_app_runs(bare, monkeypatch):
    exe = bare / "WinGet" / "ffmpeg.exe"
    monkeypatch.setattr(ffmpeg, "places", lambda: [exe])
    monkeypatch.setattr(ffmpeg, "works", lambda p: True)
    assert ffmpeg.find() is None
    exe.parent.mkdir()
    exe.write_bytes(b"x")
    assert ffmpeg.find() is None  # asked a moment ago
    assert ffmpeg.find(fresh=True) == str(exe)
    assert ffmpeg.find() == str(exe)


def test_scan_skips_a_broken_program(bare, monkeypatch):
    exe = bare / "ffmpeg.exe"
    exe.write_bytes(b"not a program")
    monkeypatch.setattr(ffmpeg, "places", lambda: [exe])
    assert ffmpeg.find(fresh=True) is None


def test_install(bare, monkeypatch):
    _fake_download(monkeypatch, bare)
    monkeypatch.setattr(ffmpeg, "works", lambda p: True)
    ready = []
    i = ffmpeg.Installer(on_ready=lambda: ready.append(1))
    i._run()
    assert i.state["error"] == "" and ready == [1]
    assert sorted(p.name for p in ffmpeg.folder().iterdir()) == ["LICENSE", "ffmpeg.exe", "ffprobe.exe"]
    assert ffmpeg.find() == str(ffmpeg.folder() / "ffmpeg.exe")


def test_a_changed_file_is_refused(bare, monkeypatch):
    _fake_download(monkeypatch, bare, sha="0" * 64)
    monkeypatch.setattr(ffmpeg, "works", lambda p: pytest.fail("must not run it"))
    i = ffmpeg.Installer()
    i._run()
    assert "không đúng bản gốc" in i.state["error"]
    assert list(ffmpeg.folder().iterdir()) == [] and ffmpeg.find() is None


def test_a_program_that_does_not_start_is_not_installed(bare, monkeypatch):
    _fake_download(monkeypatch, bare)
    monkeypatch.setattr(ffmpeg, "works", lambda p: False)
    i = ffmpeg.Installer()
    i._run()
    assert i.state["error"] and ffmpeg.find() is None
