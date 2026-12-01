# Mulla Python SDK

Official Python library for [Mulla](https://mulla.app): accept MTN Mobile Money and Airtel Money in Rwanda, send payouts, issue invoices and verify webhooks.

- Sync `MullaClient` and async `AsyncMullaClient` with the same API.
- Picks the sandbox or production server from your key.
- Adds an idempotency key to every payment and retries safely, so a retry can never charge twice.
- Typed models, enums and exceptions; `py.typed` included.
- Phone numbers normalised to `+250…` for you.
- One dependency: [httpx](https://www.python-httpx.org/).

## Table of contents

- [Requirements](#requirements)
- [Installation](#installation)
- [Quick start](#quick-start)
- [How Mulla payments work](#how-mulla-payments-work)
- [Guides](#guides): [charge a phone](#charge-a-phone-number) · [hosted checkout](#hosted-checkout) · [webhooks](#handle-webhooks) · [payouts](#send-a-payout) · [top up](#top-up-your-balance) · [invoices](#invoices) · [customers](#customers) · [lists](#list-and-filter) · [errors](#handle-errors) · [duplicates](#avoid-duplicate-payments) · [async](#async) · [testing](#test-your-integration) · [go live](#go-live-checklist)
- [Reference](#reference)
- [Troubleshooting](#troubleshooting)
- [Versioning](#versioning) · [Support](#support) · [Contributing](#contributing) · [License](#license)

## Requirements

- Python 3.9 or newer
- A Mulla secret key from the dashboard: `sk_test_…` for the sandbox, `sk_live_…` for production

## Installation

```bash
pip install mulla-payments
```

The import name is `mulla`.

## Quick start

```python
import os
from mulla import MullaClient

mulla = MullaClient(os.environ["MULLA_SECRET_KEY"])

charge = mulla.charges.initiate(
    provider="MTN_RW",
    amount=1500,
    phone_number="0788123456",  # becomes +250788123456
    reason="Order #1042",
)
print(charge.id, charge.status)  # ch_... PENDING
```

The customer approves the prompt on their phone. You learn the result from a [webhook](#handle-webhooks) or by polling:

```python
charge = mulla.charges.wait_for_final_status(charge.id)
if charge.is_successful():
    ...
```

The SDK never reads environment variables itself; pass the key explicitly.

## How Mulla payments work

**Payments finish later.** A mobile money payment is approved on the customer's phone, so every charge starts `PENDING` and becomes `SUCCESSFUL`, `FAILED` or `EXPIRED` a few seconds to minutes later.

**Two ways to collect:**

| | How | Use when |
|---|---|---|
| Direct charge | `charges.initiate(...)` sends the prompt to a number you collected | You have your own checkout form |
| Hosted checkout | `charges.create_checkout(...)` returns a Mulla page URL | You want Mulla to collect the number and network |

**Two ways to learn the result:** a signed webhook (`charge.success`, `charge.failed`, `charge.expired`), recommended, or polling with `wait_for_final_status()`.

**Test and live.** `sk_test_` keys use the sandbox (`https://mfs.kayko.dev`, no real money). `sk_live_` keys use production (`https://core.mulla.app`). The SDK picks the server from the key.

**Amounts, phones, field names.** Amounts are in RWF (no minor unit), so `1500` means 1,500 RWF. Phone numbers must be `+250…`; the SDK converts `0788…`, `788…` and `250788…` for you. Parameters use the API's snake_case field names.

## Guides

### Charge a phone number

```python
from mulla import MullaClient, Provider, provider_for_phone_number

phone = "0788123456"
charge = mulla.charges.initiate(
    provider=provider_for_phone_number(phone) or Provider.MTN_RW,
    amount=1500,
    phone_number=phone,
    reason="Order #1042",
    metadata={"order_id": "1042"},
)
```

Parameters can also be passed as a dict: `mulla.charges.initiate({"provider": "MTN_RW", ...})`.

### Hosted checkout

```python
session = mulla.charges.create_checkout(
    amount=5000,
    success_url="https://shop.example/thanks",
    cancel_url="https://shop.example/cart",
    reason="Order #1043",
)
redirect(session.checkout_url)
```

`checkout_url` and `token` are returned only when the session is created.

### Handle webhooks

Register your endpoint once and store the secret it returns:

```python
endpoint = mulla.webhook_endpoint.create("https://shop.example/mulla/webhook")
print(endpoint.secret)  # save as MULLA_WEBHOOK_SECRET; shown in full only now
```

Verify every delivery with the **raw** request body:

```python
from mulla import SignatureVerificationError, construct_event

try:
    event = construct_event(raw_body, headers, os.environ["MULLA_WEBHOOK_SECRET"])
except SignatureVerificationError:
    return 400

if event.type == "charge.success":
    mark_order_paid(event.object_id(), event.reference())
```

`WebhookProcessor` does verification, duplicate skipping and dispatch, and gives you the status code to answer. Wrapping it takes a few lines in any framework:

```python
from mulla import WebhookProcessor

processor = WebhookProcessor(
    os.environ["MULLA_WEBHOOK_SECRET"],
    on={
        "charge.success": lambda event: mark_paid(event.object_id()),
        "charge.failed": lambda event: mark_failed(event.object_id()),
    },
    is_duplicate=lambda event: already_processed(event.id),
)
```

**Flask**

```python
@app.post("/mulla/webhook")
def mulla_webhook():
    result = processor.process(request.get_data(), request.headers)
    return result.body, result.status
```

**Django**

```python
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST


@csrf_exempt
@require_POST
def mulla_webhook(request):
    result = processor.process(request.body, request.headers)
    return JsonResponse(result.body, status=result.status)
```

**FastAPI** (async listeners work with `process_async`)

```python
from fastapi import Request
from fastapi.responses import JSONResponse


@app.post("/mulla/webhook")
async def mulla_webhook(request: Request):
    result = await processor.process_async(await request.body(), request.headers)
    return JSONResponse(result.body, status_code=result.status)
```

Answer 2xx quickly. A 500 (a listener raised) makes Mulla retry the delivery, so make listeners idempotent with `event.id`.

### Send a payout

```python
payout = mulla.payouts.initiate(
    provider="AIRTEL_RW", amount=20000, phone_number="0731234567", reason="Supplier invoice 77"
)
payout = mulla.payouts.wait_for_final_status(payout.id)
```

### Top up your balance

```python
recharge = mulla.recharges.initiate(provider="MTN_RW", amount=100000, phone_number="0788123456")
```

### Invoices

```python
customer = mulla.customers.create(full_name="Aline Uwase", email="aline@example.com", phone="+250788123456")
invoice = mulla.invoices.create(
    customer={"id": customer.id},
    items=[{"name": "Consulting", "unit_price": 50000, "quantity": 2}],
    due_date="2026-12-31",
)
mulla.invoices.pay(invoice.id, provider="MTN_RW", phone_number="0788123456")
mulla.invoices.update_status(invoice.id, "CANCELLED")
```

### Customers

```python
mulla.customers.update(customer.id, full_name="Aline Uwase", city="Kigali")
mulla.customers.blacklist(customer.id)
```

### List and filter

Lists page through automatically:

```python
for charge in mulla.charges.list(status="SUCCESSFUL", start_date="2026-11-01"):
    print(charge.reference, charge.amount)

page = mulla.charges.list(limit=50)
page.data, page.total, page.has_more()
next_page = page.next_page()
```

### Handle errors

```python
from mulla import ApiError, APIConnectionError, InvalidRequestError, PermissionDeniedError

try:
    mulla.charges.initiate(provider="MTN_RW", amount=1500, phone_number="0788123456")
except InvalidRequestError as error:
    print(error.error_code, error.message, error.hint)  # VALIDATION_FAILED ...
except PermissionDeniedError as error:
    print(error.required_scope)  # e.g. CHARGES
except APIConnectionError as error:
    print("network problem; safe to retry:", not error.request_may_have_been_sent)
except ApiError as error:
    print(error.status_code, error.body)
```

`str(error)` reads like `[VALIDATION_FAILED] phone_number must be ... (One or more parameters are invalid. ...)`.

### Avoid duplicate payments

Every POST gets a random `x-idempotency-key`, reused across automatic retries. To make your own retries safe too, store a key with the order and pass it:

```python
mulla.charges.initiate(
    {"provider": "MTN_RW", "amount": 1500, "phone_number": "0788123456"},
    options={"idempotency_key": order.payment_key},  # a UUID you saved
)
```

Re-sending with the same key returns `IdempotencyError` instead of charging twice.

### Async

```python
from mulla import AsyncMullaClient

async with AsyncMullaClient(os.environ["MULLA_SECRET_KEY"]) as mulla:
    charge = await mulla.charges.initiate(provider="MTN_RW", amount=1500, phone_number="0788123456")
    async for invoice in await mulla.invoices.list(status="PAID"):
        ...
```

### Test your integration

Use an `sk_test_` key against the sandbox, or no network at all:

```python
from mulla import MullaClient
from mulla.testing import FakeTransport, WebhookSigner

fake = FakeTransport().push_json({"id": "ch_1", "status": "PENDING", "amount": 1500})
mulla = MullaClient("sk_test_abc_123", transport=fake, sleep=lambda s: None)

charge = mulla.charges.initiate(provider="MTN_RW", amount=1500, phone_number="0788123456")
assert fake.last_body()["phone_number"] == "+250788123456"

fake.push_error(400, "VALIDATION_FAILED", "amount must be positive")

signed = WebhookSigner.event("charge.success", {"charge": "ch_1"}, "whsec_test")
test_client.post("/mulla/webhook", data=signed.body, headers=signed.headers)  # your framework test client
```

The same `FakeTransport` works with `AsyncMullaClient`.

### Go-live checklist

- Switch to an `sk_live_` key, kept in a secret store and never in code.
- Register the production webhook URL and store its secret.
- Verify signatures on the raw body and answer 2xx fast.
- Treat webhooks as the source of truth, and make handlers idempotent with `event.id`.
- Save an idempotency key with each order.

## Reference

### Services

| Service | Methods |
|---|---|
| `charges` | `initiate`, `create_checkout`, `retrieve`, `list`, `wait_for_final_status` |
| `checkout` | `retrieve(id, token)`, `pay(id, token, provider=, phone_number=)`, `events_url` |
| `payouts` | `initiate`, `retrieve`, `list`, `wait_for_final_status` |
| `recharges` | `initiate`, `retrieve`, `list`, `wait_for_final_status` |
| `invoices` | `create`, `retrieve`, `list`, `update`, `update_status`, `list_payments`, `retrieve_payment`, `retrieve_public`, `pay`, `events_url` |
| `customers` | `create`, `retrieve`, `list`, `update`, `blacklist`, `whitelist` |
| `webhook_endpoint` | `create`, `retrieve`, `update`, `rotate_secret`, `test` |
| `reference_data` | `banks`, `bank_branches`, `countries`, `currencies`, `scopes` |

### Client options

| Option | Default | Notes |
|---|---|---|
| `api_key` | required | `sk_test_…` or `sk_live_…` |
| `environment` | from the key | `Environment.TEST` / `Environment.PRODUCTION`; must match the key |
| `base_url` | official host | HTTPS only (HTTP allowed for localhost) |
| `webhook_secret` | `None` | used by `client.webhooks()` |
| `webhook_url` | `None` | default for `webhook_endpoint.create()` |
| `timeout` / `connect_timeout` | `30` / `10` seconds | |
| `max_retries` | `2` | cannot be combined with `retry_strategy` |
| `lang` | `None` | `en`, `fr`, `rw`, `sw` |
| `device_id` | stable per key | UUID v4 |
| `app_info` | `None` | `{"name": "my-shop", "version": "1.4.0", "url": "https://…"}`, added to the User-Agent |
| `logger` | `None` | `logging.Logger` or `callable(level, message, context)`; never logs keys or bodies |
| `middleware` | `[]` | objects with `handle(request, next)` / `handle_async`, or functions |
| `transport` | httpx | anything with `send(request) -> Response` |
| `retry_strategy` | `ExponentialBackoff` | `should_retry()` + `delay()` |
| `environment_resolver` | `DefaultEnvironmentResolver` | `resolve_base_url(environment, configured)` |
| `sleep` | `time.sleep` | for tests |

Unknown options raise, with a hint for camelCase spellings (`baseUrl` → `base_url`).

### Per-request options

`options={"idempotency_key": "<uuid>", "lang": "fr", "timeout": 10, "headers": {...}}` on any method.

### Environment variables

The SDK reads none. Suggested names: `MULLA_SECRET_KEY`, `MULLA_WEBHOOK_SECRET`, and `MULLA_BASE_URL` for a non-default server.

### Statuses

| Enum | Values | Final |
|---|---|---|
| `ChargeStatus` / `RechargeStatus` | PENDING, SUCCESSFUL, FAILED, EXPIRED | SUCCESSFUL, FAILED, EXPIRED |
| `PayoutStatus` | PENDING, APPROVED, REJECTED, COMPLETED, FAILED, CANCELLED, SCHEDULED, EXPIRED | COMPLETED, FAILED, REJECTED, CANCELLED, EXPIRED |
| `InvoiceStatus` | ISSUED, PENDING, PAID, OVERDUE, CANCELLED | PAID, CANCELLED |
| `PaymentStatus` | PENDING, PROCESSING, SUCCESSFUL, FAILED, CANCELLED, EXPIRED | SUCCESSFUL, FAILED, CANCELLED, EXPIRED |

Every status enum has `is_final()` and `is_successful()`. Unknown future values become `None`; the raw value stays in `model.raw`.

### Webhook events

`charge.success`, `charge.failed`, `charge.expired`, `payout.success`, `payout.failed`, `invoice.paid`, `webhook.test`.

Mulla signs the raw body with HMAC-SHA512 in the `x-webhook-signature` header. The SDK also verifies the timestamped v2 scheme (`x-webhook-timestamp` + `x-webhook-signature-v2`, 5-minute tolerance) when present.

### Exceptions

| Exception | When |
|---|---|
| `InvalidArgumentError` | bad SDK input, raised before any request |
| `APIConnectionError` | network failure or timeout (`request_may_have_been_sent`) |
| `InvalidRequestError` | 400 |
| `AuthenticationError` | 401 |
| `PermissionDeniedError` | 403 (`required_scope`) |
| `NotFoundError` | 404 |
| `ConflictError` / `IdempotencyError` | 409 |
| `RateLimitError` | 429 (`retry_after`) |
| `ApiServerError` | 5xx |
| `SignatureVerificationError` | invalid webhook |

All derive from `MullaError`; API errors from `ApiError` (`status_code`, `error_code`, `message`, `hint`, `body`, `headers`, `raw_body`).

### Retry rules

Reads are retried on connection errors and 408, 429, 500, 502, 503, 504. Writes are retried on 429 and 503, or when the connection failed before the request was sent. Up to 2 retries with exponential backoff (0.5 s, 1 s, … max 8 s, with jitter), honouring a numeric `Retry-After`.

### Response objects

Models expose typed attributes (`charge.amount`, `charge.status`, `charge.created_at` as `datetime`) and keep the raw API data: `charge["reference"]`, `charge.get("new_field")`, `charge.to_dict()`.

### Security

- TLS is always verified, and redirects are never followed.
- The key is masked in `repr()`, and logs never include keys or bodies. Checkout tokens in URLs are redacted.
- Header values are checked for line breaks, so input can't inject headers.
- Webhook signatures are compared in constant time.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `AuthenticationError [API_KEY_ENVIRONMENT_MISMATCH]` | A test key against production, or the reverse. Remove a custom `base_url`. |
| `PermissionDeniedError [API_KEY_SCOPE_DENIED]` | Add `error.required_scope` to the key in the dashboard. |
| `InvalidRequestError [VALIDATION_FAILED]` | Check `error.body`. Unknown fields are rejected too. |
| `SignatureVerificationError: signature does not match` | Pass the raw body (`request.get_data()`, `request.body`, `await request.body()`), not parsed JSON, and the current endpoint secret. |
| A charge stays `PENDING` | The customer has not approved yet. Wait for the webhook, or use `wait_for_final_status()`. |

## Versioning

<!-- x-release-please-start-version -->
| Package | Version |
|---|---|
| mulla-payments | 0.1.0 |
<!-- x-release-please-end -->

The SDK follows semantic versioning. While it is 0.x, minor versions may change the API.

## Support

Open an issue on [GitHub](https://github.com/kaykorw/mulla-python-sdk/issues), or contact Mulla support from your dashboard.

## Contributing

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
ruff check . && ruff format --check . && mypy && pytest
```

Use [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`…); releases are cut by release-please. Behaviour must stay the same as the other Mulla SDKs (PHP, Node, Dart).

## License

MIT
