# RTK × AWS Kiro 實測基準專案

[English](./README.md) | 繁體中文

![RTK + AWS Kiro Cover](./charts/cover-devto.png)

可重現的基準測試 fixture、AWS Kiro `PreToolUse updatedInput` Hook Adapter、原始 CSV 數據與圖表。實測 [`rtk-ai/rtk`](https://github.com/rtk-ai/rtk)（`v1.4.0`）接進 `kiro-cli 3.13.0` 後，在 Claude 5.5 全系列（`haiku`、`sonnet`、`opus`）× `--effort medium` / `high` 下究竟省不省 Token 與 Credits。

- **252 次實測**（2026-12-19 執行，**250 筆有效** + `haiku-5.5/high` 2 筆 `ModelThrottleError`，共耗費 **137.2301 Credits**）
- **實驗設計與資料稽核紀錄**：[English](./experiment-design.md) · [繁體中文](./experiment-design.zh-TW.md)

---

## 結果摘要

使用預設 `rtk 1.4.0` Hook 跑共同任務籃（`T1 + T3 + T4 + T7`）時，Sonnet 5.5 與 Opus 5.5 的四組全部打平或變貴（+0.2%～+5.3%）。把單一壞掉的 filter（`T4` 的 `rtk lint src tests`，上游對應 [`rtk-ai/rtk#4963`](https://github.com/rtk-ai/rtk/issues/4963)）排掉後，六組全部變成淨省：

| 模型（計費倍率） | Effort | `T7` 418 測試（Hook vs Base） | `T4` 壞掉的 `rtk lint` | 含 `T4` 整籃（`T1+T3+T4+T7`） | **排除 `T4` 整籃（`T1+T3+T7`）** |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Haiku 5.5**（`0.06x` / `0.30x`）\* | `medium` | `-47.2%`（`+0.024` cr） | `+27.3%`（`-0.008` cr） | `-7.9%`（`+0.012` cr） | **`-16.3%`（`+0.020` cr）** |
| **Haiku 5.5**（`0.06x` / `0.30x`）\* | `high` | **`-58.5%`**（`+0.043` cr） | `+33.0%`（`-0.012` cr） | `-22.3%`（`+0.055` cr） | **`-31.7%`（`+0.067` cr）** |
| **Sonnet 5.5**（`1.30x`） | `medium` | `-14.3%`（`+0.066` cr） | `+45.6%`（`-0.166` cr） | `+5.3%`（`-0.096` cr） | **`-4.8%`（`+0.070` cr）** |
| **Sonnet 5.5**（`1.30x`） | `high` | `-10.4%`（`+0.052` cr） | `+12.2%`（`-0.061` cr） | `+0.2%`（`-0.004` cr） | **`-2.9%`（`+0.057` cr）** |
| **Opus 5.5**（`2.00x`） | `medium` | `-12.5%`（`+0.100` cr） | **`+49.0%`（`-0.328` cr）** | `+1.0%`（`-0.039` cr） | **`-9.2%`（`+0.289` cr）** |
| **Opus 5.5**（`2.00x`） | `high` | `-18.8%`（**`+0.154` cr**） | `+34.9%`（`-0.287` cr） | `+3.6%`（`-0.163` cr） | **`-3.3%`（`+0.124` cr）** |

*\*`haiku-5.5/high` 有 2 筆 AWS 後端限流 `ModelThrottleError`（`r002_T1_steering`、`r010_T7_baseline`），已在 CSV `run_error` 標記並自動排除（該兩格 `n=2`）。*

- **品質與遵從率（250 筆有效）**：Baseline `pass@1 = 83/83 (100.0%)`；Steering Only `82/83 (98.8%、RTK 命中 47.3%、T7 僅 6.8%、14 次 recall)`；RTK Hook `84/84 (100.0%、RTK 命中 82.6%、0 次 recall)`。
- **100K 計費懸崖（`T8`，Haiku 5.5 `medium`）**：跑完的 8 筆皆達 `318K–332K` tokens（`1.742–2.029` cr），唯一提前放棄的 1 筆停在 `51,379` tokens（`0.06722` cr），約差 6× context、28× 費用。

![Net 3-Model Basket With vs Without Broken rtk lint](./charts/chart-5-3model-net-basket.png)

![RTK Hook Savings Across Models and Reasoning Effort](./charts/chart-4-model-effort-matrix.png)

*（[`./charts/`](./charts/) 內另有對應的深色版 `*-dark.png`。）*

---

## 串接 Kiro 遇到的幾個坑（`rtk 1.4.0` + `kiro-cli 3.13.0`）

1. **尚無原生 Kiro 支援**：`rtk v1.4.0` 與 Open PR [`#3369`](https://github.com/rtk-ai/rtk/pull/3369)（Issue [`#845`](https://github.com/rtk-ai/rtk/issues/845)）都還未使用 Kiro CLI `3.4.0+` 的 `PreToolUse updatedInput`；`--agent kilocode` 則是 Kilo Code，不是 AWS Kiro。
2. **Exit code `3` 陷阱**：找不到可讀的 Claude Code allow rules 時，`rtk rewrite -- "git status"` 會回傳 `exit 3` 並在 stdout 輸出 `rtk git status`。寫 `|| exit 0` 會靜默丟失所有改寫。
3. **安靜跳過（`exit 1`）**：`npm test`、`node --test`、`python3 -m unittest` 以及帶 pipe 的 `npx vitest run 2>&1 | tail -80` 都會回傳 `exit 1`。這讓 `T3` 的 Hook 命中率落在 `50/81 (61.7%)`。
4. **不放水權限審查**：[`templates/rtk_kiro_rewrite.py`](./templates/rtk_kiro_rewrite.py) 故意省略 `permissionDecision: "allow"`，讓 Kiro 照舊審查改寫後的指令。
5. **`rtk lint src tests` Bug（[`#4963`](https://github.com/rtk-ai/rtk/issues/4963) / PR [`#4980`](https://github.com/rtk-ai/rtk/pull/4980)）**：`eslint` 被吃掉後，`src` 被當成 `npx` 套件名（`T4` 18/18 失敗）。不帶路徑參數的 `rtk lint` 正常。建議在 adapter 裡只排除 `eslint`，不要用 `[hooks] exclude_commands = ["npx"]` 以免連 `rtk vitest` 一起關掉。
6. **`cat` 會改成 `rtk read` 而非 `rtk log`**：大 log 幾乎不會被去重（`T8` 僅 `-0.5%` cr、`-1.7%` peak ctx）。

---

## 測試環境

| 工具 / 模型 | 版本 / 倍率 |
| :--- | :--- |
| `rtk` | `1.4.0`（2026-12-16） |
| `kiro-cli` | `3.13.0`（`3.4.0` 起支援 `updatedInput`，2026-11-16） |
| `claude-haiku-5.5` | `0.06x`（`≤100K`）/ `0.30x`（`>100K`），1M window |
| `claude-sonnet-5.5` | `1.30x` 固定倍率，1M window |
| `claude-opus-5.5` | `2.00x` 固定倍率，1M window |
| `node` / `python3` | `v24.18.0` / `3.15.3` |

---

## 專案目錄結構

```text
.
├── README.md                              # 英文主說明
├── README.zh-TW.md                        # 繁體中文說明（本檔）
├── experiment-design.md                   # 實驗設計與資料稽核紀錄（英文）
├── experiment-design.zh-TW.md             # 實驗設計與資料稽核紀錄（繁體中文）
├── templates/
│   ├── rtk-rewrite.json                   # Kiro V3 PreToolUse Hook 設定
│   ├── rtk_kiro_rewrite.py                # 最小改寫 Adapter（處理 exit 0/1/2/3）
│   └── rtk-steering.md                    # Arm B 純 Steering 範本
├── benchmark-repo/                        # 可重現的 `orderflow-api` TS Fixture
│   ├── src/ & tests/                      # 7 個模組 + 58 個 Vitest 測試
│   ├── scale/                             # T7（+360 測試 → 418）與 T8（137K-tok log）
│   ├── logs/ & fixtures/                  # 2,400 行 checkout.log、69.7 KB webhooks.json
│   ├── patches/                           # 已驗證缺陷 patch（T3、T4、T6）
│   ├── scripts/generate_fixtures.py       # 固定資料產生腳本
│   └── setup_git.sh                       # 在 work/base-repo 建立固定 25-commit 歷史
├── scripts/
│   ├── run_benchmark.py                   # 交錯排程執行器（預設 dry-run）
│   ├── run_matrix.sh                      # 雙模型 × 雙 Effort 批次腳本（預設 dry-run）
│   ├── parse_runs.py                      # 從 stream-json 解析 Credits 與 Context
│   ├── plot_results.py                    # 單組 Chart 1–3（亮/暗色）
│   ├── plot_matrix.py                     # Chart 4：三模型 × 雙 Effort 矩陣
│   └── plot_basket.py                     # Chart 5：含 / 排除 T4 淨效益
├── charts/                                # 已產生的 200 DPI 圖表與封面圖
└── results-*.csv                          # 252 次實測的原始與解析後 CSV
```

> 原始 `runs/`（`stdout.jsonl`）、`work/`（暫存 git repo 與 `node_modules`）以及 `.venv/` 已透過 `.gitignore` 排除。

---

## 安裝 Hook Adapter

1. 將 [`templates/rtk-rewrite.json`](./templates/rtk-rewrite.json) 複製到 `.kiro/hooks/rtk-rewrite.json`。
2. 將 [`templates/rtk_kiro_rewrite.py`](./templates/rtk_kiro_rewrite.py) 複製到 `.kiro/hooks/scripts/rtk_kiro_rewrite.py`。
3. 需要逐字比對輸出（如 `T6` 空白縮排除錯）時，加上環境變數 `KIRO_RTK_DISABLE=1` 即可暫停。
4. 在 `rtk 1.4.0` 上建議先排除 `npx eslint` 改寫，或等上游 PR [`#4980`](https://github.com/rtk-ai/rtk/pull/4980) 合併。

---

## 重現實驗與重新出圖

### 1. 預覽或執行基準測試

`run_benchmark.py` 與 `run_matrix.sh` 預設皆為 **dry-run（0 Credits）**，確定要花費額度時再加 `--execute`。

```bash
# Dry-run 預覽 Pilot（0 Credits）
python3 scripts/run_benchmark.py --mode pilot

# 實際執行指定組合（例：Sonnet 5.5 medium，36 runs）
python3 scripts/run_benchmark.py --execute \
  --kiro-model claude-sonnet-5.5 --effort medium \
  --tasks T1,T3,T4,T7 --repeats 3 \
  --runs-dir runs/sonnet-5.5-medium \
  --out-csv results-sonnet-5.5-medium.csv

# 解析 Kiro stream-json 紀錄回填 CSV
python3 scripts/parse_runs.py \
  --runs-dir runs/sonnet-5.5-medium \
  --skeleton-csv results-sonnet-5.5-medium.csv \
  --out-csv results-sonnet-5.5-medium-parsed.csv
```

> `scripts/run_matrix.sh` 對應最初的雙模型（`haiku-5.5`、`opus-5.5`）批次組合；若要跑 `claude-sonnet-5.5` 或 `T7`/`T8`，請直接呼叫 `scripts/run_benchmark.py`。

### 2. 用既有 CSV 重新畫圖

僅繪圖需要 `matplotlib`，其餘腳本皆只用 Python 標準庫：

```bash
python3 -m venv .venv
.venv/bin/pip install matplotlib

# Haiku 5.5 medium Chart 1–3（T1–T7）
.venv/bin/python scripts/plot_results.py results-haiku-5.5-medium-t1to7.csv \
  --out-dir charts/haiku-medium --theme light

# Chart 4（三模型 × 雙 Effort）
.venv/bin/python scripts/plot_matrix.py \
  --series "Haiku 5.5 (medium)=results-haiku-5.5-medium-all8.csv" \
  --series "Haiku 5.5 (high)=results-haiku-5.5-high-parsed.csv" \
  --series "Sonnet 5.5 (medium)=results-sonnet-5.5-medium-parsed.csv" \
  --series "Sonnet 5.5 (high)=results-sonnet-5.5-high-parsed.csv" \
  --series "Opus 5.5 (medium)=results-opus-5.5-medium-parsed.csv" \
  --series "Opus 5.5 (high)=results-opus-5.5-high-parsed.csv" \
  --out-dir charts --theme light

# Chart 5（含 / 排除壞掉 rtk lint 的整籃對比）
.venv/bin/python scripts/plot_basket.py --out-dir charts --theme light
```

---

## 實驗限制

- 每個 `(model, effort, task, arm)` cell 僅 `n = 3`（`haiku-5.5/high` 兩格因限流為 `n = 2`），足以觀察結構性趨勢，非大樣本統計顯著性檢定。
- 僅測 Claude 5.5 三個層級，未涵蓋 GPT、Gemini 或開源模型。
- 帳號全域兩份 `~/.kiro/steering/`（`1,244` tokens）三組完全相同並已於內文揭露。
- 僅測 CLI 指令改寫，未涵蓋 `rtk llm-proxy`。

## 相關資源與上游議題

- [`rtk-ai/rtk`](https://github.com/rtk-ai/rtk)：Issue [`#845`](https://github.com/rtk-ai/rtk/issues/845)（Kiro CLI 支援）、PR [`#3369`](https://github.com/rtk-ai/rtk/pull/3369)、Issue [`#4963`](https://github.com/rtk-ai/rtk/issues/4963) 與 PR [`#4980`](https://github.com/rtk-ai/rtk/pull/4980)（`rtk lint` bug）
- JetBrains Blog（2026-07-20）：[*“Does ‘rtk’ skill really cut agent tokens by 60–90%? We tested it”*](https://blog.jetbrains.com/ai/2026/07/rtk-claude-code-token-savings/)（Denis Shiryaev）
- Quesma（2026-09）：[*“RTK reports huge token savings, but our cost benchmarks disagree”*](https://quesma.com/blog/does-rtk-make-ai-coding-cheaper/)（Bartosz Kotrys & Jacek Migdal）
