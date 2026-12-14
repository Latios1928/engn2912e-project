#!/usr/bin/env python3
"""Scenario 3 with and without pads, on the old and on Martin's macro: report figures and table.

    python3 mixed/pads/compare_s3.py -o mixed/pads/compare_s3/fig \\
        "old macro, no pads=mixed/pads/compare_s3/gls_ms_pex_nopads_old_tmax2n_s3.raw" \\
        "old macro, all pads=mixed/pads/compare_s3/gls_ms_pex_allpads_r34_s3.raw" ...

Every run: scenario 3 alone, SETTLE=500, RUN=1500, PEX macro (librelane/snn_top/gls_ms,
make run [PADS=all] SCEN_FIRST=3 SCEN_LAST=3). Labels say "old"/"First" or "Martin"/"Final" (colour = macro) and
"no pads"/"pads" (dashed = no pads, solid = pads). For a pads run the neuron's own output is
the macro pin (spike_core / u_snn_analog.spike) and spike[k] is the package pin after the pad;
for a no-pads run spike[k] is the macro pin.

Writes
  <o>_spikes.png   each firing neuron: its spikes in the run window, one row per run, with the
                   first-spike time and the spike count
  <o>_vmem.png     membrane voltage of neurons 1, 3, 4 up to their first spikes, runs overlaid
  <o>_shape.png    one spike of neuron 1 and of neuron 4 at the macro pin (runs overlaid), and
                   at the package pin for the pads runs
  <o>_table.md     per run and neuron: spikes, first spike, and the spike shape (peak, 10-90 %
                   rise, width above 1.65 V) at the macro pin and, with pads, at the package pin
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import snn_waves  # noqa: E402

VTH = 1.65
RUN0 = (15 + 30 + 500 + 3) * 1e-6          # run window start (snn_waves.windows, SETTLE=500)
RUN_US = 1500
NEURONS = {0: "input 0", 1: "input 1", 2: "hidden 0", 3: "hidden 1", 4: "output"}
FIRING = [1, 3, 4]                          # scenario 3 fires 11010
COLORS = {"old": "#257de0", "Martin": "#f47230"}
INK, INK2, GRIDC = "#1a1a1a", "#666666", "#e6e6e6"


def macro_pin(sig, k):
    for key in (f"spike_core[{k}]",):   # pads run: the macro output before the output pad
        if key in sig:
            return sig[key]
    return sig[f"spike[{k}]"]


def package_pin(sig, k):
    return sig[f"spike[{k}]"] if f"spike_core[{k}]" in sig else None


def shape(t, v, e):
    """Peak, 10-90 % rise and width above VTH of the spike whose rising VTH crossing is e."""
    a, b = np.searchsorted(t, e - 3e-6), np.searchsorted(t, e + 60e-6)
    tt, vv = t[a:b], v[a:b]
    pk = vv.max()
    t10 = tt[np.argmax(vv >= 0.1 * pk)]
    t90 = tt[np.argmax(vv >= 0.9 * pk)]
    i = np.searchsorted(tt, e)
    below = np.nonzero(vv[i:] < VTH)[0]
    t_end = tt[i + below[0]] if len(below) else tt[-1]
    return pk, t90 - t10, t_end - e


def load(label, path):
    sig = snn_waves.read_raw(path)
    t = sig["time"]
    run = {"label": label, "path": path, "t": t, "sig": sig,
           "macro": "Martin" if ("Martin" in label or "Final" in label) else "old", "pads": "no pads" not in label}
    run["edges"] = {k: snn_waves.rising(t, macro_pin(sig, k)) for k in range(5)}
    run["edges"] = {k: e[(e >= RUN0) & (e <= RUN0 + RUN_US * 1e-6)] for k, e in run["edges"].items()}
    run["vmem"] = find_vmem(sig, t, run["edges"])
    return run


def find_vmem(sig, t, edges):
    """{neuron: saved membrane node}, found from the data: the node that drops right after the
    neuron's own spikes (the reset). The VMEM_k names come from a rename that assumes the old
    macro's neuron numbering, which Martin's layout does not follow, so names are not trusted."""
    out = {}
    for k, e in edges.items():
        if not len(e):
            continue
        best, drop = None, 0.3
        for name in (n for n in sig if "vmem" in n):
            v = sig[name]
            d = np.mean([v[np.searchsorted(t, x - 3e-6)] - v[min(np.searchsorted(t, x + 15e-6), len(v) - 1)]
                         for x in e[:10]])
            if d > drop:
                best, drop = name, d
        if best:
            out[k] = best
    return out


def style(r):
    return dict(color=COLORS[r["macro"]], ls="-" if r["pads"] else "--")


def fig_spikes(runs, out):
    rows = [(k, r) for k in FIRING for r in runs]
    fig, ax = plt.subplots(figsize=(11, 0.42 * len(rows) + 1.6))
    y = len(rows) + len(FIRING) - 1
    yt, yl = [], []
    for k in FIRING:
        ax.text(-12, y + 0.55, f"neuron {k} ({NEURONS[k]})", ha="right", va="center", fontsize=10,
                fontweight="bold", color=INK)
        y -= 1
        for r in runs:
            e = (r["edges"][k] - RUN0) * 1e6
            ax.vlines(e, y + 0.1, y + 0.8, color=COLORS[r["macro"]], lw=1.6,
                      linestyles="solid" if r["pads"] else (0, (2, 1.5)))
            ax.text(-12, y + 0.45, r["label"], ha="right", va="center", fontsize=9, color=INK2)
            if len(e):
                ax.text(RUN_US + 12, y + 0.45, f"first {e[0]:.0f} µs, {len(e)} spikes", ha="left",
                        va="center", fontsize=9, color=INK)
            y -= 1
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.set_yticks([])
    ax.set_xlim(0, RUN_US)
    ax.set_ylim(-0.3, len(rows) + len(FIRING))
    ax.grid(axis="x", color=GRIDC, lw=0.8)
    ax.set_axisbelow(True)
    ax.set_xlabel("time in the run window (µs)")
    ax.set_title("Scenario 3: spikes at the macro pins, with and without pads", fontsize=12, loc="left")
    fig.tight_layout()
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)


def fig_vmem(runs, out):
    fig, axes = plt.subplots(1, len(FIRING), figsize=(12, 3.6), sharey=True)
    for ax, k in zip(axes, FIRING):
        t_end = max((r["edges"][k][0] - RUN0) * 1e6 for r in runs if len(r["edges"][k])) + 40
        missing = []
        for r in runs:
            if k not in r["vmem"]:                   # membrane node not saved in that run
                missing.append(r["label"])
                continue
            t, v = (r["t"] - RUN0) * 1e6, r["sig"][r["vmem"][k]]
            m = (t >= 0) & (t <= t_end)
            ax.plot(t[m], v[m], lw=1.4, label=r["label"], **style(r))
        if missing:
            ax.text(0.02, 0.97, "membrane not saved: " + "; ".join(missing), transform=ax.transAxes,
                    fontsize=7.5, color=INK2, va="top")
        ax.set_title(f"neuron {k} ({NEURONS[k]})", fontsize=10, loc="left")
        ax.set_xlabel("time in the run window (µs)")
        ax.grid(color=GRIDC, lw=0.8)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    axes[0].set_ylabel("membrane voltage (V)")
    axes[0].legend(fontsize=8.5, frameon=False, loc="upper left")
    fig.suptitle("Scenario 3: membrane voltage up to each neuron's first spike", x=0.01, ha="left",
                 fontsize=12)
    fig.tight_layout()
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)


def fig_shape(runs, out):
    fig, axes = plt.subplots(1, 2, figsize=(12, 3.8), sharey=True)
    for ax, k in zip(axes, (1, 4)):
        for r in runs:
            if not len(r["edges"][k]):
                continue
            e = r["edges"][k][0]
            t = (r["t"] - e) * 1e6
            m = (t >= -3) & (t <= 45)
            ax.plot(t[m], macro_pin(r["sig"], k)[m], lw=1.5, label=f"{r['label']}: macro pin", **style(r))
            p = package_pin(r["sig"], k)
            if p is not None:
                ax.plot(t[m], p[m], lw=1.0, color=COLORS[r["macro"]], alpha=0.45,
                        label=f"{r['label']}: package pin (after the pad)")
        ax.axhline(VTH, color=INK2, lw=0.8, ls=":")
        ax.text(44, VTH + 0.05, "1.65 V", ha="right", va="bottom", fontsize=8, color=INK2)
        ax.set_title(f"neuron {k} ({NEURONS[k]}): first spike", fontsize=10, loc="left")
        ax.set_xlabel("time from the rising 1.65 V crossing (µs)")
        ax.grid(color=GRIDC, lw=0.8)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    axes[0].set_ylabel("voltage (V)")
    axes[-1].legend(fontsize=8, frameon=False, loc="upper right")
    fig.suptitle("Scenario 3: spike shape at the macro pin and after the output pad", x=0.01,
                 ha="left", fontsize=12)
    fig.tight_layout()
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)


def table(runs, out):
    lines = ["| run | neuron | spikes | first spike (µs) | peak (V) | rise 10-90 (µs) | width > 1.65 V (µs) "
             "| package pin: width (µs) |", "|---|---|---|---|---|---|---|---|"]
    for k in FIRING:
        for r in runs:
            e = r["edges"][k]
            if not len(e):
                lines.append(f"| {r['label']} | {k} | 0 | | | | | |")
                continue
            sh = np.array([shape(r["t"], macro_pin(r["sig"], k), x) for x in e])
            p = package_pin(r["sig"], k)
            pin = ""
            if p is not None:
                ep = snn_waves.rising(r["t"], p)
                ep = ep[(ep >= RUN0) & (ep <= RUN0 + RUN_US * 1e-6)]
                pin = f"{np.mean([shape(r['t'], p, x)[2] for x in ep]) * 1e6:.2f}"
            lines.append(f"| {r['label']} | {k} | {len(e)} | {(e[0] - RUN0) * 1e6:.0f} | {sh[:, 0].mean():.2f} "
                         f"| {sh[:, 1].mean() * 1e6:.2f} | {sh[:, 2].mean() * 1e6:.2f} "
                         f"(min {sh[:, 2].min() * 1e6:.2f}, max {sh[:, 2].max() * 1e6:.2f}) | {pin} |")
    Path(out).write_text("Shape values: mean over all spikes of the neuron in the run window "
                         "(width: also min and max).\n\n" + "\n".join(lines) + "\n")
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", help='"label=path.raw"; label contains "old"/"Martin" and "no pads"/"pads"')
    ap.add_argument("-o", required=True, help="output prefix")
    a = ap.parse_args()
    runs = [load(*s.split("=", 1)) for s in a.runs]
    fig_spikes(runs, f"{a.o}_spikes.png")
    fig_vmem(runs, f"{a.o}_vmem.png")
    fig_shape(runs, f"{a.o}_shape.png")
    table(runs, f"{a.o}_table.md")


if __name__ == "__main__":
    main()
