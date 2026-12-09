
from __future__ import annotations

from contextlib import asynccontextmanager
import re
from typing import AsyncIterator

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from dotenv import load_dotenv

from common import Availability, Order, Settings
from warehouse import UnknownSku, WarehouseClient, WarehouseContractError

load_dotenv()

ORDERS: dict[str, Order] = {
    "427": Order(
        number="427",
        status="ожидает_запчастей",
        description="Ремонт скважины P-42",
        parts=[{"sku": "P-42", "quantity": 3}],
    )
}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings.from_env()
    timeout = httpx.Timeout(
        connect=settings.connect_timeout,
        read=settings.read_timeout,
        write=settings.read_timeout,
        pool=settings.connect_timeout,
    )
    async with httpx.AsyncClient(
        base_url=settings.warehouse_base_url,
        timeout=timeout,
    ) as client:
        app.state.warehouse = WarehouseClient(client, settings)
        yield


app = FastAPI(
    title="Сервис заявок",
    version="1.0.0",
    description="Просмотр заявок и отказоустойчивая проверка наличия запчастей.",
    lifespan=lifespan,
)


@app.get("/health/live", tags=["Состояние сервиса"], summary="Проверка работы процесса")
async def live() -> dict[str, str]:
    return {"status": "работает"}


@app.get("/health/ready", tags=["Состояние сервиса"], summary="Проверка готовности сервиса")
async def ready(request: Request) -> dict[str, str]:
    if not hasattr(request.app.state, "warehouse"):
        raise HTTPException(status_code=503, detail="Сервис не инициализирован")
    return {"status": "готов"}


@app.get(
    "/api/v1/parts/{sku}/availability",
    response_model=Availability,
    summary="Проверить наличие запчасти",
)
async def check_availability(
    sku: str,
    request: Request,
    quantity: str | None = Query(default=None),
) -> Availability:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", sku):
        raise HTTPException(status_code=400, detail="Некорректный артикул запчасти")
    try:
        parsed_quantity = int(quantity) if quantity is not None else 0
    except ValueError:
        parsed_quantity = 0
    if parsed_quantity <= 0:
        raise HTTPException(status_code=400, detail="Количество должно быть больше нуля")

    warehouse: WarehouseClient = request.app.state.warehouse
    try:
        return await warehouse.availability(sku, parsed_quantity)
    except UnknownSku as exc:
        raise HTTPException(status_code=404, detail=f"Артикул {sku} не найден на складе") from exc
    except WarehouseContractError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get(
    "/api/v1/orders/{number}",
    response_model=Order,
    summary="Посмотреть заявку по номеру",
)
async def get_order(number: str) -> Order:
    order = ORDERS.get(number)
    if order is None:
        raise HTTPException(status_code=404, detail="Заявка не найдена")
    return order
