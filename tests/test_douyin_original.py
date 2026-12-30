"""Douyin: the uploaded file is used only when it is really better, and never overwrites or mixes files."""
import io

import engines.douyin.engine as dy


class Resp(io.BytesIO):
    def __init__(self, size, kind="video/mp4"):
        super().__init__(b"xx")
        self.headers = {"Content-Range": f"bytes 0-1/{size}", "Content-Type": kind}


def _serve(monkeypatch, r):
    def f(url, headers, timeout=30):
        assert "ratio=default" in url
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(dy.http, "open_stream", f)


def test_only_a_clearly_bigger_video_counts(monkeypatch):
    _serve(monkeypatch, Resp(50_000))
    assert dy._original("v0abc", 5_000, {})[1] == 50_000
    _serve(monkeypatch, Resp(5_100))
    assert dy._original("v0abc", 5_000, {}) is None
    _serve(monkeypatch, Resp(50_000, "text/html"))
    assert dy._original("v0abc", 5_000, {}) is None
    _serve(monkeypatch, OSError("offline"))
    assert dy._original("v0abc", 5_000, {}) is None
    assert dy._original("", 5_000, {}) is None


def test_the_file_already_there_is_kept(monkeypatch, tmp_path):
    calls = []

    def download(url, dest, headers, ctx):
        calls.append(dest.name)
        dest.write_bytes(b"o" * 90)
        return dest
    monkeypatch.setattr(dy.downloader, "download", download)
    dest = tmp_path / "a [1].mp4"
    assert dy._save_original("u", 90, dest, {}, None) == dest
    assert dy._save_original("u", 90, dest, {}, None) == dest and len(calls) == 1  # same file: nothing to do
    dest.write_bytes(b"small")
    p = dy._save_original("u", 90, dest, {}, None)
    assert p.name == "a [1] (gốc).mp4" and dest.read_bytes() == b"small"
    assert dy._save_original("u", 90, dest, {}, None) == p and len(calls) == 2
    assert not list(tmp_path.glob("*.goc.mp4"))
