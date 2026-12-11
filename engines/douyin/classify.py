"""Tell 'blocked' apart from 'post is gone' (idea from Evil0ctal v5 transport/classify.py).

Getting this split right is what stops the app from cooling down for a deleted video,
or hammering on while Douyin is quietly answering with empty bodies.
"""
from __future__ import annotations

import enum
import json

RISK_STATUS = {401, 403, 405, 412, 429, 444}
NOT_FOUND_STATUS = {400, 404, 410, 451}
RISK_MARKERS = ("verify_center", "verify_page", "verifycenter", "captcha", "slide_verify")


class Outcome(enum.Enum):
    OK = "ok"
    NOT_FOUND = "not_found"
    BLOCKED = "blocked"
    NETWORK = "network"


def classify_detail(status: int, body: bytes) -> tuple[Outcome, dict | None]:
    """Classify a /aweme/v1/web/aweme/detail/ answer. Returns (outcome, aweme_detail)."""
    if status in RISK_STATUS:
        return Outcome.BLOCKED, None
    if status in NOT_FOUND_STATUS:
        return Outcome.NOT_FOUND, None
    if status >= 500:
        return Outcome.NETWORK, None
    if not body or not body.strip():
        return Outcome.BLOCKED, None  # 200 with an empty body: the quiet refusal
    head = body[:4096].decode("utf-8", errors="replace").lower()
    if head.lstrip().startswith("<") and any(m in head for m in RISK_MARKERS):
        return Outcome.BLOCKED, None
    try:
        data = json.loads(body)
    except ValueError:
        return Outcome.BLOCKED, None
    detail = data.get("aweme_detail")
    if isinstance(detail, dict) and detail.get("aweme_id"):
        return Outcome.OK, detail
    # A missing/private post answers with a filter_detail or a non-zero status.
    if data.get("filter_detail") or data.get("status_code") not in (0, None):
        return Outcome.NOT_FOUND, None
    return Outcome.BLOCKED, None  # 200, status 0, but hollow


def classify_share_page(status: int, html: str) -> Outcome:
    """Only consulted when the page carried no _ROUTER_DATA."""
    if status in RISK_STATUS:
        return Outcome.BLOCKED
    if status in NOT_FOUND_STATUS:
        return Outcome.NOT_FOUND
    if status >= 500:
        return Outcome.NETWORK
    low = html[:20000].lower()
    if any(m in low for m in RISK_MARKERS):
        return Outcome.BLOCKED
    return Outcome.OK
