import { formatMoney } from "./money.js";
import type { OrderRecord } from "./types.js";

/**
 * Formats an exact fixed-width receipt block used by CLI tools and snapshot tests.
 * Trailing spaces and exact 2-space indentation are intentionally strict.
 */
export function formatReceipt(order: OrderRecord): string {
  const lines = [
    `ORDER ${order.orderId}`,
    `  customer: ${order.customerId}`,
    `  subtotal: ${formatMoney(order.quote.subtotal)}`,
    `  discount: ${formatMoney(order.quote.discount)}`,
    `  tax:      ${formatMoney(order.quote.tax)}`,
    `  total:    ${formatMoney(order.quote.total)}`
  ];
  return lines.join("\n") + "\n";
}
