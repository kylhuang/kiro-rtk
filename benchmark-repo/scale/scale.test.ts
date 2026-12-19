import { describe, expect, it } from "vitest";
import { IdempotencyStore } from "../src/idempotency.js";
import { InventoryLedger } from "../src/inventory.js";
import { addMoney, formatMoney, money, multiplyMoney, subtractMoney } from "../src/money.js";
import { buildPricingQuote, computeDiscount, computeTax } from "../src/pricing.js";
import type { OrderRequest } from "../src/types.js";
import { signWebhookPayload, verifyWebhookSignature } from "../src/webhook.js";

const REGIONS: OrderRequest["region"][] = ["US-CA", "US-NY", "EU-DE", "TW", "JP"];
const MATRIX = Array.from({ length: 120 }, (_, i) => ({
  idx: i + 1,
  amount: 500 + (i % 40) * 125,
  qty: (i % 5) + 1,
  region: REGIONS[i % REGIONS.length] ?? "US-CA"
}));

describe("scale suite: money arithmetic (120 cases)", () => {
  it.each(MATRIX)("adds and subtracts round-trip #$idx ($amount USD)", ({ amount, qty }) => {
    const base = money(amount, "USD");
    const delta = money(qty * 17, "USD");
    expect(subtractMoney(addMoney(base, delta), delta)).toEqual(base);
    expect(multiplyMoney(base, 1)).toEqual(base);
    expect(formatMoney(base).startsWith("USD ")).toBe(true);
  });
});

describe("scale suite: pricing and tax matrix (120 cases)", () => {
  it.each(MATRIX)("computes stable quote #$idx ($region)", ({ amount, qty, region }) => {
    const quote = buildPricingQuote(
      [{ sku: `SKU-${qty}`, quantity: qty, unitPrice: money(amount, "USD") }],
      region
    );
    expect(quote.subtotal.amountMinor).toBe(amount * qty);
    expect(quote.discount.amountMinor).toBe(0);
    expect(quote.tax).toEqual(computeTax(quote.subtotal, region));
    expect(quote.total.amountMinor).toBe(quote.subtotal.amountMinor + quote.tax.amountMinor);
    expect(computeDiscount(quote.subtotal)).toEqual(money(0, "USD"));
  });
});

describe("scale suite: idempotency, inventory, and webhooks (120 cases)", () => {
  it.each(MATRIX)("runs end-to-end invariant #$idx", ({ idx, amount, qty }) => {
    const store = new IdempotencyStore<number>(10_000);
    store.set(`k-${idx}`, amount, 1000);
    expect(store.get(`k-${idx}`, 1099)).toBe(amount);

    const ledger = new InventoryLedger({ [`SKU-${idx}`]: qty + 2 });
    const res = ledger.reserve([{ sku: `SKU-${idx}`, quantity: qty, unitPrice: money(amount, "USD") }]);
    ledger.commit(res.reservationId);
    expect(ledger.available(`SKU-${idx}`)).toBe(2);

    const payload = JSON.stringify({ id: `evt_${idx}`, amount });
    const header = signWebhookPayload(payload, "whsec_scale", 1_700_000_000);
    expect(verifyWebhookSignature(payload, header, "whsec_scale", 1_700_000_050)).toBe(true);
  });
});
