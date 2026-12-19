#!/usr/bin/env python3
"""Parse Kiro CLI 3.13+ `stream-json` (ACP) logs into filled results-*.csv.

Reads a skeleton CSV emitted by `scripts/run_benchmark.py` plus its matching
`runs/<dir>/<run_id>/stdout.jsonl` files, extracting exact Kiro metering credits,
context breakdown tokens, tool-output tokens, LLM request steps, RTK command
adoption, `rtk recall` / `rtk bypass` counts, and peak context percentage.

Usage:
  python3 scripts/parse_runs.py \
    --runs-dir runs/haiku-5.5-medium \
    --skeleton-csv results-haiku-5.5-medium.csv \
    --out-csv results-haiku-5.5-medium.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List

EXTRA_COLUMNS = [
    "shell_cmds",
    "rtk_cmds",
    "context_usage_pct",
    "peak_ctx_tokens",
    "context_files_tokens",
    "tool_defs_tokens",
    "tool_output_chars",
    "run_error",
]

RTK_CMD_RE = re.compile(r"(?:^|[;&|]\s*|\&\&\s*)rtk\s+")
RTK_RECALL_RE = re.compile(r"\brtk\s+recall\b")
RTK_BYPASS_RE = re.compile(r"\brtk\s+bypass\b|KIRO_RTK_DISABLE=1|RTK_DISABLED=1")


def approx_tokens(text: str) -> int:
    if not text:
        return 0
    return math.ceil(len(text.encode("utf-8")) / 4)


def parse_stdout_jsonl(jsonl_path: Path) -> Dict[str, Any]:
    credits_used: float | None = None
    context_usage_pct: float | None = None
    context_files_tokens = 0
    tool_defs_tokens = 0
    prompt_tokens = 0
    llm_requests = 0
    tool_output_chars = 0
    tool_output_bytes = 0
    assistant_text_parts: List[str] = []
    shell_cmds = 0
    rtk_cmds = 0
    rtk_recalls = 0
    rtk_bypasses = 0
    run_error = ""

    for raw_line in jsonl_path.read_text(encoding="utf-8", errors="replace").splitlines():
        raw_line = raw_line.strip()
        if not raw_line:
            continue
        try:
            obj = json.loads(raw_line)
        except json.JSONDecodeError:
            continue

        evt_type = obj.get("type")
        data = obj.get("data") or {}

        if evt_type == "metadata":
            mu = data.get("meteringUsage") or []
            if mu and isinstance(mu[0], dict) and mu[0].get("value") is not None:
                credits_used = float(mu[0]["value"])
            if data.get("contextUsagePercentage") is not None:
                context_usage_pct = float(data["contextUsagePercentage"])
            continue

        if evt_type == "runError":
            run_error = str(data.get("errorType") or "runError")
            continue

        if evt_type == "runFinished":
            ft = data.get("finalText")
            if isinstance(ft, str):
                assistant_text_parts.append(ft)
            continue

        if evt_type != "sessionUpdate":
            continue

        upd = data.get("update") or {}
        su = upd.get("sessionUpdate")

        if su == "tool_call":
            ri = upd.get("rawInput") or {}
            if isinstance(ri, dict) and isinstance(ri.get("command"), str):
                cmd = ri["command"]
                shell_cmds += 1
                if RTK_CMD_RE.search(cmd):
                    rtk_cmds += 1
                rtk_recalls += len(RTK_RECALL_RE.findall(cmd))
                rtk_bypasses += len(RTK_BYPASS_RE.findall(cmd))
            continue

        if su == "tool_call_update" and upd.get("status") in ("completed", "failed"):
            ro = upd.get("rawOutput")
            if isinstance(ro, dict):
                out_str = ro.get("output")
                if isinstance(out_str, str):
                    tool_output_chars += len(out_str)
                    tool_output_bytes += len(out_str.encode("utf-8"))
                else:
                    blob = json.dumps(ro, ensure_ascii=False)
                    tool_output_chars += len(blob)
                    tool_output_bytes += len(blob.encode("utf-8"))
            elif isinstance(ro, str):
                tool_output_chars += len(ro)
                tool_output_bytes += len(ro.encode("utf-8"))
            continue

        if su == "session_info_update":
            meta = (upd.get("_meta") or {}).get("kiro") or {}
            bd = meta.get("breakdown")
            if isinstance(bd, dict):
                cf = bd.get("contextFiles")
                tl = bd.get("tools")
                yp = bd.get("yourPrompts")
                if isinstance(cf, dict) and isinstance(cf.get("tokens"), (int, float)):
                    context_files_tokens = max(context_files_tokens, int(cf["tokens"]))
                if isinstance(tl, dict) and isinstance(tl.get("tokens"), (int, float)):
                    tool_defs_tokens = max(tool_defs_tokens, int(tl["tokens"]))
                if isinstance(yp, dict) and isinstance(yp.get("tokens"), (int, float)):
                    prompt_tokens = max(prompt_tokens, int(yp["tokens"]))
            if meta.get("kind") == "turn_completion":
                req_ids = meta.get("requestIds")
                if isinstance(req_ids, list):
                    llm_requests += len(req_ids)

    assistant_tokens = approx_tokens("\n".join(assistant_text_parts))
    tool_output_tokens = math.ceil(tool_output_bytes / 4) if tool_output_bytes else 0
    peak_ctx_tokens = (
        round((context_usage_pct / 100.0) * 1_000_000) if context_usage_pct is not None else 0
    )
    return {
        "credits_used": f"{credits_used:.6f}" if credits_used is not None else "",
        "tool_output_tokens": tool_output_tokens,
        "system_steering_tokens": context_files_tokens + tool_defs_tokens,
        "conversation_tokens": prompt_tokens + assistant_tokens,
        "turns": llm_requests,
        "rtk_recalls": rtk_recalls,
        "rtk_bypasses": rtk_bypasses,
        "shell_cmds": shell_cmds,
        "rtk_cmds": rtk_cmds,
        "context_usage_pct": f"{context_usage_pct:.4f}" if context_usage_pct is not None else "",
        "peak_ctx_tokens": peak_ctx_tokens,
        "context_files_tokens": context_files_tokens,
        "tool_defs_tokens": tool_defs_tokens,
        "tool_output_chars": tool_output_chars,
        "run_error": run_error,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Parse Kiro stream-json runs into results CSV.")
    parser.add_argument("--runs-dir", type=Path, required=True)
    parser.add_argument("--skeleton-csv", type=Path, required=True)
    parser.add_argument("--out-csv", type=Path, required=True)
    args = parser.parse_args()

    with args.skeleton_csv.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        base_cols = list(reader.fieldnames or [])
        rows = list(reader)

    out_cols = base_cols + [c for c in EXTRA_COLUMNS if c not in base_cols]
    enriched: List[Dict[str, Any]] = []
    missing = 0
    for row in rows:
        jsonl = args.runs_dir / row["run_id"] / "stdout.jsonl"
        if not jsonl.exists():
            missing += 1
            enriched.append(row)
            continue
        parsed = parse_stdout_jsonl(jsonl)
        merged = dict(row)
        merged.update(parsed)
        enriched.append(merged)

    with args.out_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=out_cols)
        writer.writeheader()
        writer.writerows(enriched)

    print(f"Parsed {len(enriched) - missing}/{len(enriched)} runs -> {args.out_csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
