#!/usr/bin/env python3
"""Generate deterministic noisy log and webhook JSON fixtures for T5."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOGS_DIR = ROOT / "logs"
FIXTURES_DIR = ROOT / "fixtures"

START_TIME = datetime(2026, 11, 15, 8, 0, 0, tzinfo=timezone.utc)
REGIONS = ["US-CA", "US-NY", "EU-DE", "TW", "JP"]
SKUS = ["SKU-BOOK", "SKU-PEN", "SKU-MUG", "SKU-BAG", "SKU-LAMP"]


def generate_checkout_log() -> Path:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    out = LOGS_DIR / "checkout.log"
    lines: list[str] = []

    for i in range(2400):
        ts = (START_TIME + timedelta(seconds=i * 2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        region = REGIONS[i % len(REGIONS)]
        sku = SKUS[i % len(SKUS)]
        order_id = f"ord_{i + 1:05d}"

        if i == 1742:
            # Planted single root-cause anomaly buried inside 2,400 noisy lines
            lines.append(
                f"{ts} level=ERROR service=orderflow-api trace_id=tr_anom_1742 "
                f"order_id={order_id} region=EU-DE sku=SKU-LAMP "
                f'error="CurrencyMismatchError: expected EUR got USD in coupon.maxDiscountMinor" '
                f"retry=3 http_status=500 latency_ms=812"
            )
        elif i % 37 == 0:
            lines.append(
                f"{ts} level=WARN service=orderflow-api trace_id=tr_{i:05d} "
                f"order_id={order_id} region={region} sku={sku} "
                f"msg=idempotency_replay cache=hit latency_ms={12 + (i % 7)}"
            )
        elif i % 11 == 0:
            lines.append(
                f"{ts} level=INFO service=webhook-dispatcher trace_id=tr_{i:05d} "
                f"event=order.confirmed order_id={order_id} region={region} "
                f"http_status=200 attempt=1 latency_ms={45 + (i % 19)}"
            )
        else:
            lines.append(
                f"{ts} level=INFO service=orderflow-api trace_id=tr_{i:05d} "
                f"order_id={order_id} region={region} sku={sku} "
                f"msg=checkout_confirmed http_status=200 latency_ms={21 + (i % 15)}"
            )

    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def generate_webhooks_json() -> Path:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    out = FIXTURES_DIR / "webhooks.json"
    events = []
    for i in range(120):
        ts = (START_TIME + timedelta(minutes=i)).strftime("%Y-%m-%dT%H:%M:%SZ")
        region = REGIONS[i % len(REGIONS)]
        currency = "EUR" if region == "EU-DE" else ("JPY" if region == "JP" else ("TWD" if region == "TW" else "USD"))
        status = "failed" if i == 87 else "delivered"
        error_detail = (
            {
                "code": "SIGNATURE_EXPIRED",
                "clockSkewSec": 418,
                "endpoint": "https://hooks.merchant.example/orders"
            }
            if i == 87
            else None
        )
        events.append(
            {
                "id": f"evt_{i + 1:05d}",
                "type": "order.failed" if i == 87 else "order.confirmed",
                "createdAtIso": ts,
                "delivery": {
                    "status": status,
                    "attempts": 4 if i == 87 else 1,
                    "lastHttpStatus": 401 if i == 87 else 200,
                    "error": error_detail
                },
                "data": {
                    "orderId": f"ord_{i + 1:05d}",
                    "customerId": f"cust_{(i % 17) + 1:02d}",
                    "region": region,
                    "currency": currency,
                    "totalMinor": 1500 + (i % 9) * 250,
                    "metadata": {
                        "source": "checkout-web",
                        "schemaVersion": "2026-10-01",
                        "retryPolicy": "exponential-backoff"
                    }
                }
            }
        )

    payload = {"schema": "orderflow.webhook.batch.v1", "count": len(events), "events": events}
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return out


def main() -> int:
    log_path = generate_checkout_log()
    json_path = generate_webhooks_json()
    print(f"Generated {log_path} ({sum(1 for _ in log_path.open())} lines)")
    print(f"Generated {json_path} ({json_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
