"""요청 제한 (기획서 11.1). 메모리에 두므로 백엔드 인스턴스 하나를 전제로 한다."""

import math
import time
from collections import deque

WINDOW_SECONDS = 60
# 이보다 많은 키가 쌓이면 지난 기록을 정리한다
MAX_KEYS = 10_000


class RateLimiter:
    def __init__(self):
        self._hits: dict[str, deque[float]] = {}

    def hit(self, key: str, limit: int) -> int | None:
        """허용하면 기록하고 None, 1분에 limit회를 넘으면 다시 시도할 때까지의 초."""
        now = time.monotonic()
        if len(self._hits) > MAX_KEYS:
            self._hits = {k: v for k, v in self._hits.items() if now - v[-1] < WINDOW_SECONDS}
        hits = self._hits.setdefault(key, deque())
        while hits and now - hits[0] >= WINDOW_SECONDS:
            hits.popleft()
        if len(hits) >= limit:
            return math.ceil(hits[0] + WINDOW_SECONDS - now)
        hits.append(now)
        return None
