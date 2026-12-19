import { describe, expect, it } from "vitest";
import { signWebhookPayload, verifyWebhookSignature } from "../src/webhook.js";

const SECRET = "whsec_test_secret_12345";
const PAYLOAD = JSON.stringify({ id: "evt_001", type: "order.confirmed" });

describe("webhook signatures", () => {
  it("verifies a valid signature inside tolerance window", () => {
    const header = signWebhookPayload(PAYLOAD, SECRET, 1_700_000_000);
    expect(verifyWebhookSignature(PAYLOAD, header, SECRET, 1_700_000_120)).toBe(true);
  });

  it("rejects tampered payload", () => {
    const header = signWebhookPayload(PAYLOAD, SECRET, 1_700_000_000);
    expect(verifyWebhookSignature(PAYLOAD + " ", header, SECRET, 1_700_000_010)).toBe(false);
  });

  it("rejects expired timestamp outside tolerance", () => {
    const header = signWebhookPayload(PAYLOAD, SECRET, 1_700_000_000);
    expect(verifyWebhookSignature(PAYLOAD, header, SECRET, 1_700_000_301)).toBe(false);
  });

  it("rejects wrong secret", () => {
    const header = signWebhookPayload(PAYLOAD, SECRET, 1_700_000_000);
    expect(verifyWebhookSignature(PAYLOAD, header, "wrong_secret", 1_700_000_000)).toBe(false);
  });

  it.each(["", "t=abc,v1=deadbeef", "v1=deadbeef", "t=1700000000"])(
    "rejects malformed header %j",
    (badHeader) => {
      expect(verifyWebhookSignature(PAYLOAD, badHeader, SECRET, 1_700_000_000)).toBe(false);
    }
  );
});
