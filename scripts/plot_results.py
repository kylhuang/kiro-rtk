#!/usr/bin/env python3
"""Generate publication-ready horizontal bar charts for dev.to from results.csv.

Expected CSV columns:
  run_id,task_id,task_label,arm,tool_output_tokens,credits_used,
  system_steering_tokens,conversation_tokens,turns,rtk_recalls,
  rtk_bypasses,pass_at_1,duration_sec

Arms:
  baseline   - Raw Kiro without RTK
  steering   - .kiro/steering/rtk.md only (no PreToolUse rewrite)
  hook       - Kiro PreToolUse hook + `rtk rewrite`

Usage:
  python3 scripts/plot_results.py results.csv --out-dir charts --theme light
  python3 scripts/plot_results.py results.csv --out-dir charts --theme dark
"""

from __future__ import annotations

import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path
from statistics import median
from typing import Dict, List, Tuple

REQUIRED_COLUMNS = {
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
}

PALETTES = {
    "light": {
        "bg": "#FFFFFF",
        "panel": "#FFFFFF",
        "fg": "#1F2937",
        "muted": "#6B7280",
        "grid": "#E5E7EB",
        "baseline": "#94A3B8",  # neutral slate
        "steering": "#E69F00",  # Okabe-Ito orange
        "hook": "#0072B2",      # Okabe-Ito blue
        "saving_pos": "#009E73",  # Okabe-Ito teal-green
        "saving_neg": "#D55E00",  # Okabe-Ito vermilion
        "stack_sys": "#64748B",
        "stack_conv": "#94A3B8",
        "stack_tool": "#0072B2",
        "stack_tool_base": "#CBD5E1",
    },
    "dark": {
        "bg": "#0F172A",
        "panel": "#0F172A",
        "fg": "#F1F5F9",
        "muted": "#94A3B8",
        "grid": "#1E293B",
        "baseline": "#64748B",
        "steering": "#F0B429",
        "hook": "#38BDF8",
        "saving_pos": "#34D399",
        "saving_neg": "#FB7185",
        "stack_sys": "#475569",
        "stack_conv": "#94A3B8",
        "stack_tool": "#38BDF8",
        "stack_tool_base": "#64748B",
    },
}

ARM_LABELS = {
    "baseline": "Baseline (Raw Kiro)",
    "steering": "RTK via Steering Only",
    "hook": "RTK via PreToolUse Hook",
}


def percentile(values: List[float], p: float) -> float:
    if not values:
        return 0.0
    xs = sorted(values)
    k = (len(xs) - 1) * p
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return xs[int(k)]
    return xs[f] * (c - k) + xs[c] * (k - f)


def load_rows(csv_path: Path) -> List[Dict[str, str]]:
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        fieldnames = set(reader.fieldnames or [])
        missing = sorted(REQUIRED_COLUMNS - fieldnames)
        if missing:
            raise ValueError(f"Missing required CSV columns: {', '.join(missing)}")
        rows = [
            row
            for row in reader
            if row.get("task_id", "").strip() and not row.get("run_error", "").strip()
        ]
    if not rows:
        raise ValueError("CSV contains no data rows.")
    return rows


def summarize(
    rows: List[Dict[str, str]], metric: str
) -> Tuple[List[Tuple[str, str]], Dict[Tuple[str, str], Tuple[float, float, float, int]]]:
    groups: Dict[Tuple[str, str], List[float]] = defaultdict(list)
    task_order: List[Tuple[str, str]] = []
    seen = set()

    for row in rows:
        tid = row["task_id"].strip()
        label = row["task_label"].strip()
        arm = row["arm"].strip().lower()
        val = float(row[metric])
        if (tid, label) not in seen:
            seen.add((tid, label))
            task_order.append((tid, label))
        groups[(tid, arm)].append(val)

    stats: Dict[Tuple[str, str], Tuple[float, float, float, int]] = {}
    for key, vals in groups.items():
        stats[key] = (median(vals), percentile(vals, 0.25), percentile(vals, 0.75), len(vals))
    return sorted(task_order, key=lambda item: item[0]), stats


