import { describe, expect, it } from "vitest";
import { formatReceipt } from "../src/formatter.js";
import { IdempotencyStore } from "../src/idempotency.js";
import { InventoryLedger } from "../src/inventory.js";
import { money } from "../src/money.js";
import { OrderService, type CheckoutResult } from "../src/orders.js";

describe("OrderService", () => {
  it("creates an order, reserves stock, and emits webhook event", () => {
    const service = new OrderService(
      new InventoryLedger({ "SKU-BOOK": 5 }),
      new IdempotencyStore<CheckoutResult>(60_000)
    );
    const result = service.checkout(
      {
        idempotencyKey: "idem-001",
        customerId: "cust_42",
        region: "TW",
        items: [{ sku: "SKU-BOOK", quantity: 2, unitPrice: money(500, "TWD") }]
      },
      1_700_000_000_000
    );

    expect(result.replayed).toBe(false);
    expect(result.order.orderId).toBe("ord_00001");
    expect(result.order.quote.total).toEqual(money(1050, "TWD"));
    expect(result.event.type).toBe("order.confirmed");
  });

  it("replays identical order for duplicate idempotencyKey without deducting stock twice", () => {
    const ledger = new InventoryLedger({ "SKU-BOOK": 5 });
    const service = new OrderService(ledger, new IdempotencyStore<CheckoutResult>(60_000));
    const req = {
      idempotencyKey: "idem-dup",
      customerId: "cust_42",
      region: "TW" as const,
      items: [{ sku: "SKU-BOOK", quantity: 2, unitPrice: money(500, "TWD") }]
    };

    const first = service.checkout(req, 1_700_000_000_000);
    const second = service.checkout(req, 1_700_000_005_000);
    expect(second.replayed).toBe(true);
    expect(second.order.orderId).toBe(first.order.orderId);
    expect(ledger.available("SKU-BOOK")).toBe(3);
  });

  it("fails checkout cleanly when inventory is insufficient", () => {
    const service = new OrderService(
      new InventoryLedger({ "SKU-RARE": 1 }),
      new IdempotencyStore<CheckoutResult>(60_000)
    );
    expect(() =>
      service.checkout(
        {
          idempotencyKey: "idem-fail",
          customerId: "cust_99",
          region: "US-CA",
          items: [{ sku: "SKU-RARE", quantity: 2, unitPrice: money(1000, "USD") }]
        },
        1_700_000_000_000
      )
    ).toThrow(/Insufficient stock/);
  });

  it("formats exact receipt indentation and trailing newline", () => {
    const service = new OrderService(
      new InventoryLedger({ "SKU-PEN": 10 }),
      new IdempotencyStore<CheckoutResult>(60_000)
    );
    const { order } = service.checkout(
      {
        idempotencyKey: "idem-rcpt",
        customerId: "cust_07",
        region: "US-CA",
        items: [{ sku: "SKU-PEN", quantity: 1, unitPrice: money(1000, "USD") }]
      },
      1_700_000_000_000
    );

    expect(formatReceipt(order)).toBe(
      [
        "ORDER ord_00001",
        "  customer: cust_07",
        "  subtotal: USD 10.00",
        "  discount: USD 0.00",
        "  tax:      USD 0.83",
        "  total:    USD 10.83",
        ""
      ].join("\n")
    );
  });
});
