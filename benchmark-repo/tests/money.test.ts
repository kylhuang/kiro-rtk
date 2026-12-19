import { describe, expect, it } from "vitest";
import { addMoney, formatMoney, money, multiplyMoney, subtractMoney } from "../src/money.js";

describe("money", () => {
  it("constructs valid integer amounts", () => {
    expect(money(1299, "USD")).toEqual({ amountMinor: 1299, currency: "USD" });
  });

  it("rejects non-integer amounts", () => {
    expect(() => money(12.5, "USD")).toThrow(/integer/);
  });

  it.each([
    [100, 250, 350],
    [0, 99, 99],
    [-50, 200, 150],
    [10000, 500, 10500]
  ])("adds %i + %i = %i", (a, b, expected) => {
    expect(addMoney(money(a, "USD"), money(b, "USD"))).toEqual(money(expected, "USD"));
  });

  it.each([
    [500, 200, 300],
    [100, 100, 0],
    [50, 100, -50]
  ])("subtracts %i - %i = %i", (a, b, expected) => {
    expect(subtractMoney(money(a, "USD"), money(b, "USD"))).toEqual(money(expected, "USD"));
  });

  it("throws on currency mismatch", () => {
    expect(() => addMoney(money(100, "USD"), money(100, "EUR"))).toThrow(/mismatch/);
  });

  it.each([
    [1999, 3, 5997],
    [1001, 0.0825, 83],
    [2500, 0.1, 250]
  ])("multiplies %i * %f -> %i", (a, factor, expected) => {
    expect(multiplyMoney(money(a, "USD"), factor)).toEqual(money(expected, "USD"));
  });

  it("rejects NaN and Infinity multipliers", () => {
    expect(() => multiplyMoney(money(100, "USD"), Number.NaN)).toThrow(/Invalid multiplier/);
    expect(() => multiplyMoney(money(100, "USD"), Number.POSITIVE_INFINITY)).toThrow(/Invalid multiplier/);
  });

  it.each([
    [money(1205, "USD"), "USD 12.05"],
    [money(-99, "EUR"), "-EUR 0.99"],
    [money(1500, "JPY"), "JPY 1500"],
    [money(2400, "TWD"), "TWD 2400"]
  ])("formats %o as %s", (val, expected) => {
    expect(formatMoney(val)).toBe(expected);
  });
});
