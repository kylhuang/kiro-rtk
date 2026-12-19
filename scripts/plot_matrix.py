#!/usr/bin/env python3
"""Plot 2-model x 2-effort comparison chart (chart-4-model-effort-matrix.png).

Reads up to four `results-*.csv` files (one per model x effort cell) and plots
two side-by-side horizontal bar panels comparing RTK Hook vs. Baseline:
  Left panel:  Median Credits % Reduction (tests Reasoning Dilution at --effort high)
  Right panel: Median Absolute Credits Saved per Run (shows multiplier impact)

Usage:
  python3 scripts/plot_matrix.py \
    --series "Haiku 5.5 (medium)=results-haiku-5.5-medium.csv" \
    --series "Haiku 5.5 (high)=results-haiku-5.5-high.csv" \
    --series "Opus 5.5 (medium)=results-opus-5.5-medium.csv" \
    --series "Opus 5.5 (high)=results-opus-5.5-high.csv" \
    --out-dir charts --theme light
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import median
from typing import Dict, List, Tuple

PALETTES = {
    "light": {
        "bg": "#FFFFFF",
        "fg": "#1F2937",
        "muted": "#6B7280",
        "grid": "#E5E7EB",
        "zero": "#94A3B8",
        # Paired shades per model family: Haiku (blues), Sonnet (teals), Opus (amber/vermilion)
        "series": ["#56B4E9", "#0072B2", "#66C2A5", "#009E73", "#E69F00", "#D55E00"],
    },
    "dark": {
        "bg": "#0F172A",
        "fg": "#F1F5F9",
        "muted": "#94A3B8",
        "grid": "#1E293B",
        "zero": "#64748B",
        "series": ["#7DD3FC", "#0EA5E9", "#6EE7B7", "#10B981", "#FBBF24", "#FB7185"],
    },
}


def load_cell_deltas(csv_path: Path) -> Tuple[List[Tuple[str, str]], Dict[str, Tuple[float, float]]]:
    """Return task list and {task_id: (pct_saved, abs_credits_saved)} for Hook vs Baseline."""
    buckets: Dict[Tuple[str, str], List[float]] = defaultdict(list)
    tasks_seen: Dict[str, str] = {}
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            tid = row["task_id"].strip()
            arm = row["arm"].strip().lower()
            raw_credits = row.get("credits_used", "").strip()
            if not tid or not raw_credits or arm not in ("baseline", "hook") or row.get("run_error", "").strip():
                continue
            tasks_seen.setdefault(tid, row["task_label"].strip())
            buckets[(tid, arm)].append(float(raw_credits))

    deltas: Dict[str, Tuple[float, float]] = {}
    for tid in tasks_seen:
        b_vals = buckets.get((tid, "baseline"))
        h_vals = buckets.get((tid, "hook"))
        if not b_vals or not h_vals:
            continue
        b_med = median(b_vals)
        h_med = median(h_vals)
        abs_saved = b_med - h_med
        pct_saved = (abs_saved / b_med * 100.0) if b_med > 0 else 0.0
        deltas[tid] = (pct_saved, abs_saved)
    return sorted(tasks_seen.items()), deltas


def main() -> int:
    parser = argparse.ArgumentParser(description="Plot RTK Hook savings across model x effort matrix.")
    parser.add_argument(
        "--series",
        action="append",
        required=True,
        help="Format: 'Display Label=path/to/results.csv' (repeat for each cell)",
    )
    parser.add_argument("--out-dir", type=Path, default=Path("charts"))
    parser.add_argument("--theme", choices=("light", "dark"), default="light")
    args = parser.parse_args()

    try:
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise SystemExit(
            "matplotlib is required. Install with: python3 -m pip install matplotlib"
        ) from exc

    parsed_series: List[Tuple[str, Dict[str, Tuple[float, float]]]] = []
    common_tasks: Dict[str, str] = {}
    for spec in args.series:
        if "=" not in spec:
            raise SystemExit(f"Invalid --series value (expected Label=path): {spec}")
        label, raw_path = spec.split("=", 1)
        tasks, deltas = load_cell_deltas(Path(raw_path.strip()))
        if not deltas:
            raise SystemExit(f"No complete baseline+hook credit rows found in {raw_path.strip()}")
        for tid, tlabel in tasks:
            if tid in deltas:
                common_tasks.setdefault(tid, tlabel)
        parsed_series.append((label.strip(), deltas))

    # Only compare tasks that exist across ALL series for apples-to-apples visuals.
    shared_ids = sorted(
        tid for tid in common_tasks if all(tid in deltas for _, deltas in parsed_series)
    )
    if not shared_ids:
        raise SystemExit("No overlapping task IDs across the provided CSV files.")

    palette = PALETTES[args.theme]
    colors = palette["series"]
    n_tasks = len(shared_ids)
    n_series = len(parsed_series)
    bar_h = 0.80 / max(n_series, 1)
    y_centers = list(range(n_tasks))

    fig_h = max(5.2, (1.85 if n_series > 4 else 1.55) * n_tasks + 2.2)
    fig, (ax_pct, ax_abs) = plt.subplots(1, 2, figsize=(13.6, fig_h), dpi=200, sharey=True)
    fig.patch.set_facecolor(palette["bg"])

    for ax in (ax_pct, ax_abs):
        ax.set_facecolor(palette["bg"])
        ax.axvline(0, color=palette["zero"], linewidth=1.0, zorder=2)
        ax.xaxis.grid(True, linestyle="--", linewidth=0.7, color=palette["grid"], zorder=0)
        ax.set_axisbelow(True)
        ax.tick_params(axis="x", colors=palette["muted"], labelsize=8.5)
        for spine in ("top", "right"):
            ax.spines[spine].set_visible(False)
        for spine in ("left", "bottom"):
            ax.spines[spine].set_color(palette["grid"])

    all_pct = [deltas[tid][0] for _, deltas in parsed_series for tid in shared_ids]
    all_abs = [deltas[tid][1] for _, deltas in parsed_series for tid in shared_ids]
    pct_span = max(abs(min(all_pct, default=0.0)), abs(max(all_pct, default=1.0)), 1.0)
    abs_span = max(abs(min(all_abs, default=0.0)), abs(max(all_abs, default=1.0)), 0.1)

    for i, (label, deltas) in enumerate(parsed_series):
        offset = (i - (n_series - 1) / 2.0) * bar_h
        ys = [yc + offset for yc in y_centers]
        pcts = [deltas[tid][0] for tid in shared_ids]
        abss = [deltas[tid][1] for tid in shared_ids]
        color = colors[i % len(colors)]

        ax_pct.barh(ys, pcts, height=bar_h * 0.88, color=color, label=label, zorder=3)
        ax_abs.barh(ys, abss, height=bar_h * 0.88, color=color, zorder=3)

        for y, val in zip(ys, pcts):
            ha = "left" if val >= 0 else "right"
            pad = pct_span * 0.025 * (1 if val >= 0 else -1)
            ax_pct.text(val + pad, y, f"{val:+.1f}%", va="center", ha=ha, fontsize=7.8, color=palette["fg"])

        for y, val in zip(ys, abss):
            ha = "left" if val >= 0 else "right"
            pad = abs_span * 0.025 * (1 if val >= 0 else -1)
            ax_abs.text(val + pad, y, f"{val:+.2f}", va="center", ha=ha, fontsize=7.8, color=palette["fg"])

    ax_pct.set_yticks(y_centers)
    ax_pct.set_yticklabels([f"{tid}  {common_tasks[tid]}" for tid in shared_ids], fontsize=9.5, color=palette["fg"])
    ax_pct.invert_yaxis()
    ax_pct.set_xlim(min(0.0, min(all_pct)) - pct_span * 0.25, max(0.0, max(all_pct)) + pct_span * 0.28)
    ax_abs.set_xlim(min(0.0, min(all_abs)) - abs_span * 0.25, max(0.0, max(all_abs)) + abs_span * 0.28)

    ax_pct.set_xlabel("Relative Credits Saved (%, positive = cheaper with RTK)", fontsize=9.0, color=palette["muted"], labelpad=8)
    ax_abs.set_xlabel("Absolute Credits Saved per Run (positive = cheaper with RTK)", fontsize=9.0, color=palette["muted"], labelpad=8)

    fig.text(
        0.03,
        0.96,
        "RTK Hook Savings Across Models & Reasoning Effort",
        fontsize=13.5,
        fontweight="bold",
        color=palette["fg"],
        va="top",
    )
    fig.text(
        0.03,
        0.915,
        "Hook vs. Baseline on overlapping tasks — comparing Haiku 5.5, Sonnet 5.5 & Opus 5.5 (--effort medium vs. high)",
        fontsize=9.0,
        color=palette["muted"],
        va="top",
    )
    handles, labels = ax_pct.get_legend_handles_labels()
    legend_cols = 3 if n_series == 6 else min(n_series, 4)
    fig.legend(
        handles,
        labels,
        loc="upper right",
        bbox_to_anchor=(0.98, 0.905),
        frameon=False,
        ncol=legend_cols,
        fontsize=8.3,
        labelcolor=palette["fg"],
    )
    fig.text(
        0.03,
        0.015,
        "Positive values indicate RTK Hook saved credits vs. Baseline (median per cell). Negative values indicate retry/recall/broken-filter cost exceeded savings.",
        fontsize=7.6,
        color=palette["muted"],
    )
    top_margin = 0.77 if n_series > 4 else 0.79
    plt.subplots_adjust(left=0.16, right=0.97, top=top_margin, bottom=0.14, wspace=0.10)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    suffix = "" if args.theme == "light" else "-dark"
    out_path = args.out_dir / f"chart-4-model-effort-matrix{suffix}.png"
    fig.savefig(out_path, facecolor=palette["bg"])
    plt.close(fig)
    print(f"Wrote {out_path.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
