"""Throttle for platform metadata APIs (GĐ4).

Token bucket + jitter keeps the request rhythm human-ish; an exponential cooldown
(60 s x 2^(streak-1), capped) follows each 'blocked' answer. Numbers follow
Evil0ctal v5's defaults for content_detail (burst 5, ~0.3 req/s).
Only metadata calls go through this - CDN downloads are not throttled.
"""
from __future__ import annotations

import random
import threading
import time
from typing import Callable

from .errors import Cancelled


class Throttle:
    def __init__(self, per_minute: float = 18, burst: int = 5,
                 cooldown_base: float = 60, cooldown_max: float = 1800, jitter: float = 0.3):
        self._lock = threading.Lock()
        self.burst = burst
        self.jitter = jitter
        self.cooldown_base = cooldown_base
        self.cooldown_max = cooldown_max
        self.set_rate(per_minute)
        self._tokens = float(burst)
        self._last = time.monotonic()
        self._next_allowed = 0.0
        self.streak = 0
        self.cooldown_until = 0.0  # monotonic

    def set_rate(self, per_minute: float) -> None:
        self.refill = max(0.5, float(per_minute)) / 60.0

    def _refill(self, now: float) -> None:
        self._tokens = min(self.burst, self._tokens + (now - self._last) * self.refill)
        self._last = now

    def cooldown_left(self) -> float:
        return max(0.0, self.cooldown_until - time.monotonic())

    def acquire(self, cancelled: Callable[[], bool], on_wait: Callable[[str], None]) -> None:
        """Block until a request may go out. Reports waits through on_wait."""
        while True:
            if cancelled():
                raise Cancelled()
            with self._lock:
                now = time.monotonic()
                self._refill(now)
                cool = self.cooldown_until - now
                gap = self._next_allowed - now
                if cool <= 0 and gap <= 0 and self._tokens >= 1:
                    self._tokens -= 1
                    # spacing between calls, jittered so they are not metronomic
                    base = 1.0 / self.refill if self._tokens < 1 else 0.8
                    self._next_allowed = now + base * random.uniform(1 - self.jitter, 1 + self.jitter)
                    return
                wait = max(cool, gap, (1 - self._tokens) / self.refill)
            if cool > 0:
                m, s = divmod(int(cool) + 1, 60)
                on_wait(f"Đang nghỉ {m}:{s:02d} để tránh bị chặn")
            elif wait > 1.5:
                on_wait(f"Chờ lượt ({int(wait) + 1}s)")
            time.sleep(min(1.0, max(0.05, wait)))

    def report_ok(self) -> None:
        with self._lock:
            self.streak = 0

    def report_blocked(self) -> float:
        """Register a refusal; returns the cooldown in seconds."""
        with self._lock:
            self.streak += 1
            cd = min(self.cooldown_max, self.cooldown_base * 2 ** (self.streak - 1))
            self.cooldown_until = time.monotonic() + cd
            self._tokens = 0
            return cd