def fmt_delta(base: float, target: float) -> Tuple[str, bool]:
    if base <= 0:
        return ("n/a", True)
    pct = (target - base) / base * 100.0
    if pct <= 0:
        return (f"{pct:.1f}%", True)
    return (f"+{pct:.1f}%", False)


def plot_grouped_barh(
    plt,
    tasks: List[Tuple[str, str]],
    stats: Dict[Tuple[str, str], Tuple[float, float, float, int]],
    arms: List[str],
    title: str,
    subtitle: str,
    xlabel: str,
    value_fmt: str,
    palette: Dict[str, str],
    out_path: Path,
) -> None:
    n_tasks = len(tasks)
    n_arms = len(arms)
    fig_h = max(4.2, 1.35 * n_tasks + 1.8)
    fig, ax = plt.subplots(figsize=(10.5, fig_h), dpi=200)
    fig.patch.set_facecolor(palette["bg"])
    ax.set_facecolor(palette["panel"])

    bar_h = 0.74 / max(n_arms, 1)
    y_centers = list(range(n_tasks))
    max_x = 0.0
    for (_, arm), (med, _q1, q3, _) in stats.items():
        if arm in arms:
            max_x = max(max_x, med, q3)
    x_limit = max_x * 1.30 if max_x > 0 else 1.0

    for i, arm in enumerate(arms):
        offset = (i - (n_arms - 1) / 2.0) * bar_h
        ys = [yc + offset for yc in y_centers]
        meds, err_lo, err_hi = [], [], []
        for tid, _ in tasks:
            med, q1, q3, _ = stats.get((tid, arm), (0.0, 0.0, 0.0, 0))
            meds.append(med)
            err_lo.append(max(0.0, med - q1))
            err_hi.append(max(0.0, q3 - med))

        bars = ax.barh(
            ys,
            meds,
            height=bar_h * 0.88,
            color=palette[arm],
            label=ARM_LABELS[arm],
            zorder=3,
            edgecolor="none",
        )
        ax.errorbar(
            meds,
            ys,
            xerr=[err_lo, err_hi],
            fmt="none",
            ecolor=palette["fg"],
            elinewidth=0.9,
            capsize=2.5,
            alpha=0.55,
            zorder=4,
        )

        for idx, (bar, med, hi) in enumerate(zip(bars, meds, err_hi)):
            tid = tasks[idx][0]
            txt = format(med, value_fmt)
            x_text = med + hi + x_limit * 0.012
            if arm == "hook" and "baseline" in arms and (tid, "baseline") in stats:
                base_med = stats[(tid, "baseline")][0]
                delta_str, is_good = fmt_delta(base_med, med)
                ax.text(
                    x_text,
                    bar.get_y() + bar.get_height() / 2.0,
                    f"{txt}  ({delta_str})",
                    va="center",
                    ha="left",
                    fontsize=8.5,
                    fontweight="bold",
                    color=palette["saving_pos"] if is_good else palette["saving_neg"],
                )
            else:
                ax.text(
                    x_text,
                    bar.get_y() + bar.get_height() / 2.0,
                    txt,
                    va="center",
                    ha="left",
                    fontsize=8.2,
                    color=palette["fg"],
                )

    ax.set_yticks(y_centers)
    ax.set_yticklabels([f"{tid}  {label}" for tid, label in tasks], fontsize=9.5, color=palette["fg"])
    ax.invert_yaxis()
    ax.set_xlim(0, x_limit)
    ax.set_xlabel(xlabel, fontsize=9.5, color=palette["muted"], labelpad=8)
    ax.tick_params(axis="x", colors=palette["muted"], labelsize=8.5)
    ax.xaxis.grid(True, linestyle="--", linewidth=0.7, color=palette["grid"], zorder=0)
    ax.set_axisbelow(True)

    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color(palette["grid"])

    fig.text(0.03, 0.96, title, fontsize=13.5, fontweight="bold", color=palette["fg"], va="top")
    fig.text(0.03, 0.915, subtitle, fontsize=9.0, color=palette["muted"], va="top")
    ax.legend(
        loc="upper right",
        frameon=False,
        fontsize=8.5,
        labelcolor=palette["fg"],
        ncol=n_arms,
        bbox_to_anchor=(1.0, 1.09),
    )

    fig.text(
        0.03,
        0.015,
        "Bars show median across runs; whiskers show IQR (p25-p75). Delta compares Hook vs. Baseline.",
        fontsize=7.6,
        color=palette["muted"],
    )
    plt.subplots_adjust(left=0.28, right=0.96, top=0.81, bottom=0.14)
    fig.savefig(out_path, facecolor=palette["bg"])
    plt.close(fig)


