import type { Currency, Money } from "./types.js";

const ZERO_DECIMAL_CURRENCIES = new Set<Currency>(["JPY", "TWD"]);

export function money(amountMinor: number, currency: Currency): Money {
  if (!Number.isInteger(amountMinor)) {
    throw new Error(`amountMinor must be an integer, got ${amountMinor}`);
  }
  return { amountMinor, currency };
}

export function assertSameCurrency(a: Money, b: Money): void {
  if (a.currency !== b.currency) {
    throw new Error(`Currency mismatch: ${a.currency} vs ${b.currency}`);
  }
}

export function addMoney(a: Money, b: Money): Money {
  assertSameCurrency(a, b);
  return money(a.amountMinor + b.amountMinor, a.currency);
}

export function subtractMoney(a: Money, b: Money): Money {
  assertSameCurrency(a, b);
  return money(a.amountMinor - b.amountMinor, a.currency);
}

export function multiplyMoney(a: Money, factor: number): Money {
  if (!Number.isFinite(factor)) {
    throw new Error(`Invalid multiplier: ${factor}`);
  }
  return money(Math.round(a.amountMinor * factor), a.currency);
}

export function formatMoney(value: Money): string {
  if (ZERO_DECIMAL_CURRENCIES.has(value.currency)) {
    return `${value.currency} ${value.amountMinor}`;
  }
  const sign = value.amountMinor < 0 ? "-" : "";
  const abs = Math.abs(value.amountMinor);
  const major = Math.floor(abs / 100);
  const minor = String(abs % 100).padStart(2, "0");
  return `${sign}${value.currency} ${major}.${minor}`;
}
