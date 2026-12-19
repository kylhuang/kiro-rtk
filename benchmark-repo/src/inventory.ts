import type { LineItem } from "./types.js";

export interface Reservation {
  readonly reservationId: string;
  readonly items: ReadonlyArray<{ readonly sku: string; readonly quantity: number }>;
  readonly status: "reserved" | "committed" | "released";
}

export class InventoryLedger {
  private readonly stock = new Map<string, number>();
  private readonly reservations = new Map<string, Reservation>();
  private seq = 0;

  constructor(initialStock: Record<string, number>) {
    for (const [sku, qty] of Object.entries(initialStock)) {
      if (!Number.isInteger(qty) || qty < 0) {
        throw new Error(`Invalid initial stock for ${sku}: ${qty}`);
      }
      this.stock.set(sku, qty);
    }
  }

  available(sku: string): number {
    return this.stock.get(sku) ?? 0;
  }

  reserve(items: readonly LineItem[]): Reservation {
    for (const item of items) {
      const avail = this.available(item.sku);
      if (avail < item.quantity) {
        throw new Error(`Insufficient stock for ${item.sku}: need ${item.quantity}, have ${avail}`);
      }
    }

    for (const item of items) {
      this.stock.set(item.sku, this.available(item.sku) - item.quantity);
    }

    this.seq += 1;
    const reservation: Reservation = {
      reservationId: `res_${String(this.seq).padStart(5, "0")}`,
      items: items.map((item) => ({ sku: item.sku, quantity: item.quantity })),
      status: "reserved"
    };
    this.reservations.set(reservation.reservationId, reservation);
    return reservation;
  }

  commit(reservationId: string): Reservation {
    const existing = this.reservations.get(reservationId);
    if (!existing) {
      throw new Error(`Unknown reservation: ${reservationId}`);
    }
    if (existing.status === "released") {
      throw new Error(`Cannot commit released reservation: ${reservationId}`);
    }
    const updated: Reservation = { ...existing, status: "committed" };
    this.reservations.set(reservationId, updated);
    return updated;
  }

  release(reservationId: string): Reservation {
    const existing = this.reservations.get(reservationId);
    if (!existing) {
      throw new Error(`Unknown reservation: ${reservationId}`);
    }
    if (existing.status !== "reserved") {
      return existing;
    }
    for (const item of existing.items) {
      this.stock.set(item.sku, this.available(item.sku) + item.quantity);
    }
    const updated: Reservation = { ...existing, status: "released" };
    this.reservations.set(reservationId, updated);
    return updated;
  }
}
