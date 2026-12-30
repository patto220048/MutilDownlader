"""Resolution shown on a download: measured from the file, once."""
import os

from core import capcut
from core.jobs import JobManager
from core.store import Store


def _manager(tmp_path, monkeypatch, probe):
    monkeypatch.setattr(capcut, "probe", probe)
    monkeypatch.setattr("engines.base.find_ffmpeg", lambda *_: "ffmpeg")
    return JobManager(Store(tmp_path / "data.db"), resume_unfinished=False)


def test_measured_once_and_again_after_the_file_changes(tmp_path, monkeypatch):
    calls, size = [], {"w": 1080, "h": 1920}
    m = _manager(tmp_path, monkeypatch, lambda p, ff: calls.append(p) or dict(size))
    f = tmp_path / "a.mp4"
    f.write_bytes(b"x")
    assert m.frame_size(str(f)) == (1080, 1920)
    assert m.frame_size(str(f)) == (1080, 1920)
    assert len(calls) == 1
    size.update(w=720, h=1280)
    os.utime(f, (1, 1))  # downloaded again in another quality
    assert m.frame_size(str(f)) == (720, 1280)


def test_sound_and_missing_files_have_none(tmp_path, monkeypatch):
    m = _manager(tmp_path, monkeypatch, lambda p, ff: {"w": 0, "h": 0})
    f = tmp_path / "a.mp3"
    f.write_bytes(b"x")
    assert m.frame_size(str(f)) is None
    assert m.frame_size(str(tmp_path / "gone.mp4")) is None
