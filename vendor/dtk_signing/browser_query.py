"""encode_browser_query from Evil0ctal dtk/signing/base.py (Apache-2.0).

Serialises a query exactly as Chrome would: only these characters are escaped,
everything non-ASCII is percent-encoded from UTF-8. TikTok's signature hashes
this exact string, so urlencode() would produce a signature for other bytes.
"""
from __future__ import annotations

from collections.abc import Iterable

_BROWSER_MUST_ESCAPE = {" ": "%20", '"': "%22", "<": "%3C", ">": "%3E", "`": "%60", "#": "%23"}


def _browser_escape(text: str) -> str:
    out = []
    for ch in str(text):
        if ch in _BROWSER_MUST_ESCAPE:
            out.append(_BROWSER_MUST_ESCAPE[ch])
        elif " " < ch <= "~":
            out.append(ch)
        else:
            out.extend(f"%{b:02X}" for b in ch.encode("utf-8"))
    return "".join(out)


def encode_browser_query(pairs: Iterable[tuple[str, str]]) -> str:
    return "&".join(f"{_browser_escape(k)}={_browser_escape(v)}" for k, v in pairs)
