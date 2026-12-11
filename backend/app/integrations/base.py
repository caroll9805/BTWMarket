"""Common integration contract: config, health, explicit unavailability. Never simulate success."""
from __future__ import annotations

import time
from dataclasses import dataclass


class IntegrationUnavailable(RuntimeError):
    """Raised when a capability has no configured, working provider. Callers must surface this to users."""


@dataclass
class Health:
    name: str
    configured: bool
    operational: bool
    detail: str = ""

    def as_dict(self):
        return self.__dict__


class RateLimiter:
    def __init__(self, per_minute: int):
        self.per_minute, self.calls = per_minute, []

    def acquire(self):
        now = time.monotonic()
        self.calls = [c for c in self.calls if now - c < 60]
        if len(self.calls) >= self.per_minute:
            raise RuntimeError("Rate limit exceeded for integration")
        self.calls.append(now)


def with_retries(fn, attempts: int = 3, base_delay: float = 0.5, retry_on=(OSError, TimeoutError)):
    last = None
    for i in range(attempts):
        try:
            return fn()
        except retry_on as exc:  # network errors only; logic errors propagate
            last = exc
            time.sleep(base_delay * (2 ** i))
    raise last
