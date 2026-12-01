"""Async payments and webhooks with FastAPI.

pip install fastapi uvicorn
MULLA_SECRET_KEY=sk_test_... MULLA_WEBHOOK_SECRET=... uvicorn examples.async_fastapi:app
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from mulla import AsyncMullaClient, Event, WebhookProcessor

mulla = AsyncMullaClient(os.environ["MULLA_SECRET_KEY"])


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    await mulla.aclose()


app = FastAPI(lifespan=lifespan)


async def on_paid(event: Event) -> None:
    charge = await mulla.charges.retrieve(event.object_id() or "")
    print("Paid:", charge.id, charge.amount)


processor = WebhookProcessor(os.environ["MULLA_WEBHOOK_SECRET"], on={"charge.success": on_paid})


@app.post("/pay")
async def pay(phone: str, amount: int) -> dict[str, object]:
    charge = await mulla.charges.initiate(provider="MTN_RW", amount=amount, phone_number=phone)
    return {"id": charge.id, "status": charge.status}


@app.post("/mulla/webhook")
async def mulla_webhook(request: Request) -> JSONResponse:
    result = await processor.process_async(await request.body(), request.headers)
    return JSONResponse(result.body, status_code=result.status)
