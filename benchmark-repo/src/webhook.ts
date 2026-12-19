import { createHmac, timingSafeEqual } from "node:crypto";
import type { OrderRecord, WebhookEvent } from "./types.js";

export function buildOrderConfirmedEvent(order: OrderRecord): WebhookEvent {
  return {
    id: `evt_${order.orderId}`,
    type: "order.confirmed",
    createdAtIso: new Date(order.createdAtMs).toISOString(),
    data: {
      orderId: order.orderId,
      customerId: order.customerId,
      reservationId: order.reservationId,
      totalMinor: order.quote.total.amountMinor,
      currency: order.quote.total.currency
    }
  };
}

export function signWebhookPayload(payload: string, secret: string, timestampSec: number): string {
  const canonical = `${timestampSec}.${payload}`;
  const digest = createHmac("sha256", secret).update(canonical, "utf8").digest("hex");
  return `t=${timestampSec},v1=${digest}`;
}

export function verifyWebhookSignature(
  payload: string,
  header: string,
  secret: string,
  nowSec: number,
  toleranceSec = 300
): boolean {
  const parts = Object.fromEntries(
    header.split(",").map((segment) => {
      const idx = segment.indexOf("=");
      return idx === -1 ? ["", ""] : [segment.slice(0, idx), segment.slice(idx + 1)];
    })
  );
  const tsRaw = parts["t"];
  const sigHex = parts["v1"];
  if (!tsRaw || !sigHex) {
    return false;
  }
  const timestampSec = Number(tsRaw);
  if (!Number.isInteger(timestampSec)) {
    return false;
  }
  if (Math.abs(nowSec - timestampSec) > toleranceSec) {
    return false;
  }
  const expected = signWebhookPayload(payload, secret, timestampSec).split("v1=")[1] ?? "";
  const a = Buffer.from(sigHex, "utf8");
  const b = Buffer.from(expected, "utf8");
  if (a.length !== b.length) {
    return false;
  }
  return timingSafeEqual(a, b);
}
