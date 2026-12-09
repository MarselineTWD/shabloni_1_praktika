from __future__ import annotations

import asyncio
import os

from fastapi import FastAPI, HTTPException, Query

app = FastAPI(title="Локальная заглушка склада", docs_url=None, redoc_url=None)

_stock = {"P-42": 10, "P-43": 2}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "работает"}


@app.get("/v1/parts/{sku}/availability")
async def get_availability(sku: str, quantity: int = Query(...)) -> dict[str, object]:
    mode = os.getenv("WAREHOUSE_STUB_MODE", "normal").strip().lower()
    delay = max(0.0, float(os.getenv("WAREHOUSE_STUB_DELAY", "0")))

    if delay:
        await asyncio.sleep(delay)
    if mode == "unavailable":
        raise HTTPException(status_code=503, detail="Склад временно недоступен")
    if mode not in {"normal", "unavailable"}:
        raise HTTPException(status_code=500, detail="Неизвестный режим заглушки склада")
    if quantity <= 0:
        raise HTTPException(status_code=400, detail="Количество должно быть больше нуля")
    if sku not in _stock:
        raise HTTPException(status_code=404, detail="Неизвестный артикул запчасти")

    return {
        "sku": sku,
        "quantity": quantity,
        "available": _stock[sku] >= quantity,
    }
