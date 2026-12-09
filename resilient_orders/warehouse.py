from __future__ import annotations

import asyncio
import logging
import random

import httpx

from common import Availability, AvailabilityStatus, Settings, UnknownReason
from resilience import BreakerState, Bulkhead, CircuitBreaker, Deadline, SlotBusy

logger = logging.getLogger(__name__)


class UnknownSku(Exception):
    pass


class WarehouseContractError(Exception):
    pass


class WarehouseClient:
    def __init__(self, client: httpx.AsyncClient, settings: Settings) -> None:
        self._client = client
        self._settings = settings
        self._bulkhead = Bulkhead(
            settings.warehouse_max_concurrency, settings.bulkhead_wait
        )
        self._breaker = CircuitBreaker(
            window=settings.breaker_window,
            min_calls=settings.breaker_min_calls,
            error_ratio=settings.breaker_error_ratio,
            open_seconds=settings.breaker_open_seconds,
        )

    @property
    def breaker_state(self) -> BreakerState:
        return self._breaker.state

    async def availability(self, sku: str, quantity: int) -> Availability:
        deadline = Deadline(self._settings.availability_budget)
        last_reason = UnknownReason.UNAVAILABLE
        try:
            async with asyncio.timeout(self._settings.availability_budget):
                for attempt in range(self._settings.availability_attempts):
                    if not self._breaker.allow():
                        return self._unknown(sku, quantity, UnknownReason.CIRCUIT_OPEN)

                    try:
                        async with self._bulkhead.slot():
                            response = await self._client.get(
                                f"/v1/parts/{sku}/availability",
                                params={"quantity": quantity},
                            )
                    except SlotBusy:
                        self._breaker.release_probe()
                        return self._unknown(sku, quantity, UnknownReason.OVERLOADED)
                    except httpx.TimeoutException:
                        self._breaker.record(False)
                        last_reason = UnknownReason.TIMEOUT
                    except httpx.RequestError:
                        self._breaker.record(False)
                        last_reason = UnknownReason.UNAVAILABLE
                    except asyncio.CancelledError:
                        self._breaker.release_probe()
                        raise
                    else:
                        result = self._interpret(response, sku, quantity)
                        if isinstance(result, Availability):
                            self._breaker.record(True)
                            return result
                        if isinstance(result, UnknownSku):
                            self._breaker.record(True)
                            raise result
                        if isinstance(result, WarehouseContractError):
                            self._breaker.record(False)
                            raise result
                        last_reason = UnknownReason.UNAVAILABLE
                        self._breaker.record(False)

                    if attempt + 1 >= self._settings.availability_attempts:
                        break
                    delay = self._settings.retry_backoff * (2**attempt)
                    delay += random.uniform(0, self._settings.retry_jitter)
                    if not deadline.enough_for(delay + 0.05):
                        break
                    logger.warning("Временный сбой склада для артикула %s; повтор запроса", sku)
                    await asyncio.sleep(delay)
        except TimeoutError:
            self._breaker.record(False)
            return self._unknown(sku, quantity, UnknownReason.TIMEOUT)
        except UnknownSku:
            raise
        except WarehouseContractError:
            raise
        return self._unknown(sku, quantity, last_reason)

    def _interpret(
        self, response: httpx.Response, sku: str, quantity: int
    ) -> Availability | UnknownSku | WarehouseContractError | None:
        if response.status_code == 404:
            return UnknownSku(sku)
        if response.status_code == 400:
            return WarehouseContractError("Склад отклонил запрос с кодом HTTP 400")
        if response.status_code == 200:
            try:
                payload = response.json()
            except ValueError:
                return WarehouseContractError("Склад вернул некорректный JSON")
            if not isinstance(payload, dict) or type(payload.get("available")) is not bool:
                return WarehouseContractError(
                    "Ответ склада должен содержать логическое поле 'available'"
                )
            if payload.get("sku") != sku:
                return WarehouseContractError("В ответе склада отсутствует артикул или он не совпадает с запросом")
            if type(payload.get("quantity")) is not int or payload["quantity"] != quantity:
                return WarehouseContractError(
                    "В ответе склада отсутствует количество или оно не совпадает с запросом"
                )
            available = payload["available"]
            return Availability(
                sku=sku,
                quantity=quantity,
                status=(
                    AvailabilityStatus.IN_STOCK
                    if available
                    else AvailabilityStatus.OUT_OF_STOCK
                ),
                available=available,
            )
        if response.status_code == 503 or response.status_code >= 500:
            return None
        return WarehouseContractError(
            f"Неожиданный код HTTP от склада: {response.status_code}"
        )

    @staticmethod
    def _unknown(sku: str, quantity: int, reason: UnknownReason) -> Availability:
        return Availability(
            sku=sku,
            quantity=quantity,
            status=AvailabilityStatus.UNKNOWN,
            available=None,
            reason=reason,
        )
