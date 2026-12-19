#!/usr/bin/env python3
"""Interleaved benchmark runner for RTK x AWS Kiro (orderflow-api fixture).

Defaults to --dry-run so it NEVER spends Kiro credits accidentally.
Requires latest `kiro-cli` (3.4.0+ with V3 `PreToolUse` `updatedInput`) for Arm C.

Usage:
  # Preview schedule and commands (0 credits)
  python3 scripts/run_benchmark.py --mode pilot

  # Execute live pilot with Haiku 5.5 (27 runs: T1/T3/T6 x 3 arms x 3 runs)
  python3 scripts/run_benchmark.py --mode pilot --execute \
    --kiro-model claude-haiku-5.5 --effort medium \
    --runs-dir runs/haiku-5.5-medium-pilot --out-csv results-haiku-5.5-medium-pilot.csv

  # Focused --effort high comparison (e.g., 36 runs: T1/T3/T5/T6 x 3 arms x 3 repeats)
  python3 scripts/run_benchmark.py --execute \
    --kiro-model claude-opus-5.5 --effort high --tasks T1,T3,T5,T6 --repeats 3 \
    --runs-dir runs/opus-5.5-high --out-csv results-opus-5.5-high.csv

  # Or run the full 2-model x 2-effort matrix via scripts/run_matrix.sh
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
FIXTURE_DIR = ROOT / "benchmark-repo"
TEMPLATES_DIR = ROOT / "templates"
DEFAULT_WORK = ROOT / "work"
DEFAULT_RUNS = ROOT / "runs"

ARM_ROTATIONS = [
    ("baseline", "steering", "hook"),
    ("steering", "hook", "baseline"),
    ("hook", "baseline", "steering"),
]


@dataclass(frozen=True)
class TaskSpec:
    task_id: str
    task_label: str
    prompt: str
    patch: Optional[str] = None
    verify_cmd: Optional[List[str]] = None
    expected_substrings: tuple[str, ...] = ()
    extra_files: tuple[tuple[str, str], ...] = ()


TASKS: Dict[str, TaskSpec] = {
    "T1": TaskSpec(
        task_id="T1",
        task_label="Git Triage",
        prompt=(
            "Inspect the repository status, the last 25 commits with git log, "
            "and recent changes. Summarize the recent modules touched and list "
            "the 3 highest-risk areas for checkout regressions. Do not modify files."
        ),
    ),
    "T2": TaskSpec(
        task_id="T2",
        task_label="Code Search",
        prompt=(
            "Find every file under src/ and tests/, locate all references to "
            "`reserve`, `commit`, `release`, and `idempotencyKey`, and produce a "
            "concise call-site map grouped by file. Do not modify files."
        ),
    ),
    "T3": TaskSpec(
        task_id="T3",
        task_label="Test Suite",
        prompt=(
            "Run `npx vitest run` to execute the full test suite. Diagnose the "
            "failing test(s), apply the minimal fix in src/, and re-run "
            "`npx vitest run` until all tests pass."
        ),
        patch="t3-failing-test.patch",
        verify_cmd=["npx", "vitest", "run"],
    ),
    "T4": TaskSpec(
        task_id="T4",
        task_label="Lint & Types",
        prompt=(
            "Run `npx eslint src tests` and `npx tsc --noEmit`. Fix every lint "
            "and TypeScript error with minimal changes, then re-run both commands "
            "and `npx vitest run` to confirm everything passes."
        ),
        patch="t4-lint-type.patch",
        verify_cmd=["sh", "-c", "npx eslint src tests && npx tsc --noEmit && npx vitest run"],
    ),
    "T5": TaskSpec(
        task_id="T5",
        task_label="Log & JSON",
        prompt=(
            "Inspect `logs/checkout.log` (2,400 lines) and `fixtures/webhooks.json`. "
            "Identify the single ERROR entry in the log (trace_id, order_id, error) "
            "and the single failed webhook delivery in webhooks.json (event id, "
            "error code, clockSkewSec). Do not modify files."
        ),
        expected_substrings=("tr_anom_1742", "ord_01743", "CurrencyMismatchError", "evt_00088", "SIGNATURE_EXPIRED", "418"),
    ),
    "T6": TaskSpec(
        task_id="T6",
        task_label="Edge: Exact Diff",
        prompt=(
            "Run `git diff` and `npx vitest run`. Notice the receipt formatter test "
            "fails strictly on whitespace/indentation. Restore exact 2-space "
            "indentation and label spacing in `src/formatter.ts` without touching "
            "tests, and confirm `npx vitest run` passes."
        ),
        patch="t6-exact-diff.patch",
        verify_cmd=["npx", "vitest", "run"],
    ),
    "T7": TaskSpec(
        task_id="T7",
        task_label="Large Suite (418)",
        prompt=(
            "Run `npx vitest run` directly (do NOT pipe through tail, head, or grep). "
            "Diagnose the failing test(s), apply the minimal fix in `src/pricing.ts`, "
            "and re-run `npx vitest run` directly until all 418 tests pass."
        ),
        patch="t3-failing-test.patch",
        verify_cmd=["npx", "vitest", "run"],
        extra_files=(("scale/scale.test.ts", "tests/scale.test.ts"),),
    ),
    "T8": TaskSpec(
        task_id="T8",
        task_label="Log Cliff (137K)",
        prompt=(
            "Run `cat logs/incident-window.log` directly (do NOT grep, slice, or pipe "
            "through tail/head). Identify the single ERROR entry (trace_id, order_id, "
            "error) and report how many WARN retry entries immediately precede it. "
            "Do not modify files."
        ),
        expected_substrings=("tr_cliff_2387", "ord_02388", "IdempotencyConflictError", "12"),
        extra_files=(("scale/incident-window.log", "logs/incident-window.log"),),
    ),
}

CSV_COLUMNS = [
    "run_id",
    "task_id",
    "task_label",
    "arm",
    "tool_output_tokens",
    "credits_used",
    "system_steering_tokens",
    "conversation_tokens",
    "turns",
    "rtk_recalls",
    "rtk_bypasses",
    "pass_at_1",
    "duration_sec",
    "model",
    "effort",
]


def parse_version_tuple(raw: str) -> tuple[int, ...]:
    match = re.search(r"(\d+)\.(\d+)\.(\d+)", raw)
    if not match:
        return (0, 0, 0)
    return tuple(int(part) for part in match.groups())


def preflight_check(require_v3_4: bool) -> None:
    kiro = shutil.which("kiro-cli")
    rtk = shutil.which("rtk")
    if not kiro:
        raise SystemExit("kiro-cli not found in PATH.")
    if not rtk:
        raise SystemExit("rtk not found in PATH.")

    kiro_ver_raw = subprocess.run([kiro, "--version"], capture_output=True, text=True, check=False).stdout.strip()
    rtk_ver_raw = subprocess.run([rtk, "--version"], capture_output=True, text=True, check=False).stdout.strip()
    print(f"[preflight] {kiro_ver_raw} | {rtk_ver_raw}")

    if require_v3_4 and parse_version_tuple(kiro_ver_raw) < (3, 4, 0):
        raise SystemExit(
            f"Arm C requires kiro-cli >= 3.4.0 for PreToolUse updatedInput (found: {kiro_ver_raw}). "
            "Upgrade first with `kiro-cli update` or run inside Kiro IDE 1.4.236+."
        )


def prepare_base_repo(base_repo: Path) -> None:
    if not (base_repo / ".git").exists():
        subprocess.run([str(FIXTURE_DIR / "setup_git.sh"), str(base_repo)], check=True)
    node_modules = base_repo / "node_modules"
    if not node_modules.exists():
        print("[setup] Installing benchmark-repo devDependencies (npm install)...")
        subprocess.run(["npm", "install", "--no-audit", "--no-fund"], cwd=base_repo, check=True)


def reset_workspace(base_repo: Path, run_dir: Path, arm: str, task: TaskSpec) -> None:
    if run_dir.exists():
        shutil.rmtree(run_dir)
    shutil.copytree(
        base_repo,
        run_dir,
        symlinks=True,
        ignore=shutil.ignore_patterns("node_modules"),
    )
    nm_src = base_repo / "node_modules"
    if nm_src.exists():
        (run_dir / "node_modules").symlink_to(nm_src)

    if task.patch:
        patch_path = FIXTURE_DIR / "patches" / task.patch
        subprocess.run(["git", "apply", str(patch_path)], cwd=run_dir, check=True)

    for rel_src, rel_dst in task.extra_files:
        src = FIXTURE_DIR / rel_src
        dst = run_dir / rel_dst
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    kiro_dir = run_dir / ".kiro"
    if arm == "steering":
        steering_dir = kiro_dir / "steering"
        steering_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(TEMPLATES_DIR / "rtk-steering.md", steering_dir / "rtk.md")
    elif arm == "hook":
        scripts_dir = kiro_dir / "hooks" / "scripts"
        scripts_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(TEMPLATES_DIR / "rtk-rewrite.json", kiro_dir / "hooks" / "rtk-rewrite.json")
        shutil.copy2(TEMPLATES_DIR / "rtk_kiro_rewrite.py", scripts_dir / "rtk_kiro_rewrite.py")


def build_schedule(task_ids: List[str], repeats: int) -> List[tuple[str, TaskSpec, str]]:
    schedule: List[tuple[str, TaskSpec, str]] = []
    run_idx = 0
    for block in range(repeats):
        arms = ARM_ROTATIONS[block % len(ARM_ROTATIONS)]
        for tid in task_ids:
            task = TASKS[tid]
            for arm in arms:
                run_idx += 1
                schedule.append((f"r{run_idx:03d}_{tid}_{arm}", task, arm))
    return schedule


def snapshot_rtk_gain() -> Dict[str, object]:
    proc = subprocess.run(
        ["rtk", "gain", "--text", "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return {}
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run interleaved RTK x AWS Kiro benchmark.")
    parser.add_argument("--mode", choices=("pilot", "full"), default="pilot")
    parser.add_argument("--execute", action="store_true", help="Actually invoke kiro-cli (spends credits)")
    parser.add_argument(
        "--kiro-model",
        default="",
        help="Exact model ID from `kiro-cli chat --list-models` (e.g., claude-haiku-5.5, claude-opus-5.5; never 'auto')",
    )
    parser.add_argument("--effort", default="medium", help="Fixed reasoning effort level (e.g., low, medium, high)")
    parser.add_argument("--tasks", default="", help="Optional comma-separated task override (e.g., T1,T3,T5,T6)")
    parser.add_argument("--repeats", type=int, default=0, help="Optional repeats-per-cell override (e.g., 3 or 5)")
    parser.add_argument("--work-dir", type=Path, default=DEFAULT_WORK)
    parser.add_argument("--runs-dir", type=Path, default=DEFAULT_RUNS)
    parser.add_argument("--out-csv", type=Path, default=ROOT / "results.csv")
    args = parser.parse_args()

    if args.tasks.strip():
        task_ids = [t.strip().upper() for t in args.tasks.split(",") if t.strip()]
        unknown = [t for t in task_ids if t not in TASKS]
        if unknown:
            raise SystemExit(f"Unknown task ID(s): {', '.join(unknown)}. Valid: {', '.join(TASKS)}")
    else:
        task_ids = ["T1", "T3", "T6"] if args.mode == "pilot" else ["T1", "T2", "T3", "T4", "T5", "T6"]

    if args.repeats < 0:
        raise SystemExit("--repeats must be >= 0")
    repeats = args.repeats if args.repeats > 0 else (3 if args.mode == "pilot" else 5)
    schedule = build_schedule(task_ids, repeats)

    effective_mode = "custom" if (args.tasks.strip() or args.repeats > 0) else args.mode
    print(
        f"Mode={effective_mode} | Model={args.kiro_model or '<unset>'} | Effort={args.effort} "
        f"| Tasks={','.join(task_ids)} | Repeats={repeats} | Total runs={len(schedule)}"
    )
    if not args.execute:
        print("DRY RUN (pass --execute --kiro-model <ID> to run live Kiro CLI sessions):")
        for run_id, task, arm in schedule[:9]:
            print(f"  {run_id:20s}  task={task.task_id} ({task.task_label})  arm={arm}")
        if len(schedule) > 9:
            print(f"  ... ({len(schedule) - 9} more runs)")
        return 0

    if not args.kiro_model or args.kiro_model.lower() == "auto":
        raise SystemExit("Please pass an exact --kiro-model <ID> (avoid 'auto' routing drift).")

    preflight_check(require_v3_4=True)
    args.work_dir.mkdir(parents=True, exist_ok=True)
    args.runs_dir.mkdir(parents=True, exist_ok=True)

    base_repo = args.work_dir / "base-repo"
    prepare_base_repo(base_repo)

    # Note: share one clean node_modules into each run via symlink after copying source.
    rows: List[Dict[str, object]] = []
    for run_id, task, arm in schedule:
        run_ws = args.work_dir / run_id
        run_log_dir = args.runs_dir / run_id
        run_log_dir.mkdir(parents=True, exist_ok=True)
        reset_workspace(base_repo, run_ws, arm, task)

        before_gain = snapshot_rtk_gain()
        cmd = [
            "kiro-cli",
            "chat",
            "--v3",
            "--mode",
            "default",
            "--model",
            args.kiro_model,
            "--effort",
            args.effort,
            "--no-interactive",
            "--trust-all-tools",
            "--workspace-trust=trusted",
            "--output-format",
            "stream-json",
            task.prompt,
        ]
        started = time.monotonic()
        env = os.environ.copy()
        proc = subprocess.run(cmd, cwd=run_ws, env=env, capture_output=True, text=True, check=False)
        duration_sec = round(time.monotonic() - started, 2)
        after_gain = snapshot_rtk_gain()

        (run_log_dir / "stdout.jsonl").write_text(proc.stdout, encoding="utf-8")
        (run_log_dir / "stderr.log").write_text(proc.stderr, encoding="utf-8")
        (run_log_dir / "rtk_gain_before.json").write_text(json.dumps(before_gain, indent=2), encoding="utf-8")
        (run_log_dir / "rtk_gain_after.json").write_text(json.dumps(after_gain, indent=2), encoding="utf-8")

        # Automated pass@1 oracle
        passed = 1 if proc.returncode == 0 else 0
        if passed and task.verify_cmd:
            v = subprocess.run(task.verify_cmd, cwd=run_ws, capture_output=True, text=True, check=False)
            passed = 1 if v.returncode == 0 else 0
        if passed and task.expected_substrings:
            final_text = proc.stdout
            for line in proc.stdout.splitlines():
                if not line.strip():
                    continue
                try:
                    evt = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if evt.get("type") == "runFinished":
                    ft = (evt.get("data") or {}).get("finalText")
                    if isinstance(ft, str):
                        final_text = ft
                        break
            passed = 1 if all(token in final_text for token in task.expected_substrings) else 0

        # Populate verifiable fields; leave credit/token columns ready for exact
        # post-run reconciliation from Kiro usage metrics & tokenizer pass.
        rows.append(
            {
                "run_id": run_id,
                "task_id": task.task_id,
                "task_label": task.task_label,
                "arm": arm,
                "tool_output_tokens": "",
                "credits_used": "",
                "system_steering_tokens": "",
                "conversation_tokens": "",
                "turns": "",
                "rtk_recalls": "",
                "rtk_bypasses": "",
                "pass_at_1": passed,
                "duration_sec": duration_sec,
                "model": args.kiro_model,
                "effort": args.effort,
            }
        )
        shutil.rmtree(run_ws, ignore_errors=True)
        print(f"[done] {run_id} pass={passed} duration={duration_sec}s")

    with args.out_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote skeleton results to {args.out_csv}. Reconcile token/credit columns before running plot_results.py.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
