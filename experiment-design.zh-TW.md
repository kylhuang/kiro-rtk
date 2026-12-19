# 實驗設計：在 AWS Kiro 接 RTK 真的省 Token 與 Credits 嗎？

[English](./experiment-design.md) | 繁體中文

終端機少印幾行字，不等於月底帳單變便宜。所以我把量測拆成三層（工具輸出、端到端 AWS Kiro Credits、品質與隱性成本），而且刻意放進一個容易翻車的空白縮排任務（`T6`），免得整組只挑好贏的例子。

下面記錄了最初擬定的計畫，也如實補上開跑後發現 `rtk 1.4.0` 與 `kiro-cli 3.13.0` 行為細節而做的調整。

---

## 1. 測試環境（2026-12-19 實測）

| 元件 | 本機版本 | 備註 |
| :--- | :--- | :--- |
| `rtk` | `1.4.0`（2026-12-16） | `v1.4.0` 與 `main` 都還沒合併 Kiro 支援。Issue [`#845`](https://github.com/rtk-ai/rtk/issues/845) 還是 open，唯一開著的 PR [`#3369`](https://github.com/rtk-ai/rtk/pull/3369) 仍用 steering 加 exit `2` deny-and-retry。這裡改包一層 Python Hook Adapter 呼叫 `rtk rewrite`。 |
| `kiro-cli` | `3.13.0` | 已含 V3 `PreToolUse` `updatedInput`（`3.4.0+`）、`--output-format stream-json`、`--workspace-trust=trusted`。訂閱帳號可用模型：`claude-haiku-5.5`（`0.06x` ≤100K / `0.30x` >100K）、`claude-sonnet-5.5`（`1.30x`）、`claude-opus-5.5`（`2.00x`）。 |
| `node` / `python3` | `v24.18.0` / `3.15.3` | [`benchmark-repo/`](./benchmark-repo)（`orderflow-api`）採 TypeScript、Vitest、ESLint、`tsc`；執行與解析腳本只用 Python 標準庫，畫圖才需要 `matplotlib`。 |

### 動手寫 Hook 前先踩清楚的三件事

先拿 `rtk rewrite` 實測一遍，能避掉一個整支靜默失效的大坑：

1. **Exit code `3` 仍然代表「有改寫」。** 不要寫 `REWRITTEN=$(rtk rewrite -- "$CMD") || exit 0`。環境裡讀不到 Claude Code allow rules 時，`rtk rewrite -- "git status"` 會把 `rtk git status` 印到 stdout，同時回傳 exit `3`。當成失敗就會把所有改寫默默丟掉。
2. **不少內建測試指令會被安靜跳過（`exit 1`）。**
   - 跳過（`exit 1`）：`npm test`、`node --test`、`python3 -m unittest discover -v`，以及帶 pipe 的 `npx vitest run 2>&1 | tail -80`。
   - 會改寫（`exit 3`）：`npx vitest run` → `rtk vitest`、`npx eslint src` → `rtk lint src`、`npx tsc --noEmit` → `rtk tsc --noEmit`、`pytest -v` → `rtk pytest -v`、`ruff check .` → `rtk ruff check .`。
   - 這也是 fixture 選 TypeScript + Vitest + ESLint + `tsc`（而不是 `node --test` 或 `unittest`）的原因。
3. **不要放水 Kiro 的安全審查。** [`templates/rtk_kiro_rewrite.py`](./templates/rtk_kiro_rewrite.py) 故意不輸出 `permissionDecision: "allow"`，只回傳 `hookSpecificOutput.updatedInput`，讓 Kiro 照舊檢查改寫後的指令。只有在 exit `2` 且 stdout 有 `rtk` 阻擋訊息時才回傳 `permissionDecision: "deny"`。

---

## 2. 研究假說

開跑前先寫下的四個問題，順便附上實測後對答案的結果：

| 編號 | 假說 | 預設門檻 | 實際跑出來 |
| :--- | :--- | :--- | :--- |
| **H1** | 在高雜訊 CLI 任務（`T1–T5`），RTK Hook 的工具輸出低於 Baseline。 | 各題配對中位數降 ≥ 40% | 小 repo 上互有勝負；只有大型未 pipe 測試（`T7`）明確跨過門檻。 |
| **H2** | 端到端 Kiro Credits 也會降，但因為固定 context、快取、倍率與長上下文門檻，降幅會小於 H1。 | 整體中位數降 ≥ 10% | `T7` 符合預期。每輪固定吃 11,233 tokens，小輸出幾乎推不動帳單。 |
| **H3** | 導入 RTK 不會拉低一次通過率（`pass@1`），也不會被 `rtk recall` 重試吃光收益。 | `pass@1` 最多降 5 個百分點；額外 turns ≤ 0.5 | Hook 組守住（`84/84 = 100.0%`，0 recall）；純 Steering 掉到 `98.8%` 且觸發 14 次 recall。 |
| **H4** | `--effort` 從 `medium` 切到 `high`，會因為不可壓縮推理佔比上升而稀釋 RTK 的 `%` 節省率。 | 比較同模型 `high` vs `medium` 的配對 `%` 變化 | 沒有普遍成立。`T1` 三個模型切 `high` 全部變好，`T7` 的 Haiku 和 Opus 也再放大，只有 Sonnet `T7` 微降（`+14.3%` → `+10.4%`）。 |

---

## 3. 三組對照設計

| 組別 | 名稱 | 設定方式 | 想驗證的事 |
| :--- | :--- | :--- | :--- |
| **A** | `baseline` | 原生 Kiro，不裝 hook 也不加 steering | 真實對照基準 |
| **B** | `steering` | 只加 `.kiro/steering/rtk.md`（`inclusion: always`），不用 `PreToolUse` 改寫 | 模型實際有多常照做，以及這份規則先多吃了多少固定 token |
| **C** | `hook` | 裝 `.kiro/hooks/rtk-rewrite.json` + [`templates/rtk_kiro_rewrite.py`](./templates/rtk_kiro_rewrite.py)，不加 steering | 零 prompt 稅、固定改寫指令的真實效果 |

這輪刻意排除 `rtk llm-proxy`，因為它壓縮的是 HTTP 層而非 CLI 輸出；混在一起測會分不清是哪一套機制省到的。

以下是 Arm B 實際使用的規則檔（[`templates/rtk-steering.md`](./templates/rtk-steering.md)），刻意寫短以降低固定開銷（Kiro 實測 +113 tokens）：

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

## 4. 測試 Fixture：`orderflow-api`（`T1–T8`）

為了不靠私有 repo，我在 [`benchmark-repo/`](./benchmark-repo) 放了一個可重現的 TypeScript 訂單與 Webhook 服務：

- `src/`：7 個業務模組（`money`、`pricing`、`idempotency`、`inventory`、`webhook`、`orders`、`formatter`）加上 `types.ts`
- `tests/`：6 個 Vitest 測試檔，共 58 個測試
- `logs/checkout.log`：固定種子產生的 2,400 行 log，藏了 1 筆異常（`tr_anom_1742` / `ord_01743` / `CurrencyMismatchError`）
- `fixtures/webhooks.json`：120 筆巢狀 webhook 事件（69.7 KB），藏了 1 筆失敗投遞（`evt_00088` / `SIGNATURE_EXPIRED` / `clockSkewSec: 418`）
- `patches/`：3 份通過 `git apply --check` 的固定缺陷 patch（`t3-failing-test.patch`、`t4-lint-type.patch`、`t6-exact-diff.patch`）
- `setup_git.sh`：在 `work/base-repo` 建立固定日期的 25-commit 歷史，避免在主 repo 內嵌套 `.git`
- `scale/`：Pilot 後補上的高雜訊規模測試（`scale.test.ts` 把測試撐到 418 個；`incident-window.log` 有 3,200 行 / 548 KB / 約 137K raw tokens）

| 任務 | 圖表標籤 | 內容 | 常見指令 | Patch / 判定 |
| :--- | :--- | :--- | :--- | :--- |
| **T1** | `Git Triage` | 盤點最近 25 筆 commit 與結帳模組風險 | `git status`, `git log -n 25`, `git diff` | 只讀 |
| **T2** | `Code Search` | 找出 `reserve`、`commit`、`release`、`idempotencyKey` | `rg`, `find`, `ls` | 只讀 |
| **T3** | `Test Suite` | 跑 Vitest 修復四捨五入變成無條件捨去的 bug | `npx vitest run` | `t3-failing-test.patch` |
| **T4** | `Lint & Types` | 修復 `no-explicit-any`、`eqeqeq`、unused vars 與型別錯誤 | `npx eslint src tests`, `npx tsc --noEmit`, `npx vitest run` | `t4-lint-type.patch` |
| **T5** | `Log & JSON` | 從 `checkout.log` 和 `webhooks.json` 各找出 1 筆異常 | `cat logs/checkout.log`, `jq . fixtures/webhooks.json` | 關鍵字全數命中 |
| **T6** | `Edge: Exact Diff` | 修收據 2-space 縮排差異，禁止動測試 | `git diff`, `npx vitest run` | `t6-exact-diff.patch` |
| **T7** | `Large Suite (418)` | 跑 418 測試（禁 pipe）並修同一個四捨五入 bug | `npx vitest run` | `t3-failing-test.patch` |
| **T8** | `Log Cliff (137K)` | 在 548 KB log 找 `IdempotencyConflictError`，測試 100K 懸崖 | `cat scale/incident-window.log` | 檢查 `finalText` 關鍵字 |

---

## 5. 控制變項

1. 每輪重置乾淨狀態：開跑前都回到同一個 base commit，只套該題對應的 patch。
2. 鎖定模型與參數：明確帶 `--model`、`--effort` 和 `--workspace-trust=trusted`，不用 `auto`，免得底層悄悄換模型。
3. 交錯排程：不把所有 Baseline 擠在一起跑，改成 `A, B, C` → `B, C, A` → `C, A, B` 輪替，且每次開全新 session，攤平後端波峰與快取差異。
4. 揭露全域 Steering：這個帳號全域有兩份 `~/.kiro/steering/`（1,244 tokens），三組完全相同，直接算進 11,233 tokens 的固定底層開銷裡。
5. 不依賴 `rtk` 全域 DB：smoke run 時 `rtk` 全域 `history.db` 曾經自動修剪舊紀錄，所以最後所有數字都直接從各輪 `stdout.jsonl` 重算。
6. 單一變數：Arm C 只改寫指令，不動權限、prompt 或模型設定。

---

## 6. 原計畫矩陣 vs 實際跑的 252 筆

最初 [`scripts/run_matrix.sh`](./scripts/run_matrix.sh) 只規劃了雙模型（Haiku 5.5、Opus 5.5）× 雙 Effort 的三種規模（27 / 198 / 360 runs）。跑完 27 次 Pilot 後覺得小 repo 實在太無感，於是補上 `T7`、`T8`，後來也把 `claude-sonnet-5.5` 加進來。最後留在本 repo 的實際矩陣如下：

| Cell | 模型 | Effort | 任務 | 次數 | CSV |
| :--- | :--- | :--- | :--- | :---: | :--- |
| Study 1（Pilot） | `claude-haiku-5.5` | `medium` | `T1, T3, T6` × 3 × 3 | 27 | `results-haiku-5.5-medium-pilot.csv` |
| Study 1（Scale） | `claude-haiku-5.5` | `medium` | `T2, T4, T5, T7, T8` × 3 × 3 | 45 | `results-haiku-5.5-medium-scale-parsed.csv` |
| Study 2 | `claude-haiku-5.5` | `high` | `T1, T3, T4, T7` × 3 × 3 | 36\* | `results-haiku-5.5-high-parsed.csv` |
| Study 2 | `claude-sonnet-5.5` | `medium` | `T1, T3, T4, T7` × 3 × 3 | 36 | `results-sonnet-5.5-medium-parsed.csv` |
| Study 2 | `claude-sonnet-5.5` | `high` | `T1, T3, T4, T7` × 3 × 3 | 36 | `results-sonnet-5.5-high-parsed.csv` |
| Study 2 | `claude-opus-5.5` | `medium` | `T1, T3, T4, T7` × 3 × 3 | 36 | `results-opus-5.5-medium-parsed.csv` |
| Study 2 | `claude-opus-5.5` | `high` | `T1, T3, T4, T7` × 3 × 3 | 36 | `results-opus-5.5-high-parsed.csv` |

*\*`haiku-5.5/high` 有兩筆 AWS 後端限流 `ModelThrottleError`（`r002_T1_steering`、`r010_T7_baseline`），已標記於 `run_error` 並在統計與圖表自動排除，有效樣本為 **250 筆**。`T8` 在 Haiku 單次已吃掉 1.89 cr 又只省 -0.5%，就沒往 Sonnet / Opus 繼續跑。*

Agent 任務偶爾有重試長尾，所以圖表一律畫中位數（p50）與 IQR（p25–p75），不同模型與 effort 也絕對不混成同一條平均。每格 `n = 3`，規模不算大，定位偏向工程實測，不是統計顯著性檢定。

---

## 7. 量測指標與 CSV 欄位

| 層級 | 欄位 | 來源 | 注意事項 |
| :--- | :--- | :--- | :--- |
| **Layer 1**（輸出） | `tool_output_tokens`, `tool_output_chars`, `peak_ctx_tokens`, `context_usage_pct` | [`parse_runs.py`](./scripts/parse_runs.py) 解析 `stream-json` | `rawOutput.output` 超過 ~1 KB 會截斷預覽，所以圖表改採伺服器端回報的 `contextUsagePercentage × 1M`。 |
| **Layer 2**（成本） | `credits_used`, `system_steering_tokens`, `context_files_tokens`, `tool_defs_tokens`, `conversation_tokens`, `turns` | `stdout.jsonl` 的 `meteringUsage` 與 context 拆解事件 | 特別留意階梯計費（`claude-haiku-5.5` 過 100K 直接跳 5 倍）。 |
| **Layer 3**（品質） | `pass_at_1`, `shell_cmds`, `rtk_cmds`, `rtk_recalls`, `rtk_bypasses`, `duration_sec`, `run_error` | 測試或關鍵字判定、指令正則掃描、牆鐘時間 | 省再多 Credits，只要 `pass@1` 失敗就不算贏。 |

`parse_runs.py` 實際輸出的完整欄位：

```csv
run_id,task_id,task_label,arm,tool_output_tokens,credits_used,system_steering_tokens,conversation_tokens,turns,rtk_recalls,rtk_bypasses,pass_at_1,duration_sec,model,effort,shell_cmds,rtk_cmds,context_usage_pct,peak_ctx_tokens,context_files_tokens,tool_defs_tokens,tool_output_chars,run_error
```

---

## 8. 重現步驟

1. **先測一次 Hook Adapter**（確認 exit `3` 會正常改寫）：
   ```bash
   printf '{"tool_name":"shell","tool_input":{"command":"git status"}}' \
     | python3 templates/rtk_kiro_rewrite.py
   ```
   有吐出含 `"hookSpecificOutput"` → `"updatedInput"` → `"command": "rtk git status"` 的合法 JSON 就對了。

2. **Dry-run 預覽排程（0 Credits）**：
   ```bash
   ./scripts/run_matrix.sh --pilot
   python3 scripts/run_benchmark.py --kiro-model claude-sonnet-5.5 \
     --effort medium --tasks T1,T3,T4,T7 --repeats 3
   ```

3. **正式跑並解析 `stream-json`**：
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
   *（`work/base-repo/.git` 建好之後，`run_benchmark.py` 不會再把裡面的 `node_modules` 清掉。）*

4. **產生 5 張 200 DPI PNG 圖表**（不使用 Mermaid `xychart-beta`，改用靜態 PNG 搭 Okabe-Ito 配色）：
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install matplotlib

   # Chart 1–3（Haiku 5.5 medium，只畫 T1–T7 免得 T8 把比例尺壓扁）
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

   # Chart 5（含 / 排除壞掉的 rtk lint）
   .venv/bin/python scripts/plot_basket.py --out-dir charts --theme light
   ```

---

## 9. 怎麼拿數據決定要不要導入？

| 結果 | 做法 |
| :--- | :--- |
| Credits 中位數降 ≥ 15%、`pass@1` 沒掉、recall 很少 | 在團隊內預設啟用 Arm C 的 `.kiro/hooks/` 範本，但留著 `KIRO_RTK_DISABLE=1` 當逃生門。 |
| 工具輸出省 ≥ 40%，但帳單降幅 < 10% | 只對高雜訊測試、CI、大 log 場景開；順便檢查是不是固定 steering 吃太多。 |
| `pass@1` 掉 > 5 個百分點，或單一 filter 反而大虧 | 在 adapter 裡先單獨擋掉那條規則並回報上游，不用整個關掉。 |
| Arm B（純 steering）讓短任務更貴 | 直接捨棄 Arm B，只建議在支援 `PreToolUse updatedInput` 的環境上用 Arm C。 |

---

## 10. 實際執行紀錄（2026-12-19，252 runs / `137.2301` Credits）

252 筆中有 250 筆有效（另外 2 筆在 `haiku-5.5/high` 遇到 `ModelThrottleError`）。

- 固定 context 開銷：`11,233` tokens（內建工具定義 `9,989` + 全域 `~/.kiro/steering/` `1,244`）。Arm B 再多吃 `+113` tokens（`1,357`）。
- 稽核途中抓到的解析修正：[`parse_runs.py`](./scripts/parse_runs.py) 原本只加總 `completed` 事件，會漏掉非 0 exit code 的失敗測試輸出。後來改成 `completed` + `failed` 都收，並把 252 筆全部重算一次。
- `T7`（418 測試，禁 pipe）六組全勝：Haiku `medium` `-47.2%`（`+0.024` cr）、Haiku `high` `-58.5%`（`+0.043` cr）、Sonnet `medium` `-14.3%`（`+0.066` cr）、Sonnet `high` `-10.4%`（`+0.052` cr）、Opus `medium` `-12.5%`（`+0.100` cr）、Opus `high` `-18.8%`（`+0.154` cr）。
- `T4`（壞掉的 `rtk lint src tests`）六組全敗：18 次 Hook 全噴 `npm error could not determine executable to run`（+12.2%～+49.0%；Sonnet `medium` `-0.166` cr、Opus `medium` `-0.328` cr）。後來在實體非 symlink `node_modules` 的 `work/base-repo` 獨立重測，不帶路徑的 `rtk lint` 是 `exit 0`，帶 `src tests` 會打 `GET https://registry.npmjs.org/src` 並把四行 npm error 誤算成 `Lint: 4 errors, 0 warnings`。上游追蹤於 [`rtk-ai/rtk#4963`](https://github.com/rtk-ai/rtk/issues/4963) 與待合併 PR [`#4980`](https://github.com/rtk-ai/rtk/pull/4980)。
- `T8`（137K raw log，Haiku `medium`）：提前放棄的 `r014_T8_steering` 停在 `51,379` tokens（`0.06722` cr、`pass=0`）；做完的 8 筆全衝到 `318K–332K` tokens（`1.742–2.029` cr），大約 6 倍 context、28 倍帳單。
- 三模型整籃彙整（[`plot_basket.py`](./scripts/plot_basket.py) → `chart-5-3model-net-basket.png`）：含 `T4` 時 Sonnet 與 Opus 四組全部打平或變貴（`+0.2%`～`+5.3%`）；把壞掉的 `rtk lint` 踢掉（`T1+T3+T7`）後，6 組全部轉為淨省（Haiku `-16.3%` / `-31.7%`、Sonnet `-4.8%` / `-2.9%`、Opus `-9.2%` / `-3.3%`）。
- 品質與命中率（250 筆有效）：Baseline `83/83 (100.0%)`；Steering `82/83 (98.8%、RTK 命中 47.3%、T7 僅 6.8%、14 次 recall)`；Hook `84/84 (100.0%、RTK 命中 82.6%、0 次 recall)`。
