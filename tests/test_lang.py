"""English texts: complete for the page, and safe to fill in."""
import re
from html.parser import HTMLParser
from pathlib import Path

from core.notify_win import summary
from core.store import DEFAULT_SETTINGS

UI = Path(__file__).resolve().parent.parent / "ui"
VI = re.compile("[àáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ]", re.I)


def _pairs():
    lines = (UI / "en.js").read_text(encoding="utf-8").replace("\\\\", "\\").splitlines()  # a JS string
    return [tuple(x.split(" ⇒ ")) for x in lines if " ⇒ " in x and not x.startswith("//")]


def test_each_line_is_one_pair_with_the_same_values():
    for p in _pairs():
        assert len(p) == 2 and p[1].strip(), p
        assert p[0].count("{}") == p[1].count("{}"), p
        assert p[0] == p[0].strip(), p


def test_every_text_of_the_page_has_english():
    known = {vi for vi, _ in _pairs()}
    missing = []

    class P(HTMLParser):
        def seen(self, t):
            t = " ".join((t or "").split())
            if VI.search(t) and t not in known and not t.startswith(" "):
                missing.append(t)

        def handle_starttag(self, tag, attrs):
            for k, v in attrs:
                if k in ("title", "placeholder", "aria-label"):
                    self.seen(v)

        def handle_data(self, data):
            self.seen(data)

        def handle_comment(self, data):
            pass

    P().feed((UI / "index.html").read_text(encoding="utf-8"))
    assert missing == []


def test_vietnamese_is_the_default():
    assert DEFAULT_SETTINGS["lang"] == "vi"


def test_notification_in_english():
    assert summary({}, "en") is None
    assert summary({"done": 1, "title": "Mèo  con"}, "en") == ("1 video downloaded", "Mèo con")
    assert summary({"done": 5, "failed": 2}, "en") == ("5 videos downloaded", "2 videos failed, open the app to retry")
