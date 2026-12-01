"""Receive Mulla webhooks with Flask.

pip install flask
MULLA_WEBHOOK_SECRET=... flask --app examples/webhook_flask run
"""

from __future__ import annotations

import os

from flask import Flask, request

from mulla import Event, WebhookProcessor

app = Flask(__name__)
processed: set[str] = set()  # use your database in production


def charge_succeeded(event: Event) -> None:
    print("Paid:", event.object_id(), event.reference(), event.amount())
    processed.add(event.id)


def charge_failed(event: Event) -> None:
    print("Failed:", event.object_id(), event.status())
    processed.add(event.id)


processor = WebhookProcessor(
    os.environ["MULLA_WEBHOOK_SECRET"],
    on={"charge.success": charge_succeeded, "charge.failed": charge_failed, "charge.expired": charge_failed},
    is_duplicate=lambda event: event.id in processed,
)


@app.post("/mulla/webhook")
def mulla_webhook() -> tuple[dict[str, object], int]:
    result = processor.process(request.get_data(), request.headers)
    return result.body, result.status
