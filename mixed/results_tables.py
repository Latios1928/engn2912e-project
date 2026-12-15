#!/usr/bin/env python3
"""Results tables of the chip: network behaviour and power per scenario, as Markdown and LaTeX.

    python3 mixed/results_tables.py <dir> -o <prefix> [--run-dir librelane/snn_top/runs/<run>]

<dir> holds one gate-level mixed-signal run per scenario, no pads, post-layout macro:
<name>_s<N>.raw, <name>_s<N>.log, <name>_s<N>_digital.vcd (librelane/snn_top/gls_ms,
make run PEX=1 SCEN_FIRST=N SCEN_LAST=N, SETTLE=4000 RUN=3000). The runs should use a fine time
step (TB=mixed/snn_ms_tb_tmax10n.spice): with the default 0.1 us step the spikes come ~6 % late.

Per scenario:
  network  pattern, spike count of each neuron in the 3 ms run window, first-spike times (from
           the testbench log, measured from the start of the run window)
  power    analog macro (VDDA, from SPICE i(Vdd)) in the settle window and in the run window;
           digital (VDDD, OpenSTA report_power on the routed layout with the run's own VCD
           activity, via tools/snn_power.py)
Writes <prefix>.md and <prefix>.tex.
"""
import argparse
import glob
import os
import re
import subprocess
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import snn_waves  # noqa: E402

SETTLE, RUN, VDD = 4000, 3000, 3.3
ORDER = ["output", "hidden 1", "hidden 0", "input 1", "input 0"]   # pattern order, spike[4..0]
EXPECTED = {k: v[2] for k, v in snn_waves.SCENARIOS.items()}
SHORT = {1: "All $+15$, inputs off", 2: "Input 0 only", 3: "in1 $\\rightarrow$ hid1 $\\rightarrow$ out",
         4: "As 3, hid1 $\\rightarrow$ out $= 0$", 5: "As 3, in0 $\\rightarrow$ hid1 $= -15$",
         6: "$-15$ on an input", 7: "Tie at output", 8: "Control for 7"}


def avg(t, y, a, b):
    m = (t >= a) & (t <= b)
    return float(np.trapezoid(y[m], t[m]) / (t[m][-1] - t[m][0]))


def scenario(raw, log, vcd, s, run_dir):
    sig = snn_waves.read_raw(raw)
    t = sig["time"]
    (_, load0, r0, r1), = snn_waves.windows(1, s, SETTLE, RUN)
    counts = []
    for k in range(5):
        e = snn_waves.rising(t, sig[f"spike[{k}]"])
        counts.append(int(((e >= r0) & (e <= r1)).sum()))
    txt = open(log, errors="ignore").read()
    m = re.search(r"(PASS|FAIL) scenario \d+: fired ([01x]+)", txt)
    verdict, fired = (m.group(1), m.group(2)) if m else ("?", "?")
    first = {int(k): int(v) for k, v in re.findall(r"spike\[(\d)\] first at (\d+) us", txt)}
    p_settle = -avg(t, sig["i(vdd)"], load0 + 30e-6, r0) * VDD
    p_run = -avg(t, sig["i(vdd)"], r0, r1) * VDD
    out = subprocess.run([sys.executable, os.path.join(ROOT, "tools/snn_power.py"), raw, vcd, "-o",
                          f"/tmp/results_power_s{s}", "--run-dir", run_dir, "--first", str(s),
                          "--settle", str(SETTLE), "--run", str(RUN)], capture_output=True, text=True).stdout
    d = re.search(r"internal ([\d.]+) uW, switching ([\d.]+) uW, leakage ([\d.]+) nW, total ([\d.]+) uW", out)
    dig = dict(internal=float(d.group(1)), switching=float(d.group(2)), leakage=float(d.group(3)) / 1e3,
               total=float(d.group(4))) if d else None
    return dict(s=s, verdict=verdict, fired=fired, counts=counts, first=first,
                p_settle=p_settle * 1e6, p_run=p_run * 1e6, dig=dig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("-o", required=True)
    ap.add_argument("--run-dir", default=max(glob.glob(os.path.join(ROOT, "librelane/snn_top/runs/*")), key=os.path.getmtime, default=None),
                    help="LibreLane run to report power from (default: the newest)")
    a = ap.parse_args()
    rows = []
    for raw in sorted(glob.glob(os.path.join(a.dir, "*_s[1-8].raw"))):
        s = int(re.search(r"_s(\d)\.raw$", raw).group(1))
        base = raw[:-4]
        rows.append(scenario(raw, base + ".log", base + "_digital.vcd", s, a.run_dir))
    md = ["| # | test | expected | observed | spikes out / hid1 / hid0 / in1 / in0 | first spike (µs) "
          "| analog settle / run (µW) | digital (µW) |", "|---|---|---|---|---|---|---|---|"]
    tex_net, tex_pw = [], []
    for r in rows:
        c = r["counts"][::-1]
        firsts = ", ".join(f"{ORDER[4 - k]} {v}" for k, v in sorted(r["first"].items(), key=lambda x: x[1]))
        md.append(f"| {r['s']} | {SHORT[r['s']]} | {EXPECTED[r['s']]} | {r['fired']} ({r['verdict']}) "
                  f"| {' / '.join(map(str, c))} | {firsts or '-'} | {r['p_settle']:.2f} / {r['p_run']:.2f} "
                  f"| {r['dig']['total']:.1f} |")
        tex_net.append(f"{r['s']} & {EXPECTED[r['s']]} & {r['fired']} & {' & '.join(map(str, c))} \\\\")
        fo = r["first"].get(4)
        tex_pw.append(f"{r['s']} & {r['p_settle']:.1f} & {r['p_run']:.1f} & {r['dig']['total']:.1f} \\\\")
    avg_dig = np.mean([r["dig"]["total"] for r in rows])
    avg_run = np.mean([r["p_run"] for r in rows])
    md.append(f"\nAverage over the 8 scenarios: analog {avg_run:.2f} µW in the run window, digital "
              f"{avg_dig:.1f} µW (internal {np.mean([r['dig']['internal'] for r in rows]):.1f}, switching "
              f"{np.mean([r['dig']['switching'] for r in rows]):.1f}, leakage "
              f"{np.mean([r['dig']['leakage'] for r in rows]) * 1e3:.0f} nW).")
    open(a.o + ".md", "w").write("\n".join(md) + "\n")
    tex = ["% network: scenario & expected & observed & spikes out & hid1 & hid0 & in1 & in0"] + tex_net + \
          ["", "% power: scenario & analog settle (uW) & analog run (uW) & digital (uW)"] + tex_pw
    open(a.o + ".tex", "w").write("\n".join(tex) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
