"""Simple in-memory rate limits against password guessing and spam.

Each rule allows `limit` events per `window` for one key (an IP address, an email...).
Kept in memory: enough for one server process (Render runs one); after a restart the counters
start from zero, which is fine for this purpose.
"""

import math
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

LONGEST = 3600  # seconds: no rule below looks further back
SWEEP_EVERY = 300


class Limiter:
    def __init__(self) -> None:
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._next_sweep = 0.0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def _window(self, rule: str, key: str, window: float, now: float) -> deque[float]:
        hits = self._hits.get((rule, key)) or deque()  # looking doesn't create an entry
        while hits and hits[0] <= now - window:
            hits.popleft()
        return hits

    def check(self, rule: str, key: str, limit: int, window: float) -> None:
        """Raise 429 if the key already used up its attempts (does not count this one)."""
        now = time.monotonic()
        with self._lock:
            hits = self._window(rule, key, window, now)
            if len(hits) >= limit:
                retry = max(1, math.ceil(hits[0] + window - now))
                raise HTTPException(
                    429,
                    f"Too many attempts, try again in {retry} seconds",
                    headers={"Retry-After": str(retry)},
                )

    def hit(self, rule: str, key: str, limit: int, window: float) -> None:
        """Check and count one attempt."""
        self.check(rule, key, limit, window)
        now = time.monotonic()
        with self._lock:
            self._hits[(rule, key)].append(now)
            if now >= self._next_sweep:
                self._sweep(now)

    def _sweep(self, now: float) -> None:
        """Forget keys that no rule can still need, so made-up addresses and emails don't pile up in memory."""
        self._next_sweep = now + SWEEP_EVERY
        for k in [k for k, hits in self._hits.items() if not hits or hits[-1] <= now - LONGEST]:
            del self._hits[k]

    def clear(self, rule: str, key: str) -> None:
        with self._lock:
            self._hits.pop((rule, key), None)


limiter = Limiter()

MINUTE, HOUR = 60, 3600
# rule: (attempts, seconds)
LOGIN_IP = (20, 10 * MINUTE)  # any login attempts from one address
LOGIN_FAILS = (5, 15 * MINUTE)  # wrong passwords for one email
REGISTER_IP = (10, HOUR)
DEMO_IP = (10, HOUR)  # each demo is a new account with about 170 records
FORGOT_IP = (5, HOUR)
RESET_IP = (20, HOUR)
PASSWORD_CHECK = (5, 15 * MINUTE)  # change password / delete account: wrong current password
HOOK_KEY = (60, MINUTE)  # Apple Pay / Android payments per key
BAD_KEY_IP = (20, 10 * MINUTE)  # wrong personal keys from one address


def client_ip(request: Request) -> str:
    """The visitor's address, in a form a visitor can't fake.

    1. Cloudflare (in front of Render) sets True-Client-IP / CF-Connecting-IP and
       overwrites whatever the visitor sent.
    2. Without Cloudflare: the LAST X-Forwarded-For entry — Render's proxy appends the
       address it actually saw; everything to the left of it is typed by the visitor.
       (uvicorn's own request.client takes the FIRST entry, which is fakeable.)
    """
    for header in ("true-client-ip", "cf-connecting-ip"):
        value = request.headers.get(header)
        if value and value.strip():
            return value.strip()[:64]
    forwarded = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    if forwarded:
        return forwarded[-1][:64]
    return request.client.host if request.client else "unknown"
