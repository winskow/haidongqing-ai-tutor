"""Privacy-preserving, process-local API runtime metrics."""

import time
from datetime import datetime, timezone
from threading import Lock
from typing import Callable


class RuntimeMetrics:
    """Track aggregate request health without storing paths or user data."""

    def __init__(self, monotonic: Callable[[], float] = time.monotonic) -> None:
        self._monotonic = monotonic
        self._started_monotonic = monotonic()
        self._started_at = datetime.now(timezone.utc)
        self._lock = Lock()
        self._active_requests = 0
        self._total_requests = 0
        self._response_counts = {2: 0, 3: 0, 4: 0, 5: 0}
        self._total_duration_seconds = 0.0
        self._max_duration_seconds = 0.0

    def begin_request(self) -> None:
        with self._lock:
            self._active_requests += 1

    def complete_request(self, status_code: int, duration_seconds: float) -> None:
        duration_seconds = max(duration_seconds, 0.0)
        status_class = status_code // 100
        with self._lock:
            self._active_requests = max(self._active_requests - 1, 0)
            self._total_requests += 1
            if status_class in self._response_counts:
                self._response_counts[status_class] += 1
            self._total_duration_seconds += duration_seconds
            self._max_duration_seconds = max(self._max_duration_seconds, duration_seconds)

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            total_requests = self._total_requests
            average_duration = self._total_duration_seconds / total_requests if total_requests else 0.0
            return {
                "process_started_at": self._started_at,
                "generated_at": datetime.now(timezone.utc),
                "uptime_seconds": round(max(self._monotonic() - self._started_monotonic, 0.0), 3),
                "active_requests": self._active_requests,
                "total_requests": total_requests,
                "responses_2xx": self._response_counts[2],
                "responses_3xx": self._response_counts[3],
                "responses_4xx": self._response_counts[4],
                "responses_5xx": self._response_counts[5],
                "average_duration_ms": round(average_duration * 1_000, 3),
                "max_duration_ms": round(self._max_duration_seconds * 1_000, 3),
            }
