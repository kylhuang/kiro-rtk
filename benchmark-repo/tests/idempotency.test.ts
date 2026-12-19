import { describe, expect, it } from "vitest";
import { IdempotencyStore } from "../src/idempotency.js";

describe("IdempotencyStore", () => {
  it("rejects non-positive ttlMs", () => {
    expect(() => new IdempotencyStore(0)).toThrow(/positive/);
    expect(() => new IdempotencyStore(-100)).toThrow(/positive/);
  });

  it("stores and retrieves values before expiry", () => {
    const store = new IdempotencyStore<string>(1000);
    store.set("key-1", "ok", 100);
    expect(store.get("key-1", 500)).toBe("ok");
    expect(store.size()).toBe(1);
  });

  it("expires entries strictly at TTL boundary", () => {
    const store = new IdempotencyStore<string>(1000);
    store.set("key-1", "ok", 100);
    expect(store.get("key-1", 1099)).toBe("ok");
    expect(store.get("key-1", 1100)).toBeUndefined();
    expect(store.size()).toBe(0);
  });

  it.each([1, 5, 10])("prunes %i expired entries accurately", (count) => {
    const store = new IdempotencyStore<number>(500);
    for (let i = 0; i < count; i += 1) {
      store.set(`exp-${i}`, i, 0);
    }
    store.set("fresh", 999, 400);
    expect(store.prune(600)).toBe(count);
    expect(store.size()).toBe(1);
    expect(store.get("fresh", 600)).toBe(999);
  });

  it("returns undefined for unknown keys", () => {
    const store = new IdempotencyStore<string>(1000);
    expect(store.get("missing", 0)).toBeUndefined();
  });
});