def plot_context_breakdown(
    plt,
    rows: List[Dict[str, str]],
    palette: Dict[str, str],
    out_path: Path,
) -> None:
    """Stacked bar illustrating fixed overhead vs. compressible tool output."""
    arm_buckets: Dict[str, Dict[str, List[float]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        arm = row["arm"].strip().lower()
        if arm not in ("baseline", "steering", "hook"):
            continue
        arm_buckets[arm]["sys"].append(float(row["system_steering_tokens"]))
        arm_buckets[arm]["conv"].append(float(row["conversation_tokens"]))
        if row.get("peak_ctx_tokens"):
            residual = max(
                0.0,
                float(row["peak_ctx_tokens"])
                - float(row["system_steering_tokens"])
                - float(row["conversation_tokens"]),
            )
            arm_buckets[arm]["tool"].append(residual)
        else:
            arm_buckets[arm]["tool"].append(float(row["tool_output_tokens"]))

    arms = [a for a in ("baseline", "steering", "hook") if a in arm_buckets]
    if len(arms) < 2:
        return

    sys_vals = [median(arm_buckets[a]["sys"]) for a in arms]
    conv_vals = [median(arm_buckets[a]["conv"]) for a in arms]
    tool_vals = [median(arm_buckets[a]["tool"]) for a in arms]
    totals = [s + c + t for s, c, t in zip(sys_vals, conv_vals, tool_vals)]
    max_tot = max(totals) if totals else 1.0

    fig, ax = plt.subplots(figsize=(9.5, 4.0), dpi=200)
    fig.patch.set_facecolor(palette["bg"])
    ax.set_facecolor(palette["panel"])

    ys = list(range(len(arms)))
    ax.barh(ys, sys_vals, height=0.52, color=palette["stack_sys"], label="System / Steering (Fixed)", zorder=3)
    ax.barh(
        ys,
        conv_vals,
        left=sys_vals,
        height=0.52,
        color=palette["stack_conv"],
        label="Conversation / User Turns",
        zorder=3,
    )
    left_tool = [s + c for s, c in zip(sys_vals, conv_vals)]
    ax.barh(
        ys,
        tool_vals,
        left=left_tool,
        height=0.52,
        color=palette["stack_tool"],
        label="Tool Output (RTK Target)",
        zorder=3,
    )

    base_total = totals[0]
    for y, tot, arm in zip(ys, totals, arms):
        label = f"{tot:,.0f} tok"
        color = palette["fg"]
        if arm != arms[0] and base_total > 0:
            delta, is_good = fmt_delta(base_total, tot)
            label = f"{tot:,.0f} tok  ({delta})"
            color = palette["saving_pos"] if is_good else palette["saving_neg"]
        ax.text(tot + max_tot * 0.015, y, label, va="center", ha="left", fontsize=9.0, fontweight="bold", color=color)

    ax.set_yticks(ys)
    ax.set_yticklabels([ARM_LABELS[a] for a in arms], fontsize=9.5, color=palette["fg"])
    ax.invert_yaxis()
    ax.set_xlim(0, max_tot * 1.28)
    ax.set_xlabel("Median Input Context Tokens per Run", fontsize=9.5, color=palette["muted"], labelpad=8)
    ax.tick_params(axis="x", colors=palette["muted"], labelsize=8.5)
    ax.xaxis.grid(True, linestyle="--", linewidth=0.7, color=palette["grid"], zorder=0)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color(palette["grid"])

    fig.text(
        0.03,
        0.95,
        "Why Tool-Output Savings != End-to-End Token Savings",
        fontsize=13.0,
        fontweight="bold",
        color=palette["fg"],
        va="top",
    )
    fig.text(
        0.03,
        0.885,
        "RTK only compresses the blue segment; fixed system/steering context sets the floor.",
        fontsize=9.0,
        color=palette["muted"],
        va="top",
    )
    ax.legend(
        loc="upper right",
        frameon=False,
        fontsize=8.3,
        labelcolor=palette["fg"],
        ncol=3,
        bbox_to_anchor=(1.0, 1.15),
    )
    plt.subplots_adjust(left=0.25, right=0.95, top=0.75, bottom=0.19)
    fig.savefig(out_path, facecolor=palette["bg"])
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description="Plot RTK x AWS Kiro benchmark results.")
    parser.add_argument("csv_path", type=Path, help="Path to results.csv")
    parser.add_argument("--out-dir", type=Path, default=Path("charts"), help="Output directory")
    parser.add_argument("--theme", choices=("light", "dark"), default="light", help="Color theme")
    args = parser.parse_args()

    try:
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise SystemExit(
            "matplotlib is required. Install with: python3 -m pip install matplotlib"
        ) from exc

    rows = load_rows(args.csv_path)
    present_arms = [
        a for a in ("baseline", "steering", "hook") if any(r["arm"].strip().lower() == a for r in rows)
    ]
    if not present_arms:
        raise SystemExit("No recognized arms found (expected baseline, steering, hook).")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    palette = PALETTES[args.theme]
    suffix = "" if args.theme == "light" else "-dark"

    metric_col = "peak_ctx_tokens" if all("peak_ctx_tokens" in r and r["peak_ctx_tokens"] for r in rows) else "tool_output_tokens"
    tasks_tok, stats_tok = summarize(rows, metric_col)
    if metric_col == "peak_ctx_tokens":
        tok_title = "Peak Context Window Usage: Before vs. After RTK"
        tok_sub = "Layer 1 — Server-reported Kiro peak context tokens (contextUsagePercentage x 1M, lower is better)"
        tok_xlabel = "Median Peak Context Tokens per Run"
    else:
        tok_title = "Tool-Output Token Usage: Before vs. After RTK"
        tok_sub = "Layer 1 — Direct CLI output tokens entering the Kiro agent context (lower is better)"
        tok_xlabel = "Median Tool-Output Tokens per Run"
    plot_grouped_barh(
        plt,
        tasks_tok,
        stats_tok,
        present_arms,
        title=tok_title,
        subtitle=tok_sub,
        xlabel=tok_xlabel,
        value_fmt=",.0f",
        palette=palette,
        out_path=args.out_dir / f"chart-1-tool-output-tokens{suffix}.png",
    )

    tasks_cr, stats_cr = summarize(rows, "credits_used")
    max_cr = max((m for (_, arm), (m, _, _, _) in stats_cr.items() if arm in present_arms), default=0.0)
    cr_fmt = ".3f" if max_cr < 0.2 else ".2f"
    plot_grouped_barh(
        plt,
        tasks_cr,
        stats_cr,
        present_arms,
        title="End-to-End AWS Kiro Credits: Before vs. After RTK",
        subtitle="Layer 2 — Total billed Kiro credits per task, including retries and recalls (lower is better)",
        xlabel="Median Kiro Credits per Run",
        value_fmt=cr_fmt,
        palette=palette,
        out_path=args.out_dir / f"chart-2-e2e-credits{suffix}.png",
    )

    plot_context_breakdown(
        plt,
        rows,
        palette=palette,
        out_path=args.out_dir / f"chart-3-context-breakdown{suffix}.png",
    )

    print(f"Charts written to {args.out_dir.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
