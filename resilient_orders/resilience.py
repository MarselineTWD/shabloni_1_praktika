
from __future__ import annotations

import asyncio
import time
from collections import deque
from contextlib import asynccontextmanager
from enum import StrEnum
from typing import AsyncIterator


class SlotBusy(Exception):
    pass

class Deadline:
    def __init__(self, budget: float) -> None:
        self._end = time.monotonic() + budget

    @property
    def remaining(self) -> float:
        return max(0.0, self._end - time.monotonic())

    def enough_for(self, duration: float) -> bool:
        return self.remaining >= duration


class Bulkhead:

    def __init__(self, capacity: int, wait_seconds: float) -> None:
        self._semaphore = asyncio.Semaphore(capacity)
        self._wait_seconds = wait_seconds
        self._in_flight = 0

    @property
    def in_flight(self) -> int:
        return self._in_flight

    @asynccontextmanager
    async def slot(self) -> AsyncIterator[None]:
        try:
            await asyncio.wait_for(self._semaphore.acquire(), timeout=self._wait_seconds)
        except TimeoutError as exc:
            raise SlotBusy("Все слоты для обращений к складу заняты") from exc
        self._in_flight += 1
        try:
            yield
        finally:
            self._in_flight -= 1
            self._semaphore.release()


class BreakerState(StrEnum):
    CLOSED = "замкнут"
    OPEN = "разомкнут"
    HALF_OPEN = "полуоткрыт"


class CircuitBreaker:

    def __init__(
        self,
        *,
        window: int,
        min_calls: int,
        error_ratio: float,
        open_seconds: float,
    ) -> None:
        self._outcomes: deque[bool] = deque(maxlen=window)
        self._min_calls = min_calls
        self._error_ratio = error_ratio
        self._open_seconds = open_seconds
        self._state = BreakerState.CLOSED
        self._opened_at = 0.0
        self._probe_in_flight = False

    @property
    def state(self) -> BreakerState:
        return self._state

    def allow(self) -> bool:
        if self._state is BreakerState.OPEN:
            if time.monotonic() - self._opened_at < self._open_seconds:
                return False
            self._state = BreakerState.HALF_OPEN
            self._probe_in_flight = False
        if self._state is BreakerState.HALF_OPEN:
            if self._probe_in_flight:
                return False
            self._probe_in_flight = True
        return True

    def record(self, succeeded: bool) -> None:
        if self._state is BreakerState.HALF_OPEN:
            self._probe_in_flight = False
            if succeeded:
                self._state = BreakerState.CLOSED
                self._outcomes.clear()
            else:
                self._open()
            return

        self._outcomes.append(succeeded)
        if len(self._outcomes) >= self._min_calls:
            errors = sum(not outcome for outcome in self._outcomes)
            if errors / len(self._outcomes) >= self._error_ratio:
                self._open()

    def release_probe(self) -> None:
        if self._state is BreakerState.HALF_OPEN:
            self._probe_in_flight = False

    def _open(self) -> None:
        self._state = BreakerState.OPEN
        self._opened_at = time.monotonic()
        self._probe_in_flight = False
