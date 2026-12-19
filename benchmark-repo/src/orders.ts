import { IdempotencyStore } from "./idempotency.js";
import { InventoryLedger } from "./inventory.js";
import { buildPricingQuote } from "./pricing.js";
import type { OrderRecord, OrderRequest, WebhookEvent } from "./types.js";
import { buildOrderConfirmedEvent } from "./webhook.js";

export interface CheckoutResult {
  readonly order: OrderRecord;
  readonly event: WebhookEvent;
  readonly replayed: boolean;
}

export class OrderService {
  private readonly ledger: InventoryLedger;
  private readonly idem: IdempotencyStore<CheckoutResult>;
  private seq = 0;

  constructor(ledger: InventoryLedger, idem: IdempotencyStore<CheckoutResult>) {
    this.ledger = ledger;
    this.idem = idem;
  }

  checkout(request: OrderRequest, nowMs: number): CheckoutResult {
    const cached = this.idem.get(request.idempotencyKey, nowMs);
    if (cached) {
      return { ...cached, replayed: true };
    }

    const quote = buildPricingQuote(request.items, request.region, request.coupon);
    const reservation = this.ledger.reserve(request.items);

    try {
      this.ledger.commit(reservation.reservationId);
      this.seq += 1;
      const order: OrderRecord = {
        orderId: `ord_${String(this.seq).padStart(5, "0")}`,
        idempotencyKey: request.idempotencyKey,
        customerId: request.customerId,
        reservationId: reservation.reservationId,
        quote,
        status: "confirmed",
        createdAtMs: nowMs
      };
      const event = buildOrderConfirmedEvent(order);
      const result: CheckoutResult = { order, event, replayed: false };
      this.idem.set(request.idempotencyKey, result, nowMs);
      return result;
    } catch (error) {
      this.ledger.release(reservation.reservationId);
      throw error;
    }
  }
}
