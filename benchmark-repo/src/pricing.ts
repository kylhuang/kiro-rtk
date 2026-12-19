import { addMoney, money, multiplyMoney, subtractMoney } from "./money.js";
import type { Coupon, Currency, LineItem, Money, OrderRequest, PricingQuote } from "./types.js";

const TAX_RATE_BY_REGION: Record<OrderRequest["region"], number> = {
  "US-CA": 0.0825,
  "US-NY": 0.08875,
  "EU-DE": 0.19,
  TW: 0.05,
  JP: 0.1
};

export function computeSubtotal(items: readonly LineItem[]): Money {
  if (items.length === 0) {
    throw new Error("Order must contain at least one line item");
  }
  const firstItem = items[0];
  if (!firstItem) {
    throw new Error("Order must contain at least one line item");
  }
  const currency: Currency = firstItem.unitPrice.currency;
  let total = money(0, currency);
  for (const item of items) {
    if (!Number.isInteger(item.quantity) || item.quantity <= 0) {
      throw new Error(`Invalid quantity for SKU ${item.sku}: ${item.quantity}`);
    }
    total = addMoney(total, multiplyMoney(item.unitPrice, item.quantity));
  }
  return total;
}

export function computeDiscount(subtotal: Money, coupon?: Coupon): Money {
  if (!coupon || subtotal.amountMinor < coupon.minSubtotalMinor) {
    return money(0, subtotal.currency);
  }
  const rawMinor =
    coupon.kind === "percent"
      ? Math.round((subtotal.amountMinor * coupon.value) / 100)
      : coupon.value;
  const capped =
    coupon.maxDiscountMinor !== undefined ? Math.min(rawMinor, coupon.maxDiscountMinor) : rawMinor;
  const clamped = Math.max(0, Math.min(capped, subtotal.amountMinor));
  return money(clamped, subtotal.currency);
}

export function computeTax(taxable: Money, region: OrderRequest["region"]): Money {
  const rate = TAX_RATE_BY_REGION[region];
  return multiplyMoney(taxable, rate);
}

export function buildPricingQuote(
  items: readonly LineItem[],
  region: OrderRequest["region"],
  coupon?: Coupon
): PricingQuote {
  const subtotal = computeSubtotal(items);
  const discount = computeDiscount(subtotal, coupon);
  const taxable = subtractMoney(subtotal, discount);
  const tax = computeTax(taxable, region);
  const total = addMoney(taxable, tax);
  return { subtotal, discount, tax, total };
}
