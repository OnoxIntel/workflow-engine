from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RetryPolicy:
    max_retries: int = 0
    backoff_seconds: float = 1.0
    backoff_factor: float = 2.0
    max_backoff_seconds: float = 300.0

    def __post_init__(self) -> None:
        if self.max_retries < 0:
            raise ValueError("max_retries must be >= 0")
        if self.backoff_seconds < 0:
            raise ValueError("backoff_seconds must be >= 0")
        if self.backoff_factor < 1:
            raise ValueError("backoff_factor must be >= 1")
        if self.max_backoff_seconds < 0:
            raise ValueError("max_backoff_seconds must be >= 0")

    def should_retry(self, attempt_number: int) -> bool:
        """Return True if another attempt should be made.

        attempt_number is the 1-based attempt that just finished (1 = first try).
        """
        if attempt_number < 1:
            raise ValueError("attempt_number must be >= 1")
        return attempt_number <= self.max_retries

    def next_delay_seconds(self, attempt_number: int) -> float:
        """Delay before the next attempt after `attempt_number` fails.

        attempt_number is the 1-based attempt that just failed.
        """
        if attempt_number < 1:
            raise ValueError("attempt_number must be >= 1")
        delay = self.backoff_seconds * (self.backoff_factor ** (attempt_number - 1))
        return min(delay, self.max_backoff_seconds)
