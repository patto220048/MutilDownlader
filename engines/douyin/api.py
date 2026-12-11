"""Fetch one Douyin post: signed web API first, iesdouyin share page as fallback."""
from __future__ import annotations

import json
import re
import urllib.parse

from core import http
from core.errors import Blocked, NetworkError, NotFound
from vendor.dtk_signing import ABogus, websign

from .classify import Outcome, classify_detail, classify_share_page
from .tokens import guest_tokens

DETAIL_API = "https://www.douyin.com/aweme/v1/web/aweme/detail/"
SHARE_URL = "https://www.iesdouyin.com/share/video/{aweme_id}/"
BROWSER_INFO = "1536|747|1536|834|0|30|0|0|1536|834|1536|864|1525|747|24|24|Win32"
MOBILE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1"
)


def _detail_params(aweme_id: str, ms_token: str) -> list[tuple[str, str]]:
    v = f"{http.CHROME_MAJOR}.0.0.0"
    return [
        ("device_platform", "webapp"),
        ("aid", "6383"),
        ("channel", "channel_pc_web"),
        ("pc_client_type", "1"),
        ("version_code", "290100"),
        ("version_name", "29.1.0"),
        ("cookie_enabled", "true"),
        ("screen_width", "1920"),
        ("screen_height", "1080"),
        ("browser_language", "zh-CN"),
        ("browser_platform", "Win32"),
        ("browser_name", "Chrome"),
        ("browser_version", v),
        ("browser_online", "true"),
        ("engine_name", "Blink"),
        ("engine_version", v),
        ("os_name", "Windows"),
        ("os_version", "10"),
        ("cpu_core_num", "12"),
        ("device_memory", "8"),
        ("platform", "PC"),
        ("downlink", "10"),
        ("effective_type", "4g"),
        ("round_trip_time", "0"),
        ("update_version_code", "170400"),
        ("aweme_id", str(aweme_id)),
        ("msToken", ms_token),
    ]


def fetch_native(aweme_id: str, cookie: str = "", force_new_tokens: bool = False):
    """Signed call (a_bogus + x-secsdk-web-signature). Returns (Outcome, detail)."""
    t = guest_tokens.get(force_refresh=force_new_tokens)
    pairs = _detail_params(aweme_id, t["ms_token"])
    pairs.append(("a_bogus", ABogus(user_agent=http.CHROME_UA, browser_info=BROWSER_INFO).get_value(
        urllib.parse.urlencode(pairs)
    )))
    pairs.append(("verifyFp", t["s_v_web_id"]))
    pairs.append(("fp", t["s_v_web_id"]))
    signed_query, _sig, extra_headers = websign.sign(pairs, t["uifid"])
    cookies = [f"ttwid={t['ttwid']}", f"s_v_web_id={t['s_v_web_id']}", f"UIFID_TEMP={t['uifid']}"]
    if cookie.strip():
        cookies.append(cookie.strip())
    headers = {
        "User-Agent": http.CHROME_UA,
        "Referer": "https://www.douyin.com/",
        "Origin": "https://www.douyin.com",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Cookie": "; ".join(cookies),
        **extra_headers,
    }
    r = http.api_get(f"{DETAIL_API}?{signed_query}", headers)
    return classify_detail(r.status, r.body)


def fetch_share_page(aweme_id: str):
    """Fallback: window._ROUTER_DATA on the mobile share page. Returns (Outcome, detail)."""
    r = http.urllib_request(
        SHARE_URL.format(aweme_id=aweme_id),
        headers={
            "User-Agent": MOBILE_UA,
            "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
        },
    )
    html = r.text()
    # Parse first: the normal page also ships SDK scripts that mention "captcha".
    m = re.search(r"window\._ROUTER_DATA\s*=\s*(\{.*?\})</script>", html, re.S)
    if not m:
        outcome = classify_share_page(r.status, html)
        return (Outcome.BLOCKED if outcome is Outcome.OK else outcome), None
    try:
        loader = (json.loads(m.group(1)).get("loaderData") or {})
    except ValueError:
        return Outcome.BLOCKED, None
    for val in loader.values():
        if isinstance(val, dict) and "videoInfoRes" in val:
            res = val.get("videoInfoRes") or {}
            items = res.get("item_list") or []
            if items:
                return Outcome.OK, items[0]
            if res.get("filter_list") or res.get("status_code") not in (0, None):
                return Outcome.NOT_FOUND, None
    # Since late 2026 the page renders client-side and carries no videoInfoRes:
    # that says nothing about us being blocked, so report it as neutral.
    return Outcome.NETWORK, None


def fetch_detail(aweme_id: str, cookie: str = "", force_new_tokens: bool = False) -> tuple[dict, str]:
    """One attempt through both routes. Returns (raw detail, engine label) or raises."""
    outcomes = []
    for name, fn in (
        ("Native (ABogus + Websign)", lambda: fetch_native(aweme_id, cookie, force_new_tokens)),
        ("iesdouyin share page", lambda: fetch_share_page(aweme_id)),
    ):
        try:
            outcome, detail = fn()
        except NetworkError:
            outcome, detail = Outcome.NETWORK, None
        if outcome is Outcome.OK and detail:
            return detail, name
        if outcome is Outcome.NOT_FOUND:
            raise NotFound(f"Video {aweme_id} không tồn tại hoặc đã bị ẩn.")
        outcomes.append(outcome)
    if all(o is Outcome.NETWORK for o in outcomes):
        raise NetworkError("Không kết nối được tới Douyin.")
    raise Blocked("Douyin trả về rỗng / yêu cầu xác minh.")
