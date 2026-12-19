#!/usr/bin/env python3
"""Plot 3-model net basket comparison: With vs. Without broken `rtk lint` (T4).

Reads all 6 `results-*.csv` cells (Haiku / Sonnet / Opus 5.5 x medium / high)
and plots side-by-side horizontal bars of net % credits saved (Hook vs Baseline):
  Left panel:  4-task basket (T1 + T3 + T4 + T7) — stock hook
  Right panel: 3-task basket (T1 + T3 + T7) — excluding broken `rtk lint` (T4)
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from statistics import median
from typing import Dict, List, Tuple

CELLS: List[Tuple[str, str]] = [
    ("Haiku 5.5 (medium)", "results-haiku-5.5-medium-all8.csv"),
    ("Haiku 5.5 (high)", "results-haiku-5.5-high-parsed.csv"),
    ("Sonnet 5.5 (medium)", "results-sonnet-5.5-medium-parsed.csv"),
    ("Sonnet 5.5 (high)", "results-sonnet-5.5-high-parsed.csv"),
    ("Opus 5.5 (medium)", "results-opus-5.5-medium-parsed.csv"),
    ("Opus 5.5 (high)", "results-opus-5.5-high-parsed.csv"),
]

PALETTES = {
    "light": {
        "bg": "#FFFFFF",
        "fg": "#1F2937",
        "muted": "#6B7280",
        "grid": "#E5E7EB",
        "zero": "#94A3B8",
        "good": "#009E73",  # Okabe-Ito teal-green
        "bad": "#D55E00",   # Okabe-Ito vermilion
    },
    "dark": {
        "bg": "#0F172A",
        "fg": "#F1F5F9",
        "muted": "#94A3B8",
        "grid": "#1E293B",
        "zero": "#64748B",
        "good": "#34D399",
        "bad": "#FB7185",
    },
}


def basket_pct_saved(rows: List[Dict[str, str]], tasks: Tuple[str, ...]) -> Tuple[float, float]:
    b_sum = 0.0
    h_sum = 0.0
    for tid in tasks:
        b_vals = [float(r["credits_used"]) for r in rows if r["task_id"] == tid and r["arm"] == "baseline"]
        h_vals = [float(r["credits_used"]) for r in rows if r["task_id"] == tid and r["arm"] == "hook"]
        b_sum += median(b_vals)
        h_sum += median(h_vals)
    abs_saved = b_sum - h_sum
    pct_saved = (abs_saved / b_sum * 100.0) if b_sum > 0 else 0.0
    return pct_saved, abs_saved


def main() -> int:
    parser = argparse.ArgumentParser(description="Plot 3-model net basket savings chart.")
    parser.add_argument("--out-dir", type=Path, default=Path("charts"))
    parser.add_argument("--theme", choices=("light", "dark"), default="light")
    args = parser.parse_args()

    try:
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise SystemExit("matplotlib is required.") from exc

    labels, with_t4, without_t4 = [], [], []
    for label, path_str in CELLS:
        rows = [
            r
            for r in csv.DictReader(Path(path_str).open(encoding="utf-8"))
            if not r.get("run_error", "").strip()
        ]
        labels.append(label)
        with_t4.append(basket_pct_saved(rows, ("T1", "T3", "T4", "T7")))
        without_t4.append(basket_pct_saved(rows, ("T1", "T3", "T7")))

    pal = PALETTES[args.theme]
    ys = list(range(len(labels)))
    fig, (ax_l, ax_r) = plt.subplots(1, 2, figsize=(12.8, 5.2), dpi=200, sharey=True)
    fig.patch.set_facecolor(pal["bg"])

    panels = [
        (ax_l, with_t4, "Stock Hook: T1 + T3 + T4 + T7 (incl. broken rtk lint)", (-30, 48)),
        (ax_r, without_t4, "Excluding rtk lint: T1 + T3 + T7 only", (-4, 56)),
    ]
    for ax, data, title, xlim in panels:
        ax.set_facecolor(pal["bg"])
        ax.axvline(0, color=pal["zero"], linewidth=1.0, zorder=2)
        ax.xaxis.grid(True, linestyle="--", linewidth=0.7, color=pal["grid"], zorder=0)
        ax.set_axisbelow(True)
        pcts = [d[0] for d in data]
        colors = [pal["good"] if v >= 0 else pal["bad"] for v in pcts]
        ax.barh(ys, pcts, height=0.58, color=colors, zorder=3)
        for y, (pct, abs_cr) in zip(ys, data):
            ha = "left" if pct >= 0 else "right"
            pad = 1.2 if pct >= 0 else -1.2
            ax.text(
                pct + pad,
                y,
                f"{pct:+.1f}%  ({abs_cr:+.3f} cr)",
                va="center",
                ha=ha,
                fontsize=8.3,
                fontweight="bold",
                color=pal["good"] if pct >= 0 else pal["bad"],
            )
        ax.set_title(title, fontsize=10.0, fontweight="bold", color=pal["fg"], pad=12)
        ax.set_xlim(*xlim)
        ax.set_xlabel("Net Credits Saved (%, positive = cheaper with RTK Hook)", fontsize=8.8, color=pal["muted"], labelpad=8)
        ax.tick_params(axis="x", colors=pal["muted"], labelsize=8.5)
        for spine in ("top", "right"):
            ax.spines[spine].set_visible(False)
        for spine in ("left", "bottom"):
            ax.spines[spine].set_color(pal["grid"])

    ax_l.set_yticks(ys)
    ax_l.set_yticklabels(labels, fontsize=9.5, color=pal["fg"])
    ax_l.invert_yaxis()

    fig.text(
        0.03,
        0.96,
        "Net 3-Model Basket: One Broken Filter Turns Green into Red",
        fontsize=13.5,
        fontweight="bold",
        color=pal["fg"],
        va="top",
    )
    fig.text(
        0.03,
        0.905,
        "Sum of per-task median credits across Claude 5.5 (Haiku, Sonnet, Opus) — Hook vs. Baseline",
        fontsize=9.0,
        color=pal["muted"],
        va="top",
    )
    fig.text(
        0.03,
        0.02,
        "Every single model x effort cell flips net-positive once the broken rtk 1.4.0 `rtk lint` rewrite (T4) is excluded.",
        fontsize=7.7,
        color=pal["muted"],
    )
    plt.subplots_adjust(left=0.18, right=0.97, top=0.77, bottom=0.16, wspace=0.07)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    suffix = "" if args.theme == "light" else "-dark"
    out_path = args.out_dir / f"chart-5-3model-net-basket{suffix}.png"
    fig.savefig(out_path, facecolor=pal["bg"])
    plt.close(fig)
    print(f"Wrote {out_path.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
