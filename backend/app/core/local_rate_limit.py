from __future__ import annotations

import threading
import time


class LocalRateLimiter:
    """Current-minute sliding-window counter, thread-safe, bounded."""

    def __init__(self) -> None:
        self._window_minute: int = -1
        self._counts: dict[str, int] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, *, now: int | None = None) -> int:
        """Increment and return the key's count for the current minute
        bucket. `now` is injectable for deterministic tests."""
        minute = (now if now is not None else int(time.time())) // 60
        with self._lock:
            if minute != self._window_minute:
                self._counts.clear()
                self._window_minute = minute
            self._counts[key] = self._counts.get(key, 0) + 1
            return self._counts[key]

    def value(self, key: str) -> int:
        with self._lock:
            return self._counts.get(key, 0)

    def reset(self) -> None:
        with self._lock:
            self._counts.clear()
            self._window_minute = -1


local_rate_limiter = LocalRateLimiter()
