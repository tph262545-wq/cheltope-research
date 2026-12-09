"""In-memory limits for endpoints that spend Tavily or LLM credits.

One process is enough for the single-container demo. Counts reset when the
process restarts. Client IP prefers Cloudflare's CF-Connecting-IP, then the
first X-Forwarded-For hop, then the socket address.
"""

import os
import threading
import time
from collections import defaultdict

from fastapi import Request

HOUR_SECONDS = 60 * 60
DAY_SECONDS = 24 * HOUR_SECONDS
DEFAULT_PER_IP_HOUR = 3
DEFAULT_GLOBAL_DAY = 40


def _positive_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if value > 0 else default


def server_has_tavily() -> bool:
    return bool((os.getenv("TAVILY_API_KEY") or "").strip())


def server_has_llm() -> bool:
    return bool(
        (os.getenv("OPENROUTER_API_KEY") or "").strip()
        or (os.getenv("OPENAI_API_KEY") or "").strip()
    )


def client_ip(request: Request) -> str:
    """Best-effort visitor address behind a Cloudflare Tunnel."""
    cloudflare = (request.headers.get("cf-connecting-ip") or "").strip()
    if cloudflare:
        return cloudflare
    forwarded = (request.headers.get("x-forwarded-for") or "").strip()
    if forwarded:
        return forwarded.split(",")[0].strip() or "unknown"
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class ResearchRateLimiter:
    def __init__(self) -> None:
        self._ip_hits: dict[str, list[float]] = defaultdict(list)
        self._global_hits: list[float] = []
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._ip_hits.clear()
            self._global_hits.clear()

    def allow(self, ip: str, now: float | None = None) -> tuple[bool, str]:
        """Record one research start, or refuse it with a message for the visitor."""
        moment = time.time() if now is None else now
        per_ip = _positive_int("RATE_LIMIT_PER_IP_HOUR", DEFAULT_PER_IP_HOUR)
        global_day = _positive_int("RATE_LIMIT_GLOBAL_DAY", DEFAULT_GLOBAL_DAY)
        with self._lock:
            ip_hits = [stamp for stamp in self._ip_hits.get(ip, []) if moment - stamp < HOUR_SECONDS]
            global_hits = [stamp for stamp in self._global_hits if moment - stamp < DAY_SECONDS]
            if len(ip_hits) >= per_ip:
                self._ip_hits[ip] = ip_hits
                self._global_hits = global_hits
                return False, (
                    f"This demo allows {per_ip} research jobs per hour from each network. "
                    "Please try again later."
                )
            if len(global_hits) >= global_day:
                self._ip_hits[ip] = ip_hits
                self._global_hits = global_hits
                return False, (
                    f"The public demo has reached its daily limit of {global_day} research jobs. "
                    "Please try again tomorrow."
                )
            ip_hits.append(moment)
            global_hits.append(moment)
            if ip_hits:
                self._ip_hits[ip] = ip_hits
            else:
                self._ip_hits.pop(ip, None)
            # Drop visitors whose hour window is empty so the map stays small.
            stale = [key for key, stamps in self._ip_hits.items() if key != ip and not stamps]
            for key in stale:
                self._ip_hits.pop(key, None)
            self._global_hits = global_hits
            return True, ""


rate_limiter = ResearchRateLimiter()
