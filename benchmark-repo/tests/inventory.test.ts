import { describe, expect, it } from "vitest";
import { InventoryLedger } from "../src/inventory.js";
import { money } from "../src/money.js";

describe("InventoryLedger", () => {
  it("rejects negative initial stock", () => {
    expect(() => new InventoryLedger({ "SKU-1": -1 })).toThrow(/Invalid initial stock/);
  });

  it("reserves and deducts stock atomically", () => {
    const ledger = new InventoryLedger({ "SKU-1": 10, "SKU-2": 5 });
    const res = ledger.reserve([
      { sku: "SKU-1", quantity: 3, unitPrice: money(100, "USD") },
      { sku: "SKU-2", quantity: 2, unitPrice: money(200, "USD") }
    ]);
    expect(res.reservationId).toBe("res_00001");
    expect(ledger.available("SKU-1")).toBe(7);
    expect(ledger.available("SKU-2")).toBe(3);
  });

  it("leaves stock untouched when one SKU is insufficient", () => {
    const ledger = new InventoryLedger({ "SKU-1": 10, "SKU-2": 1 });
    expect(() =>
      ledger.reserve([
        { sku: "SKU-1", quantity: 3, unitPrice: money(100, "USD") },
        { sku: "SKU-2", quantity: 2, unitPrice: money(200, "USD") }
      ])
    ).toThrow(/Insufficient stock/);
    expect(ledger.available("SKU-1")).toBe(10);
    expect(ledger.available("SKU-2")).toBe(1);
  });

  it("releases reserved stock back to available inventory", () => {
    const ledger = new InventoryLedger({ "SKU-1": 4 });
    const res = ledger.reserve([{ sku: "SKU-1", quantity: 4, unitPrice: money(100, "USD") }]);
    expect(ledger.available("SKU-1")).toBe(0);
    const released = ledger.release(res.reservationId);
    expect(released.status).toBe("released");
    expect(ledger.available("SKU-1")).toBe(4);
  });

  it("commits reservations and prevents subsequent release", () => {
    const ledger = new InventoryLedger({ "SKU-1": 4 });
    const res = ledger.reserve([{ sku: "SKU-1", quantity: 2, unitPrice: money(100, "USD") }]);
    const committed = ledger.commit(res.reservationId);
    expect(committed.status).toBe("committed");
    expect(ledger.release(res.reservationId).status).toBe("committed");
    expect(ledger.available("SKU-1")).toBe(2);
  });

  it("rejects committing a released reservation", () => {
    const ledger = new InventoryLedger({ "SKU-1": 4 });
    const res = ledger.reserve([{ sku: "SKU-1", quantity: 1, unitPrice: money(100, "USD") }]);
    ledger.release(res.reservationId);
    expect(() => ledger.commit(res.reservationId)).toThrow(/released/);
  });

  it("returns 0 for unknown SKUs", () => {
    const ledger = new InventoryLedger({});
    expect(ledger.available("NO-SUCH-SKU")).toBe(0);
  });

  it("throws on unknown reservation IDs", () => {
    const ledger = new InventoryLedger({});
    expect(() => ledger.commit("res_99999")).toThrow(/Unknown/);
    expect(() => ledger.release("res_99999")).toThrow(/Unknown/);
  });
});
