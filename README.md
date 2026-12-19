# RTK × AWS Kiro Benchmark

English | [繁體中文](./README.zh-TW.md)

![RTK + AWS Kiro Cover](./charts/cover-devto.png)

Reproducible benchmark fixture, `PreToolUse updatedInput` hook adapter, raw CSV results, and charts testing whether [`rtk-ai/rtk`](https://github.com/rtk-ai/rtk) (`v1.4.0`) cuts AWS Kiro (`kiro-cli 3.13.0`) token and credit usage across all three Claude 5.5 tiers (`haiku`, `sonnet`, `opus`) at both `--effort medium` and `high`.

- **252 live runs** executed on 2026-12-19 (**250 clean** + 2 `ModelThrottleError` aborts in `haiku-5.5/high`, **137.2301 credits** total)
- **Experiment design & audit log**: [English](./experiment-design.md) · [繁體中文](./experiment-design.zh-TW.md)

---

## Results

With the stock `rtk 1.4.0` hook on the shared task basket (`T1 + T3 + T4 + T7`), every Sonnet 5.5 and Opus 5.5 cell broke even or lost money (+0.2% to +5.3%). Dropping a single broken filter (`rtk lint src tests` in `T4`, tracked upstream in [`rtk-ai/rtk#4963`](https://github.com/rtk-ai/rtk/issues/4963)) puts all six cells into net savings:

| Model (Multiplier) | Effort | `T7` 418 Tests (Hook vs Base) | `T4` Broken `rtk lint` | Basket w/ `T4` (`T1+T3+T4+T7`) | **Basket excl. `T4` (`T1+T3+T7`)** |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Haiku 5.5** (`0.06x` / `0.30x`)* | `medium` | `-47.2%` (`+0.024` cr) | `+27.3%` (`-0.008` cr) | `-7.9%` (`+0.012` cr) | **`-16.3%` (`+0.020` cr)** |
| **Haiku 5.5** (`0.06x` / `0.30x`)* | `high` | **`-58.5%`** (`+0.043` cr) | `+33.0%` (`-0.012` cr) | `-22.3%` (`+0.055` cr) | **`-31.7%` (`+0.067` cr)** |
| **Sonnet 5.5** (`1.30x`) | `medium` | `-14.3%` (`+0.066` cr) | `+45.6%` (`-0.166` cr) | `+5.3%` (`-0.096` cr) | **`-4.8%` (`+0.070` cr)** |
| **Sonnet 5.5** (`1.30x`) | `high` | `-10.4%` (`+0.052` cr) | `+12.2%` (`-0.061` cr) | `+0.2%` (`-0.004` cr) | **`-2.9%` (`+0.057` cr)** |
| **Opus 5.5** (`2.00x`) | `medium` | `-12.5%` (`+0.100` cr) | **`+49.0%` (`-0.328` cr)** | `+1.0%` (`-0.039` cr) | **`-9.2%` (`+0.289` cr)** |
| **Opus 5.5** (`2.00x`) | `high` | `-18.8%` (**`+0.154` cr**) | `+34.9%` (`-0.287` cr) | `+3.6%` (`-0.163` cr) | **`-3.3%` (`+0.124` cr)** |

*\*Two `ModelThrottleError` aborts (`r002_T1_steering`, `r010_T7_baseline`) in `haiku-5.5/high` are flagged in `run_error` and excluded (`n=2` for those two cells).*

- **Quality & compliance (250 clean runs)**: Baseline `pass@1 = 83/83 (100.0%)`, Steering Only `82/83 (98.8%, 47.3% rtk hit rate, 6.8% on T7, 14 recalls)`, RTK Hook `84/84 (100.0%, 82.6% rtk hit rate, 0 recalls)`.
- **100K pricing cliff (`T8`, Haiku 5.5 `medium`)**: Completed runs hit `318K–332K` tokens (`1.742–2.029` cr) vs. one aborted run at `51,379` tokens (`0.06722` cr), roughly 6× context and 28× cost.

![Net 3-Model Basket With vs Without Broken rtk lint](./charts/chart-5-3model-net-basket.png)

![RTK Hook Savings Across Models and Reasoning Effort](./charts/chart-4-model-effort-matrix.png)

*(Dark-mode variants `*-dark.png` are also included under [`./charts/`](./charts/).)*

---

## Key Gotchas (`rtk 1.4.0` + `kiro-cli 3.13.0`)

1. **No native Kiro target yet**: Neither `rtk v1.4.0` nor open PR [`#3369`](https://github.com/rtk-ai/rtk/pull/3369) (issue [`#845`](https://github.com/rtk-ai/rtk/issues/845)) uses Kiro CLI `3.4.0+`'s `PreToolUse updatedInput`. `--agent kilocode` targets Kilo Code, not AWS Kiro.
2. **Exit code `3` trap**: `rtk rewrite -- "git status"` returns exit `3` (while still printing `rtk git status` to stdout) when Claude Code allow rules aren't readable. Writing `|| exit 0` silently drops all rewrites.
3. **Silent skips (`exit 1`)**: `npm test`, `node --test`, `python3 -m unittest`, and piped commands like `npx vitest run 2>&1 | tail -80` return `exit 1` (skipped). In `T3`, this limited hook hit rate to `50/81 (61.7%)`.
4. **Preserve Kiro approvals**: [`templates/rtk_kiro_rewrite.py`](./templates/rtk_kiro_rewrite.py) intentionally omits `permissionDecision: "allow"` so Kiro continues checking rewritten commands against your policy.
5. **Broken `rtk lint src tests` ([`#4963`](https://github.com/rtk-ai/rtk/issues/4963) / PR [`#4980`](https://github.com/rtk-ai/rtk/pull/4980))**: Rewriting `npx eslint src tests` to `rtk lint src tests` strips `eslint`, causing `npx` to treat `src` as a package name (18/18 hook runs failed in `T4`). Bare `rtk lint` works. Exclude only `eslint` inside your adapter rather than `[hooks] exclude_commands = ["npx"]` so `rtk vitest` stays active.
6. **`cat` rewrites to `rtk read`, not `rtk log`**: Large raw logs pass through with minimal reduction (`T8`: `-0.5%` cr, `-1.7%` peak ctx).

---

## Tested Environment

| Tool / Model | Version / Multiplier |
| :--- | :--- |
| `rtk` | `1.4.0` (2026-12-16) |
| `kiro-cli` | `3.13.0` (`updatedInput` shipped in `3.4.0` on 2026-11-16) |
| `claude-haiku-5.5` | `0.06x` (`≤100K`) / `0.30x` (`>100K`), 1M window |
| `claude-sonnet-5.5` | `1.30x` flat, 1M window |
| `claude-opus-5.5` | `2.00x` flat, 1M window |
| `node` / `python3` | `v24.18.0` / `3.15.3` |

---

## Repository Structure

```text
.
├── README.md                              # English overview (this file)
├── README.zh-TW.md                        # Traditional Chinese overview
├── experiment-design.md                   # Experiment design & audit log (English)
├── experiment-design.zh-TW.md             # Experiment design & audit log (zh-TW)
├── templates/
│   ├── rtk-rewrite.json                   # Kiro V3 PreToolUse hook manifest
│   ├── rtk_kiro_rewrite.py                # Minimal rewrite adapter (exit 0/1/2/3)
│   └── rtk-steering.md                    # Arm B steering-only template
├── benchmark-repo/                        # Reproducible `orderflow-api` TS fixture
│   ├── src/ & tests/                      # 7 modules + 58 Vitest unit tests
│   ├── scale/                             # T7 (+360 tests → 418) & T8 (137K-tok log)
│   ├── logs/ & fixtures/                  # 2,400-line checkout.log, 69.7 KB webhooks.json
│   ├── patches/                           # Verified defect patches (T3, T4, T6)
│   ├── scripts/generate_fixtures.py       # Fixture generator (fixed seed/data)
│   └── setup_git.sh                       # Builds pinned 25-commit repo in work/base-repo
├── scripts/
│   ├── run_benchmark.py                   # Interleaved runner (dry-run by default)
│   ├── run_matrix.sh                      # 2-model x 2-effort batch wrapper (dry-run default)
│   ├── parse_runs.py                      # Extracts credits & context from stream-json
│   ├── plot_results.py                    # Per-cell charts 1–3 (light & dark)
│   ├── plot_matrix.py                     # Chart 4: 3-model x 2-effort matrix
│   └── plot_basket.py                     # Chart 5: net basket w/ vs w/o T4
├── charts/                                # Generated 200 DPI PNGs + dev.to cover image
└── results-*.csv                          # Parsed & skeleton CSVs from the 252 runs
```

> Raw `runs/` (`stdout.jsonl` logs), `work/` (temporary git clones and `node_modules`), and `.venv/` are excluded via `.gitignore`.

---

## Using the Hook Adapter

1. Copy [`templates/rtk-rewrite.json`](./templates/rtk-rewrite.json) to `.kiro/hooks/rtk-rewrite.json`.
2. Copy [`templates/rtk_kiro_rewrite.py`](./templates/rtk_kiro_rewrite.py) to `.kiro/hooks/scripts/rtk_kiro_rewrite.py`.
3. Set `KIRO_RTK_DISABLE=1` whenever you need verbatim output (e.g., whitespace-sensitive diffs like `T6`).
4. While on `rtk 1.4.0`, skip `npx eslint` rewrites inside the adapter (or wait for PR [`#4980`](https://github.com/rtk-ai/rtk/pull/4980)).

---

## Reproducing the Benchmark & Charts

### 1. Preview or run benchmarks

Both `run_benchmark.py` and `run_matrix.sh` default to **dry-run (0 credits)**. Pass `--execute` only when you intend to spend Kiro credits.

```bash
# Dry-run pilot preview (0 credits)
python3 scripts/run_benchmark.py --mode pilot

# Execute a custom cell live (example: Sonnet 5.5 medium, 36 runs)
python3 scripts/run_benchmark.py --execute \
  --kiro-model claude-sonnet-5.5 --effort medium \
  --tasks T1,T3,T4,T7 --repeats 3 \
  --runs-dir runs/sonnet-5.5-medium \
  --out-csv results-sonnet-5.5-medium.csv

# Parse Kiro stream-json logs into filled metrics CSV
python3 scripts/parse_runs.py \
  --runs-dir runs/sonnet-5.5-medium \
  --skeleton-csv results-sonnet-5.5-medium.csv \
  --out-csv results-sonnet-5.5-medium-parsed.csv
```

> `scripts/run_matrix.sh` wraps the original 2-model (`haiku-5.5`, `opus-5.5`) matrix plans (`--pilot`, default pragmatic 198, `--full-matrix` 360). To run `claude-sonnet-5.5` or `T7`/`T8`, invoke `scripts/run_benchmark.py` directly as shown above.

### 2. Regenerate charts from the committed CSVs

Plotting requires `matplotlib` (all other scripts use the Python standard library):

```bash
python3 -m venv .venv
.venv/bin/pip install matplotlib

# Charts 1–3 for Haiku 5.5 medium (T1–T7)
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

## Limitations

- `n = 3` per `(model, effort, task, arm)` cell (`n = 2` on the two throttled `haiku-5.5/high` cells). Enough to see repeated patterns, not a high-power statistical test.
- Only Claude 5.5 tiers were benchmarked; GPT, Gemini, and open-weight models were not tested.
- Two global `~/.kiro/steering/` files (`1,244` tokens) were active identically on all runs (part of the `11,233`-token fixed floor).
- Only CLI command rewriting was tested; `rtk llm-proxy` is out of scope.

## Related Reading & Upstream Issues

- [`rtk-ai/rtk`](https://github.com/rtk-ai/rtk): Issue [`#845`](https://github.com/rtk-ai/rtk/issues/845) (Kiro CLI support), PR [`#3369`](https://github.com/rtk-ai/rtk/pull/3369), Issue [`#4963`](https://github.com/rtk-ai/rtk/issues/4963) & PR [`#4980`](https://github.com/rtk-ai/rtk/pull/4980) (`rtk lint` bug)
- JetBrains Blog (July 20, 2026): [*"Does 'rtk' skill really cut agent tokens by 60–90%? We tested it"*](https://blog.jetbrains.com/ai/2026/07/rtk-claude-code-token-savings/) by Denis Shiryaev
- Quesma (September 2026): [*"RTK reports huge token savings, but our cost benchmarks disagree"*](https://quesma.com/blog/does-rtk-make-ai-coding-cheaper/) by Bartosz Kotrys & Jacek Migdal
