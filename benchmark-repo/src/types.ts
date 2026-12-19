export type Currency = "USD" | "EUR" | "JPY" | "TWD";

export interface Money {
  readonly amountMinor: number;
  readonly currency: Currency;
}

export interface LineItem {
  readonly sku: string;
  readonly quantity: number;
  readonly unitPrice: Money;
}

export interface Coupon {
  readonly code: string;
  readonly kind: "percent" | "fixed";
  readonly value: number;
  readonly minSubtotalMinor: number;
  readonly maxDiscountMinor?: number;
}

export interface PricingQuote {
  readonly subtotal: Money;
  readonly discount: Money;
  readonly tax: Money;
  readonly total: Money;
}

export interface OrderRequest {
  readonly idempotencyKey: string;
  readonly customerId: string;
  readonly region: "US-CA" | "US-NY" | "EU-DE" | "TW" | "JP";
  readonly items: readonly LineItem[];
  readonly coupon?: Coupon;
}

export interface OrderRecord {
  readonly orderId: string;
  readonly idempotencyKey: string;
  readonly customerId: string;
  readonly reservationId: string;
  readonly quote: PricingQuote;
  readonly status: "confirmed";
  readonly createdAtMs: number;
}

export interface WebhookEvent {
  readonly id: string;
  readonly type: "order.confirmed" | "order.failed" | "inventory.low";
  readonly createdAtIso: string;
  readonly data: Record<string, unknown>;
}
