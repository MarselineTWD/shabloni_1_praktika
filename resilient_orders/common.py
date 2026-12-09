
from __future__ import annotations

import os
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class AvailabilityStatus(StrEnum):
    IN_STOCK = "в_наличии"
    OUT_OF_STOCK = "не_хватает"
    UNKNOWN = "неизвестно"


class UnknownReason(StrEnum):
    TIMEOUT = "таймаут"
    UNAVAILABLE = "недоступен"
    CIRCUIT_OPEN = "цепь_разомкнута"
    OVERLOADED = "перегрузка"


class Availability(BaseModel):
    sku: str
    quantity: int
    status: AvailabilityStatus
    available: bool | None
    reason: UnknownReason | None = None
    retry_after_seconds: float | None = None


class Order(BaseModel):
    model_config = ConfigDict(frozen=True)

    number: str
    status: str
    description: str
    parts: list[dict[str, str | int]] = Field(default_factory=list)


@dataclass(frozen=True, slots=True)
class Settings:
    warehouse_base_url: str = "http://localhost:8081"
    connect_timeout: float = 0.3
    read_timeout: float = 0.8
    availability_budget: float = 2.5
    availability_attempts: int = 2
    retry_backoff: float = 0.1
    retry_jitter: float = 0.05
    warehouse_max_concurrency: int = 10
    bulkhead_wait: float = 0.1
    breaker_window: int = 20
    breaker_min_calls: int = 5
    breaker_error_ratio: float = 0.5
    breaker_open_seconds: float = 10.0

    @classmethod
    def from_env(cls) -> "Settings":
        defaults = cls()
        return cls(
            warehouse_base_url=os.getenv(
                "WAREHOUSE_BASE_URL", defaults.warehouse_base_url
            ).rstrip("/"),
            connect_timeout=_positive_float("WAREHOUSE_CONNECT_TIMEOUT", defaults.connect_timeout),
            read_timeout=_positive_float("WAREHOUSE_READ_TIMEOUT", defaults.read_timeout),
            availability_budget=_positive_float("AVAILABILITY_BUDGET", defaults.availability_budget),
            availability_attempts=_positive_int("AVAILABILITY_ATTEMPTS", defaults.availability_attempts),
            retry_backoff=_positive_float("RETRY_BACKOFF", defaults.retry_backoff),
            retry_jitter=_nonnegative_float("RETRY_JITTER", defaults.retry_jitter),
            warehouse_max_concurrency=_positive_int(
                "WAREHOUSE_MAX_CONCURRENCY", defaults.warehouse_max_concurrency
            ),
            bulkhead_wait=_nonnegative_float("BULKHEAD_WAIT", defaults.bulkhead_wait),
            breaker_window=_positive_int("BREAKER_WINDOW", defaults.breaker_window),
            breaker_min_calls=_positive_int("BREAKER_MIN_CALLS", defaults.breaker_min_calls),
            breaker_error_ratio=_ratio("BREAKER_ERROR_RATIO", defaults.breaker_error_ratio),
            breaker_open_seconds=_positive_float(
                "BREAKER_OPEN_SECONDS", defaults.breaker_open_seconds
            ),
        )


def _positive_float(name: str, default: float) -> float:
    value = float(os.getenv(name, default))
    if value <= 0:
        raise ValueError(f"Значение {name} должно быть больше нуля")
    return value


def _nonnegative_float(name: str, default: float) -> float:
    value = float(os.getenv(name, default))
    if value < 0:
        raise ValueError(f"Значение {name} не может быть отрицательным")
    return value


def _positive_int(name: str, default: int) -> int:
    value = int(os.getenv(name, default))
    if value <= 0:
        raise ValueError(f"Значение {name} должно быть больше нуля")
    return value


def _ratio(name: str, default: float) -> float:
    value = float(os.getenv(name, default))
    if not 0 < value <= 1:
        raise ValueError(f"Значение {name} должно быть в диапазоне (0, 1]")
    return value
