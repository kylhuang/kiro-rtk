# Experiment Design: Does RTK Really Save Tokens and Credits on AWS Kiro?

English | [繁體中文](./experiment-design.zh-TW.md)

Byte compression in a terminal is not the same thing as a smaller bill. I split measurement into three layers (raw tool output, end-to-end AWS Kiro credits, and task quality / hidden overhead) and deliberately included tasks where RTK is likely to struggle, like exact whitespace diffs, so the setup wouldn't just cherry-pick easy wins.

This document records the original plan alongside what changed once live runs exposed quirks in `rtk 1.4.0` and `kiro-cli 3.13.0`.

---

## 1. Baseline Environment (Checked Dec 19, 2026)

| Component | Tested Version | Notes |
| :--- | :--- | :--- |
| `rtk` | `1.4.0` (Dec 16, 2026) | Neither `v1.4.0` nor `main` supports Kiro yet. Issue [`#845`](https://github.com/rtk-ai/rtk/issues/845) is open, and open PR [`#3369`](https://github.com/rtk-ai/rtk/pull/3369) still uses steering plus exit `2` deny-and-retry. This repo wraps `rtk rewrite` in a thin Python hook adapter instead. |
| `kiro-cli` | `3.13.0` | Ships V3 `PreToolUse` `updatedInput` (added in `3.4.0`), `--output-format stream-json`, and `--workspace-trust=trusted`. Verified models on my subscription: `claude-haiku-5.5` (`0.06x` ≤100K / `0.30x` >100K), `claude-sonnet-5.5` (`1.30x`), `claude-opus-5.5` (`2.00x`). |
| `node` / `python3` | `v24.18.0` / `3.15.3` | [`benchmark-repo/`](./benchmark-repo) (`orderflow-api`) uses TypeScript, Vitest, ESLint, and `tsc`. Runner and parser scripts use the Python standard library only; plotting needs `matplotlib`. |

### Three Things to Check Before Writing a Hook

Testing `rtk rewrite` directly caught a quiet failure early:

1. **Exit code `3` still means "rewrite."** Don't write `REWRITTEN=$(rtk rewrite -- "$CMD") || exit 0`. When Claude Code allow rules aren't readable, `rtk rewrite -- "git status"` prints `rtk git status` to stdout and exits `3`. Treating `3` as an error silently drops every rewrite.
2. **Built-in test commands get skipped silently (`exit 1`).**
   - Skipped (`exit 1`): `npm test`, `node --test`, `python3 -m unittest discover -v`, and piped calls like `npx vitest run 2>&1 | tail -80`.
   - Rewritten (`exit 3`): `npx vitest run` → `rtk vitest`, `npx eslint src` → `rtk lint src`, `npx tsc --noEmit` → `rtk tsc --noEmit`, `pytest -v` → `rtk pytest -v`, `ruff check .` → `rtk ruff check .`.
   - That coverage gap is the main reason I built the fixture with TypeScript + Vitest + ESLint + `tsc` instead of `node --test` or `unittest`.
3. **Keep Kiro's approval policy intact.** [`templates/rtk_kiro_rewrite.py`](./templates/rtk_kiro_rewrite.py) intentionally leaves out `permissionDecision: "allow"` and returns only `hookSpecificOutput.updatedInput`. Kiro still checks the rewritten command against your normal rules. The adapter only emits `permissionDecision: "deny"` on exit `2` when stdout contains a denial message from `rtk`.

---

## 2. Hypotheses

These are the four questions I wrote down before running anything live:

| ID | Question / Hypothesis | Pass Threshold (Pre-run) | Outcome |
| :--- | :--- | :--- | :--- |
| **H1** | On noisy CLI tasks (`T1–T5`), the RTK hook cuts tool output tokens well below Baseline. | Paired median drop ≥ 40% per task | Mixed on the small repo; only large unpiped suites (`T7`) clearly cleared this bar. |
| **H2** | End-to-end Kiro credits drop too, but less than H1 because of fixed context, caching, multipliers, and pricing cliffs. | Overall median credit drop ≥ 10%, gap logged | Confirmed on `T7`. Fixed context ate 11,233 tokens every run, so small outputs barely moved the bill. |
| **H3** | RTK doesn't hurt first-pass correctness (`pass@1`) or burn its savings on `rtk recall` retries. | `pass@1` drop ≤ 5 pts; ≤ 0.5 extra turns on average | Held for the hook (`84/84 = 100.0%`, 0 recalls). Steering alone fell to `98.8%` with 14 recalls. |
| **H4** | Raising `--effort` from `medium` to `high` dilutes RTK's `%` credit savings because more non-compressible reasoning sits in the session. | Compare paired `%` savings at `high` vs `medium` | Did not hold in general. On `T1`, all three models improved at `high`; on `T7`, Haiku and Opus improved too. Only Sonnet `T7` dipped slightly (`+14.3%` → `+10.4%`). |

---

## 3. Three-Arm Setup

| Arm | Name | Configuration | What It Tests |
| :--- | :--- | :--- | :--- |
| **A** | `baseline` | Plain Kiro, no RTK hook and no steering file | Control arm |
| **B** | `steering` | `.kiro/steering/rtk.md` (`inclusion: always`), no `PreToolUse` rewrite | How often models follow `rtk` rules, plus the fixed prompt tax |
| **C** | `hook` | `.kiro/hooks/rtk-rewrite.json` + [`templates/rtk_kiro_rewrite.py`](./templates/rtk_kiro_rewrite.py), no steering file | Fixed command rewriting with zero steering tokens |

I left `rtk llm-proxy` out on purpose. It compresses HTTP payloads rather than CLI output, and mixing the two would make it impossible to tell which mechanism moved the bill.

Exact Arm B steering file used ([`templates/rtk-steering.md`](./templates/rtk-steering.md)), kept short so prompt overhead stays minimal (+113 tokens measured by Kiro):

```markdown
---
inclusion: always
---

When running noisy shell commands (`git status`, `git log`, `git diff`, `ls`,
`find`, `rg`/`grep`, `npx vitest run`, `npx eslint`, `npx tsc --noEmit`,
`npm run test`, `npm run lint`, log files, JSON fixtures), prefer prefixing
with `rtk` (for example `rtk git status`, `rtk vitest`, `rtk tsc --noEmit`,
`rtk rg`).

If filtered output omits details needed to diagnose a failure, run
`rtk recall <hash>` or `rtk bypass <command>` instead of guessing.
```

---

## 4. The Fixture: `orderflow-api` (`T1–T8`)

Instead of benchmarking against a private repo, I built a reproducible TypeScript order and webhook service in [`benchmark-repo/`](./benchmark-repo):

- `src/`: 7 modules (`money`, `pricing`, `idempotency`, `inventory`, `webhook`, `orders`, `formatter`) plus shared `types.ts`
- `tests/`: 6 Vitest suites (58 tests total)
- `logs/checkout.log`: 2,400 generated lines with one hidden failure (`tr_anom_1742` / `ord_01743` / `CurrencyMismatchError`)
- `fixtures/webhooks.json`: 120 nested webhook events (69.7 KB) with one failed delivery (`evt_00088` / `SIGNATURE_EXPIRED` / `clockSkewSec: 418`)
- `patches/`: three verified defect patches (`t3-failing-test.patch`, `t4-lint-type.patch`, `t6-exact-diff.patch`)
- `setup_git.sh`: builds a pinned 25-commit repo inside `work/base-repo` so `.git` isn't nested inside this repository
- `scale/`: added after the initial pilot to test real high-noise scale (`scale.test.ts` pushes Vitest from 58 to 418 tests; `incident-window.log` is 3,200 lines / 548 KB / ~137K raw tokens)

| Task | Chart Label | What It Does | Typical Commands | Patch / Check |
| :--- | :--- | :--- | :--- | :--- |
| **T1** | `Git Triage` | Summarize risk across the last 25 commits and checkout modules | `git status`, `git log -n 25`, `git diff` | Read-only |
| **T2** | `Code Search` | Locate `reserve`, `commit`, `release`, and `idempotencyKey` | `rg`, `find`, `ls` | Read-only |
| **T3** | `Test Suite` | Run Vitest and fix a rounding bug changed to truncation | `npx vitest run` | `t3-failing-test.patch` |
| **T4** | `Lint & Types` | Fix `no-explicit-any`, `eqeqeq`, unused vars, and strict type errors | `npx eslint src tests`, `npx tsc --noEmit`, `npx vitest run` | `t4-lint-type.patch` |
| **T5** | `Log & JSON` | Find one anomaly in `checkout.log` and one in `webhooks.json` | `cat logs/checkout.log`, `jq . fixtures/webhooks.json` | Exact substring check |
| **T6** | `Edge: Exact Diff` | Fix 2-space receipt indentation without touching tests | `git diff`, `npx vitest run` | `t6-exact-diff.patch` |
| **T7** | `Large Suite (418)` | Run the scaled 418-test suite (no piping) and fix the same rounding bug | `npx vitest run` | `t3-failing-test.patch` |
| **T8** | `Log Cliff (137K)` | Diagnose `IdempotencyConflictError` in a 548 KB log above Haiku's 100K cliff | `cat scale/incident-window.log` | Substring check on `finalText` |

---

## 5. Keeping Runs Fair

1. Clean workspace every run. Each run resets to the same base commit and applies only that task's patch.
2. Pin the model and effort. Every command passes explicit `--model`, `--effort`, and `--workspace-trust=trusted`. Never use `auto`, or silent model routing ruins credit comparisons.
3. Interleave arms. Instead of running all Baseline calls back-to-back, the runner rotates order across blocks (`A, B, C` → `B, C, A` → `C, A, B`), each in a fresh session, to spread out backend latency and caching variance.
4. Watch ambient steering. Two global `~/.kiro/steering/` files (1,244 tokens) stayed active on every run in this account. I kept them identical across arms and disclosed them as part of the 11,233-token fixed floor.
5. Don't rely on `rtk`'s global history DB. During the smoke run, `rtk`'s global `history.db` auto-pruned old rows, so every metric is read directly from each run's `stdout.jsonl`.
6. Change one variable at a time. Arm C only rewrites commands; it doesn't alter approvals, prompts, or model settings.

---

## 6. Matrix Plan vs. What Ran

Originally, [`scripts/run_matrix.sh`](./scripts/run_matrix.sh) laid out a 2-model × 2-effort plan (Haiku 5.5 and Opus 5.5) with three presets: a 27-run pilot, a 198-run pragmatic matrix, and a 360-run symmetric matrix.

After the 27-run pilot looked fairly flat on the small repo, I added `T7` and `T8` and later added `claude-sonnet-5.5` as well. Matrix stored in this repo:

| Cell | Model | Effort | Tasks | Runs | CSV |
| :--- | :--- | :--- | :--- | :---: | :--- |
| Study 1 (Pilot) | `claude-haiku-5.5` | `medium` | `T1, T3, T6` × 3 × 3 | 27 | `results-haiku-5.5-medium-pilot.csv` |
| Study 1 (Scale) | `claude-haiku-5.5` | `medium` | `T2, T4, T5, T7, T8` × 3 × 3 | 45 | `results-haiku-5.5-medium-scale-parsed.csv` |
| Study 2 | `claude-haiku-5.5` | `high` | `T1, T3, T4, T7` × 3 × 3 | 36* | `results-haiku-5.5-high-parsed.csv` |
| Study 2 | `claude-sonnet-5.5` | `medium` | `T1, T3, T4, T7` × 3 × 3 | 36 | `results-sonnet-5.5-medium-parsed.csv` |
| Study 2 | `claude-sonnet-5.5` | `high` | `T1, T3, T4, T7` × 3 × 3 | 36 | `results-sonnet-5.5-high-parsed.csv` |
| Study 2 | `claude-opus-5.5` | `medium` | `T1, T3, T4, T7` × 3 × 3 | 36 | `results-opus-5.5-medium-parsed.csv` |
| Study 2 | `claude-opus-5.5` | `high` | `T1, T3, T4, T7` × 3 × 3 | 36 | `results-opus-5.5-high-parsed.csv` |

*\*Two AWS backend `ModelThrottleError` aborts (`r002_T1_steering`, `r010_T7_baseline`) are flagged in `run_error` and excluded from stats and charts, leaving **250 clean runs**. `T8` wasn't repeated on Sonnet or Opus after it cost 1.89 cr per run on Haiku for a -0.5% delta.*

Because agent runs skew right when retries happen, charts and tables report medians (p50) and IQR whiskers (p25–p75), and different models or effort levels are never averaged into one blended score. With `n = 3` per cell, treat this as an engineering benchmark rather than a high-power statistical test.

---

## 7. Metrics & CSV Schema

| Layer | Columns | Source | Gotcha |
| :--- | :--- | :--- | :--- |
| **Layer 1** (Output) | `tool_output_tokens`, `tool_output_chars`, `peak_ctx_tokens`, `context_usage_pct` | Kiro `stream-json` logs parsed by [`parse_runs.py`](./scripts/parse_runs.py) | `rawOutput.output` truncates inline previews around ~1 KB, so charts use Kiro's server-reported `contextUsagePercentage × 1M` instead. |
| **Layer 2** (Cost) | `credits_used`, `system_steering_tokens`, `context_files_tokens`, `tool_defs_tokens`, `conversation_tokens`, `turns` | `meteringUsage` and context breakdown events in `stdout.jsonl` | Watch pricing cliffs (`claude-haiku-5.5` jumps 5× past 100K tokens). |
| **Layer 3** (Quality) | `pass_at_1`, `shell_cmds`, `rtk_cmds`, `rtk_recalls`, `rtk_bypasses`, `duration_sec`, `run_error` | Test/substring checks, regex scan over tool calls, wall clock | A cheaper run that fails `pass@1` still counts as a loss. |

Full schema emitted by `parse_runs.py`:

```csv
run_id,task_id,task_label,arm,tool_output_tokens,credits_used,system_steering_tokens,conversation_tokens,turns,rtk_recalls,rtk_bypasses,pass_at_1,duration_sec,model,effort,shell_cmds,rtk_cmds,context_usage_pct,peak_ctx_tokens,context_files_tokens,tool_defs_tokens,tool_output_chars,run_error
```

---

## 8. Running It Yourself

1. **Sanity-check the hook adapter first** (make sure exit `3` still rewrites):
   ```bash
   printf '{"tool_name":"shell","tool_input":{"command":"git status"}}' \
     | python3 templates/rtk_kiro_rewrite.py
   ```
   You should see valid JSON containing `"hookSpecificOutput"` → `"updatedInput"` → `"command": "rtk git status"`.

2. **Preview without spending credits** (both runners default to dry-run):
   ```bash
   ./scripts/run_matrix.sh --pilot
   python3 scripts/run_benchmark.py --kiro-model claude-sonnet-5.5 \
     --effort medium --tasks T1,T3,T4,T7 --repeats 3
   ```

3. **Run live and parse `stream-json` logs**:
   ```bash
   python3 scripts/run_benchmark.py --execute \
     --kiro-model claude-sonnet-5.5 --effort medium \
     --tasks T1,T3,T4,T7 --repeats 3 \
     --runs-dir runs/sonnet-5.5-medium \
     --out-csv results-sonnet-5.5-medium.csv

   python3 scripts/parse_runs.py \
     --runs-dir runs/sonnet-5.5-medium \
     --skeleton-csv results-sonnet-5.5-medium.csv \
     --out-csv results-sonnet-5.5-medium-parsed.csv
   ```
   *(If you use a symlinked `node_modules` for speed, `run_benchmark.py` keeps `work/base-repo` intact once `.git` exists.)*

4. **Generate all five 200 DPI PNG charts** (static PNGs with Okabe-Ito palettes instead of Mermaid `xychart-beta`):
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install matplotlib

   # Charts 1–3 (Haiku 5.5 medium, T1–T7 so T8 doesn't squash the axis)
   .venv/bin/python scripts/plot_results.py results-haiku-5.5-medium-t1to7.csv \
     --out-dir charts/haiku-medium --theme light

   # Chart 4 (3 models x 2 efforts)
   .venv/bin/python scripts/plot_matrix.py \
     --series "Haiku 5.5 (medium)=results-haiku-5.5-medium-all8.csv" \
     --series "Haiku 5.5 (high)=results-haiku-5.5-high-parsed.csv" \
     --series "Sonnet 5.5 (medium)=results-sonnet-5.5-medium-parsed.csv" \
     --series "Sonnet 5.5 (high)=results-sonnet-5.5-high-parsed.csv" \
     --series "Opus 5.5 (medium)=results-opus-5.5-medium-parsed.csv" \
     --series "Opus 5.5 (high)=results-opus-5.5-high-parsed.csv" \
     --out-dir charts --theme light

   # Chart 5 (net basket with vs. without broken rtk lint)
   .venv/bin/python scripts/plot_basket.py --out-dir charts --theme light
   ```

---

## 9. How I'd Turn Results Into a Team Decision

| Outcome | What to Do |
| :--- | :--- |
| Median credits drop ≥ 15%, `pass@1` holds, low recall noise | Roll out Arm C broadly via `.kiro/hooks/` and keep `KIRO_RTK_DISABLE=1` handy for debugging. |
| Tool output drops ≥ 40%, but end-to-end credits drop < 10% | Turn it on selectively for high-noise test/CI/log workflows; check how big your fixed steering floor is. |
| `pass@1` drops > 5 pts, or one filter regresses cost badly | Block just that rewrite rule in your adapter and report it upstream instead of disabling everything. |
| Arm B (steering only) raises cost on short tasks | Drop Arm B completely. Only adopt RTK where a `PreToolUse updatedInput` hook is available. |

---

## 10. Run Log (Dec 19, 2026: 252 Runs, 137.2301 Credits)

250 of 252 runs completed cleanly (two hit `ModelThrottleError` in `haiku-5.5/high`).

- Fixed context floor: `11,233` tokens (`9,989` built-in tool defs + `1,244` global `~/.kiro/steering/`). Adding `.kiro/steering/rtk.md` added `+113` tokens (`1,357`).
- Mid-audit parser fix: [`parse_runs.py`](./scripts/parse_runs.py) originally only summed `completed` tool events (missing non-zero exits like failing tests). I updated it to read both `completed` and `failed`, then re-parsed all 252 runs before plotting the final charts.
- `T7` (418 tests, no pipe, 6/6 wins): Haiku `medium` `-47.2%` (`+0.024` cr), Haiku `high` `-58.5%` (`+0.043` cr), Sonnet `medium` `-14.3%` (`+0.066` cr), Sonnet `high` `-10.4%` (`+0.052` cr), Opus `medium` `-12.5%` (`+0.100` cr), Opus `high` `-18.8%` (`+0.154` cr).
- `T4` (broken `rtk lint src tests`, 6/6 losses): All 18 hook runs failed with `npm error could not determine executable to run` (+12.2% to +49.0%; Sonnet `medium` `-0.166` cr, Opus `medium` `-0.328` cr). Re-tested on real, non-symlinked `node_modules` in `work/base-repo`: `rtk lint` with no path args exited `0`, while `rtk lint src tests` tried `GET https://registry.npmjs.org/src` and misreported the npm errors as `Lint: 4 errors, 0 warnings`. Tracked upstream in [`rtk-ai/rtk#4963`](https://github.com/rtk-ai/rtk/issues/4963) with open PR [`#4980`](https://github.com/rtk-ai/rtk/pull/4980).
- `T8` (137K raw log, Haiku `medium`): One run (`r014_T8_steering`) stopped early at `51,379` tokens (`0.06722` cr, `pass=0`). All 8 completed runs hit `318K–332K` tokens (`1.742–2.029` cr), roughly 6× the context and 28× the cost.
- Net 3-model basket ([`plot_basket.py`](./scripts/plot_basket.py) → `chart-5-3model-net-basket.png`): Including `T4`, all four Sonnet and Opus cells broke even or lost money (`+0.2%` to `+5.3%`). Excluding the broken `rtk lint` (`T1+T3+T7`), all 6 cells saved credits: Haiku `-16.3%` / `-31.7%`, Sonnet `-4.8%` / `-2.9%`, Opus `-9.2%` / `-3.3%`.
- Quality & adoption (250 clean runs): Baseline `83/83 (100.0%)`, Steering `82/83 (98.8%, 47.3% rtk hit rate, 6.8% on T7, 14 recalls)`, Hook `84/84 (100.0%, 82.6% rtk hit rate, 0 recalls)`.
