"""Small HTTP layer: verified TLS, optional proxy, optional Chrome TLS impersonation.

Douyin's API calls go through `api_get`, which uses curl_cffi (Chrome TLS fingerprint
matching CHROME_UA) when it is installed and falls back to urllib otherwise. Media
downloads use `open_stream` (urllib, streaming) - the CDN is not fingerprint-sensitive.
"""
from __future__ import annotations

import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass

from .errors import NetworkError

CHROME_MAJOR = "142"
CHROME_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    f"(KHTML, like Gecko) Chrome/{CHROME_MAJOR}.0.0.0 Safari/537.36"
)
IMPERSONATE = f"chrome{CHROME_MAJOR}"

# Verified TLS (douyin-api turned verification off; that is not kept).
SSL_CTX = ssl.create_default_context()

try:  # optional dependency
    from curl_cffi import requests as _cffi  # type: ignore

    HAS_CFFI = True
except Exception:  # pragma: no cover
    _cffi = None
    HAS_CFFI = False

_proxy: str = ""


def set_proxy(proxy: str) -> None:
    global _proxy
    _proxy = (proxy or "").strip()


def get_proxy() -> str:
    return _proxy


@dataclass
class Response:
    status: int
    body: bytes
    headers: dict
    url: str

    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")


def _opener(follow_redirects: bool = True) -> urllib.request.OpenerDirector:
    handlers: list = [urllib.request.HTTPSHandler(context=SSL_CTX)]
    if _proxy:
        handlers.append(urllib.request.ProxyHandler({"http": _proxy, "https": _proxy}))
    if not follow_redirects:

        class _NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):  # noqa: D401
                return None

        handlers.append(_NoRedirect())
    return urllib.request.build_opener(*handlers)


def urllib_request(
    url: str,
    headers: dict | None = None,
    data: bytes | None = None,
    method: str | None = None,
    timeout: float = 15,
    follow_redirects: bool = True,
) -> Response:
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with _opener(follow_redirects).open(req, timeout=timeout) as r:
            return Response(r.status, r.read(), dict(r.headers.items()), r.geturl())
    except urllib.error.HTTPError as e:
        return Response(e.code, e.read() or b"", dict(e.headers.items()), url)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise NetworkError(str(getattr(e, "reason", e))) from e


def api_get(url: str, headers: dict, timeout: float = 15) -> Response:
    """GET for signed platform APIs: Chrome TLS fingerprint when available."""
    if HAS_CFFI:
        try:
            r = _cffi.get(
                url,
                headers=headers,
                impersonate=IMPERSONATE,
                timeout=timeout,
                proxies={"http": _proxy, "https": _proxy} if _proxy else None,
                allow_redirects=True,
            )
            return Response(r.status_code, r.content or b"", dict(r.headers), str(r.url))
        except Exception as e:  # curl errors: treat as network
            raise NetworkError(str(e)) from e
    return urllib_request(url, headers=headers, timeout=timeout)


def open_stream(url: str, headers: dict, timeout: float = 30):
    """Open a streaming response (caller closes it). Raises urllib HTTPError on 4xx/5xx."""
    req = urllib.request.Request(url, headers=headers)
    return _opener().open(req, timeout=timeout)
