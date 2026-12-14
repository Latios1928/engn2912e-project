#!/usr/bin/env python3
"""Report figure: inhibition at the output neuron, scenario 7 (hid0 -> out = -15 against
hid1 -> out = +15: the output stays silent) beside scenario 8 (the same network with
hid0 -> out = 0: the output fires). Spikes of every neuron and the two input pulse trains,
in the first <window> us of the run window, from the runs of mixed/results_tables.py.

    python3 mixed/results_fig.py mixed/results_runs/gls_ms_pex_trial1_10n -o fig.png [--window 1000]
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import snn_waves  # noqa: E402

SETTLE, RUN = 4000, 3000
ROWS = [("pulse 0", "pulse[0]"), ("pulse 1", "pulse[1]"), ("input 0", "spike[0]"), ("input 1", "spike[1]"),
        ("hidden 0", "spike[2]"), ("hidden 1", "spike[3]"), ("output", "spike[4]")]
BLUE, GRAY, INK, INK2, GRIDC = "#257de0", "#9c9c9c", "#1a1a1a", "#666666", "#e6e6e6"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prefix", help="run prefix, <prefix>_s7.raw and <prefix>_s8.raw")
    ap.add_argument("-o", required=True)
    ap.add_argument("--window", type=float, default=1000, help="us of the run window shown")
    a = ap.parse_args()
    fig, axes = plt.subplots(1, 2, figsize=(12, 3.9), sharey=True)
    titles = {7: "Scenario 7: hid0 → out = −15 against hid1 → out = +15",
              8: "Scenario 8: hid0 → out = 0 (control)"}
    for ax, s in zip(axes, (7, 8)):
        sig = snn_waves.read_raw(f"{a.prefix}_s{s}.raw")
        t = sig["time"]
        (_, _, r0, _), = snn_waves.windows(1, s, SETTLE, RUN)
        x1 = a.window * 1e-6
        for i, (label, key) in enumerate(ROWS):
            y = len(ROWS) - 1 - i
            e = snn_waves.rising(t, sig[key])
            e = (e[(e >= r0) & (e <= r0 + x1)] - r0) * 1e6
            color = GRAY if key.startswith("pulse") else BLUE
            ax.vlines(e, y + 0.12, y + 0.82, color=color, lw=1.6)
            n = len(e)
            ax.text(a.window * 1.01, y + 0.47, f"{n}" if n else "silent", fontsize=8.5, va="center",
                    color=INK if n else INK2)
        ax.set_title(titles[s], fontsize=10, loc="left")
        ax.set_xlim(0, a.window)
        ax.set_xlabel("time after the inputs are enabled (µs)")
        ax.grid(axis="x", color=GRIDC, lw=0.8)
        ax.set_axisbelow(True)
        for sp in ("top", "right", "left"):
            ax.spines[sp].set_visible(False)
        ax.tick_params(axis="y", length=0)
    axes[0].set_yticks([len(ROWS) - 1 - i + 0.47 for i in range(len(ROWS))])
    axes[0].set_yticklabels([r[0] for r in ROWS], fontsize=9.5)
    axes[0].set_ylim(-0.2, len(ROWS))
    fig.text(0.995, 0.02, "count in the window shown", ha="right", fontsize=8, color=INK2)
    fig.tight_layout()
    fig.savefig(a.o, dpi=200, bbox_inches="tight")


if __name__ == "__main__":
    main()
