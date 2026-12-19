#!/usr/bin/env bash
set -euo pipefail

# Initializes a reproducible, 25-commit git repository in the target directory
# (default: ./work/base-repo) so the benchmark avoids nested .git folders inside
# the main kiro-rtk repository.

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_DIR="${1:-$(dirname "$SRC_DIR")/work/base-repo}"

rm -rf "$TARGET_DIR"
mkdir -p "$TARGET_DIR"

cp -R "$SRC_DIR/package.json" "$SRC_DIR/tsconfig.json" "$SRC_DIR/eslint.config.mjs" \
      "$SRC_DIR/vitest.config.ts" "$SRC_DIR/src" "$SRC_DIR/tests" \
      "$SRC_DIR/logs" "$SRC_DIR/fixtures" "$TARGET_DIR/"

cd "$TARGET_DIR"
git init -q -b main
git config user.name "Benchmark Bot"
git config user.email "benchmark@example.com"

commit_at() {
  local idx="$1"
  local msg="$2"
  local ts
  ts=$(printf "2026-11-%02dT10:00:00Z" "$(( (idx % 28) + 1 ))")
  GIT_AUTHOR_DATE="$ts" GIT_COMMITTER_DATE="$ts" git commit -q --allow-empty -m "$msg"
}

git add package.json tsconfig.json eslint.config.mjs vitest.config.ts src tests logs fixtures
GIT_AUTHOR_DATE="2026-11-01T09:00:00Z" GIT_COMMITTER_DATE="2026-11-01T09:00:00Z" \
  git commit -q -m "feat: initial orderflow-api service and fixtures"

# Seed realistic history for T1 (`git log -n 25`)
MESSAGES=(
  "chore: configure strict tsconfig"
  "feat(money): enforce integer minor units"
  "test(money): add zero-decimal currency formatting cases"
  "feat(pricing): add US-CA and US-NY tax rates"
  "feat(pricing): add EU-DE, TW, and JP tax rates"
  "fix(pricing): clamp fixed coupon discount to subtotal"
  "feat(idempotency): add TTL-aware store"
  "test(idempotency): cover exact boundary expiry"
  "feat(inventory): implement atomic multi-SKU reserve"
  "fix(inventory): preserve stock on partial shortage"
  "feat(inventory): prevent release after commit"
  "feat(webhook): add HMAC-SHA256 signing helper"
  "fix(webhook): use timingSafeEqual for signature checks"
  "test(webhook): reject malformed and expired headers"
  "feat(orders): orchestrate reserve-commit-emit flow"
  "fix(orders): release reservation on checkout failure"
  "test(orders): verify idempotent replay behavior"
  "feat(formatter): add fixed-width CLI receipt formatter"
  "test(formatter): lock exact 2-space receipt snapshot"
  "chore(lint): tighten eslint rules for no-explicit-any"
  "chore(fixtures): regenerate deterministic 2400-line checkout.log"
  "chore(fixtures): add 120-event webhooks.json batch fixture"
  "docs(pricing): clarify rounding policy in module comments"
  "perf(idempotency): track removed count during prune"
)

idx=1
for msg in "${MESSAGES[@]}"; do
  commit_at "$idx" "$msg"
  idx=$((idx + 1))
done

echo "Initialized deterministic 25-commit repo at: $TARGET_DIR"
echo "HEAD: $(git rev-parse --short HEAD)"
