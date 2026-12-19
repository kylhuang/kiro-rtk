import { describe, expect, it } from "vitest";
import { money } from "../src/money.js";
import { buildPricingQuote, computeDiscount, computeSubtotal, computeTax } from "../src/pricing.js";
import type { Coupon, LineItem, OrderRequest } from "../src/types.js";

const ITEMS: LineItem[] = [
  { sku: "SKU-A", quantity: 2, unitPrice: money(1500, "USD") },
  { sku: "SKU-B", quantity: 1, unitPrice: money(2000, "USD") }
];

describe("pricing", () => {
  it("computes subtotal across multiple items", () => {
    expect(computeSubtotal(ITEMS)).toEqual(money(5000, "USD"));
  });

  it("rejects empty item list", () => {
    expect(() => computeSubtotal([])).toThrow(/at least one/);
  });

  it("rejects non-positive quantity", () => {
    expect(() => computeSubtotal([{ sku: "SKU-X", quantity: 0, unitPrice: money(100, "USD") }])).toThrow(/Invalid quantity/);
  });

  it("returns zero discount without coupon", () => {
    expect(computeDiscount(money(5000, "USD"))).toEqual(money(0, "USD"));
  });

  it("ignores coupon below minimum subtotal", () => {
    const coupon: Coupon = { code: "MIN60", kind: "fixed", value: 500, minSubtotalMinor: 6000 };
    expect(computeDiscount(money(5000, "USD"), coupon)).toEqual(money(0, "USD"));
  });

  it("caps percentage discount at maxDiscountMinor", () => {
    const coupon: Coupon = { code: "SAVE20", kind: "percent", value: 20, minSubtotalMinor: 1000, maxDiscountMinor: 700 };
    expect(computeDiscount(money(5000, "USD"), coupon)).toEqual(money(700, "USD"));
  });

  it("clamps fixed discount to subtotal", () => {
    const coupon: Coupon = { code: "HUGE", kind: "fixed", value: 9999, minSubtotalMinor: 0 };
    expect(computeDiscount(money(5000, "USD"), coupon)).toEqual(money(5000, "USD"));
  });

  it.each<[OrderRequest["region"], number]>([
    ["US-CA", 413],
    ["US-NY", 444],
    ["EU-DE", 950],
    ["TW", 250],
    ["JP", 500]
  ])("computes tax for region %s", (region, expectedTax) => {
    expect(computeTax(money(5000, "USD"), region)).toEqual(money(expectedTax, "USD"));
  });

  it("builds complete quote with coupon and tax", () => {
    const coupon: Coupon = { code: "TEN", kind: "percent", value: 10, minSubtotalMinor: 1000 };
    const quote = buildPricingQuote(ITEMS, "JP", coupon);
    expect(quote.subtotal).toEqual(money(5000, "USD"));
    expect(quote.discount).toEqual(money(500, "USD"));
    expect(quote.tax).toEqual(money(450, "USD"));
    expect(quote.total).toEqual(money(4950, "USD"));
  });
});
