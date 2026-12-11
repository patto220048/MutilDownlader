"""Guest tokens for the Douyin web API (ported from douyin-api)."""
from __future__ import annotations

import hashlib
import json
import random
import re
import secrets
import string
import threading
import time

from core import http

TOKEN_TTL = 1800  # seconds a guest identity is reused before being re-minted


def gen_verify_fp() -> str:
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
    ms = int(time.time() * 1000)
    base36 = ""
    while ms > 0:
        ms, r = divmod(ms, 36)
        base36 = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + base36
    arr = [""] * 36
    arr[8] = arr[13] = arr[18] = arr[23] = "_"
    arr[14] = "4"
    for i in range(36):
        if not arr[i]:
            n = int(random.random() * 62)
            if i == 19:
                n = (3 & n) | 8
            arr[i] = chars[n]
    return f"verify_{base36}_" + "".join(arr)


def gen_false_ms_token() -> str:
    alphabet = string.ascii_letters + string.digits + "+-"
    return "".join(secrets.choice(alphabet) for _ in range(126)) + "=="


def mint_ttwid() -> str:
    body = json.dumps(
        {
            "region": "cn",
            "aid": 1768,
            "needFid": False,
            "service": "www.ixigua.com",
            "migrate_info": {"ticket": "", "source": "node"},
            "cbUrlProtocol": "https",
            "union": True,
        }
    ).encode()
    try:
        r = http.urllib_request(
            "https://ttwid.bytedance.com/ttwid/union/register/",
            data=body,
            method="POST",
            headers={"Content-Type": "text/plain", "User-Agent": http.CHROME_UA},
            timeout=10,
        )
    except Exception:
        return ""
    for k, v in r.headers.items():
        if k.lower() == "set-cookie":
            m = re.search(r"ttwid=([^;]+)", v)
            if m:
                return m.group(1)
    return ""


class GuestTokens:
    """One guest identity shared by the app; re-minted on expiry or after a block."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._data: dict = {}
        self._expires = 0.0

    def get(self, force_refresh: bool = False) -> dict:
        now = time.time()
        with self._lock:
            if force_refresh or not self._data or now >= self._expires:
                ttwid = mint_ttwid()
                verify_fp = gen_verify_fp()
                h = hashlib.sha256(f"{ttwid}:{verify_fp}:{now}".encode()).hexdigest()
                self._data = {
                    "ttwid": ttwid,
                    "s_v_web_id": verify_fp,
                    "uifid": (h + h)[:84],
                    "ms_token": gen_false_ms_token(),
                }
                self._expires = now + TOKEN_TTL
            return dict(self._data)

    def invalidate(self) -> None:
        with self._lock:
            self._expires = 0.0


guest_tokens = GuestTokens()
