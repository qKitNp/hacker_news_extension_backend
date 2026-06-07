import time
import threading
from collections import deque


class RateLimiter:
    """Token bucket rate limiter — allows max_calls per window_seconds."""

    def __init__(self, max_calls: int, window_seconds: float = 60.0):
        self.max_calls = max_calls
        self.window_seconds = window_seconds
        self.timestamps: deque[float] = deque()
        self.lock = threading.Lock()

    def acquire(self):
        """Block until a call slot is available, then record it."""
        with self.lock:
            now = time.monotonic()
            # Drop timestamps outside the window
            while self.timestamps and now - self.timestamps[0] > self.window_seconds:
                self.timestamps.popleft()

            if len(self.timestamps) >= self.max_calls:
                # Wait until the oldest call exits the window
                sleep_for = self.timestamps[0] + self.window_seconds - now + 0.1
                if sleep_for > 0:
                    time.sleep(sleep_for)
                # Recursively retry after sleeping
                return self.acquire()

            self.timestamps.append(time.monotonic())


# Gemini free tier: 15 RPM — use 12 to stay safely under the limit
gemini_limiter = RateLimiter(max_calls=12, window_seconds=60.0)


class IPRateLimiter:
    """Per-IP rate limiter — allows max_requests per window_seconds per IP."""

    def __init__(self, max_requests: int, window_seconds: float = 60.0):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._requests: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def is_allowed(self, ip: str) -> bool:
        now = time.monotonic()
        with self._lock:
            if ip not in self._requests:
                self._requests[ip] = deque()
            q = self._requests[ip]
            # Remove timestamps outside the window
            while q and now - q[0] > self.window_seconds:
                q.popleft()
            if len(q) >= self.max_requests:
                return False
            q.append(now)
            return True
