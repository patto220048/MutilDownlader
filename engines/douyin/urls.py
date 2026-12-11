"""Douyin link handling (ported from douyin-api/douyin_downloader.py)."""
from __future__ import annotations

import re
import urllib.parse

from core import http
from core.errors import NotFound

DOUYIN_HOST_RE = re.compile(r"(?:^|\.)(?:douyin\.com|iesdouyin\.com|amemv\.com)$", re.I)

DOUYIN_ID_PATTERNS = [
    re.compile(r"[?&]modal_id=(?P<id>\d{15,22})"),
    re.compile(r"[?&]vid=(?P<id>\d{15,22})"),
    re.compile(r"[?&]aweme_id=(?P<id>\d{15,22})"),
    re.compile(r"/(?:share/)?(?:video|note|slides)/(?P<id>\d{15,22})"),
    re.compile(r"^\s*(?P<id>\d{18,20})\s*$"),
]
URL_RE = re.compile(r"https?://[^\s\"'<>]+")


def is_douyin(url: str) -> bool:
    if re.fullmatch(r"\s*\d{18,20}\s*", url or ""):
        return True
    host = urllib.parse.urlparse(url).hostname or ""
    return bool(DOUYIN_HOST_RE.search(host))


def _match_id(text: str) -> str | None:
    for pat in DOUYIN_ID_PATTERNS:
        m = pat.search(text)
        if m:
            return m.group("id")
    return None


def resolve_short_url(url: str) -> str:
    """Follow v.douyin.com redirects by hand until a URL carries an aweme id."""
    current = url
    for _ in range(5):
        r = http.urllib_request(
            current,
            headers={"User-Agent": http.CHROME_UA, "Referer": "https://www.douyin.com/"},
            timeout=10,
            follow_redirects=False,
        )
        if r.status in (301, 302, 303, 307, 308):
            loc = r.headers.get("Location") or r.headers.get("location") or ""
            if not loc:
                break
            current = urllib.parse.urljoin(current, loc)
            if _match_id(current):
                return current
            continue
        return r.url or current
    return current


def extract_aweme_id(text_or_url: str) -> str:
    raw = (text_or_url or "").strip()
    if not raw:
        raise NotFound("Link trống.")
    found = _match_id(raw)
    if found:
        return found
    urls = URL_RE.findall(raw)
    target = urls[0].rstrip(".,;!)）】") if urls else raw
    if target.startswith(("http://", "https://")):
        found = _match_id(resolve_short_url(target))
        if found:
            return found
    m = re.search(r"(?<!\d)(\d{19})(?!\d)", raw)
    if m:
        return m.group(1)
    raise NotFound(f"Không tìm thấy mã video Douyin trong: {text_or_url}")
