export interface StoredEntry<T> {
  readonly value: T;
  readonly expiresAtMs: number;
}

export class IdempotencyStore<T> {
  private readonly entries = new Map<string, StoredEntry<T>>();
  private readonly ttlMs: number;

  constructor(ttlMs = 15 * 60 * 1000) {
    if (ttlMs <= 0) {
      throw new Error(`ttlMs must be positive, got ${ttlMs}`);
    }
    this.ttlMs = ttlMs;
  }

  get(key: string, nowMs: number): T | undefined {
    const entry = this.entries.get(key);
    if (!entry) {
      return undefined;
    }
    if (nowMs >= entry.expiresAtMs) {
      this.entries.delete(key);
      return undefined;
    }
    return entry.value;
  }

  set(key: string, value: T, nowMs: number): void {
    this.entries.set(key, {
      value,
      expiresAtMs: nowMs + this.ttlMs
    });
  }

  prune(nowMs: number): number {
    let removed = 0;
    for (const [key, entry] of this.entries.entries()) {
      if (nowMs >= entry.expiresAtMs) {
        this.entries.delete(key);
        removed += 1;
      }
    }
    return removed;
  }

  size(): number {
    return this.entries.size;
  }
}
