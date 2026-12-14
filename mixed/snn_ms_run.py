#!/usr/bin/env python3
"""Run the mixed-signal testbench snn_ms_tb: Verilog in Icarus, the analog macro in ngspice,
coupled by SpiceBind. Every scenario is its own simulation, started from the DC operating
point, so none inherits charge from the one before (the network has no reset); the scenarios
run in parallel.

Used by mixed/Makefile (RTL) and librelane/snn_top/gls_ms/Makefile (gate-level netlist):

    snn_ms_run.py --out OUT --macro macro_sim.spice [--first 1 --last 8 --jobs 8
                  --settle 4000 --run 3000 --trim 9] -- <iverilog sources and flags>

    --tb other.spice: a SPICE testbench in place of snn_ms_tb.spice (e.g. mixed/pads/pad_tb.py)

Writes, in the current folder:
    OUT_run.spice          the SPICE netlist (snn_ms_tb.spice with the PDK and macro paths)
    OUT_sN.log             scenario N: testbench and ngspice output
    OUT_sN.raw             scenario N: analog waveforms, incl. supply current i(Vdd)
    OUT_sN_digital.vcd     scenario N: digital waveforms
    OUT.log                every scenario's testbench lines, then one verdict
Exit status 0 only if every scenario passes. Plots: tools/snn_waves.py OUT_s*.raw.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPICEBIND = "/foss/tools/spicebind"
PDK_MODELS = Path(os.environ.get("PDK_ROOT", "/foss/pdks")) / os.environ.get("PDK", "gf180mcuD") \
    / "libs.tech/ngspice"


def write_netlist(out, macro, tb=None):
    """snn_ms_tb.spice (or tb) with the paths filled in, and the supply and Imon currents saved."""
    s = Path(tb or HERE / "snn_ms_tb.spice").read_text()
    s = s.replace("@PDK@", str(PDK_MODELS)).replace("@MACRO@", str(Path(macro).resolve()))
    s, n = re.subn(r"^(\.save v\(spike\[0\]\))", r".save i(Vdd) i(VT) i(VImon)\n\1", s, flags=re.M)
    if n != 1:
        sys.exit(f"snn_ms_run.py: no '.save v(spike[0])' line in {tb or 'snn_ms_tb.spice'}")
    path = Path(f"{out}_run.spice")
    path.write_text(s)
    return path.resolve()


def shim():
    """getpwuid() stand-in: ngspice needs it, and the container user has no passwd entry."""
    so = HERE / "no_passwd_shim.so"
    src = HERE / "no_passwd_shim.c"
    if not so.exists() or so.stat().st_mtime < src.stat().st_mtime:
        subprocess.run(["gcc", "-shared", "-fPIC", "-o", so, src], check=True)
    return so


def run_one(n, a, netlist, so, header):
    """Scenario n in its own folder (SpiceBind writes dump.raw and the testbench its VCD into
    the working folder, so parallel runs must not share one). Returns the verdict line."""
    log = Path(f"{a.out}_s{n}.log").resolve()
    with tempfile.TemporaryDirectory(prefix=f"{a.out}_s{n}.", dir=".") as d:
        d = Path(d)
        params = {"SCEN_FIRST": n, "SCEN_LAST": n, "SETTLE": a.settle, "RUN": a.run, "TRIM": a.trim}
        cc = subprocess.run(["iverilog", "-g2012", "-s", "snn_ms_tb", "-o", d / "sim.vvp",
                             *[f"-Psnn_ms_tb.{k}={v}" for k, v in params.items()], *a.iverilog],
                            capture_output=True, text=True)
        env = dict(os.environ, SPICE_DUMP_RAW="1", SPICE_NETLIST=str(netlist),
                   HDL_INSTANCE=a.hdl_instance, VCC="3.3",
                   LOGIC_THRESHOLD_LOW="1.64", LOGIC_THRESHOLD_HIGH="1.66", LD_PRELOAD=str(so))
        with open(log, "w") as f:
            f.write(f"{header} (scenario {n})\n{cc.stdout}{cc.stderr}")
            f.flush()
            if cc.returncode == 0:
                subprocess.run(["vvp", "-M", SPICEBIND, "-m", "spicebind_vpi", "sim.vvp"],
                               cwd=d, env=env, stdout=f, stderr=subprocess.STDOUT)
        for src, dst in (("dump.raw", f"{a.out}_s{n}.raw"),
                         ("snn_ms_tb_digital.vcd", f"{a.out}_s{n}_digital.vcd")):
            if (d / src).exists():
                shutil.move(d / src, dst)
    text = log.read_text(errors="replace").replace("\r", "\n")
    m = re.search(r"^snn_ms_tb: (PASS|FAIL) scenario.*$", text, re.M)
    return m.group(0) if m else f"snn_ms_tb: FAIL scenario {n}: no verdict, see {log.name}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="output prefix")
    ap.add_argument("--tb", help="SPICE testbench instead of snn_ms_tb.spice (e.g. the padded "
                    "copy from mixed/pads/pad_tb.py); same @PDK@ / @MACRO@ placeholders")
    ap.add_argument("--hdl-instance", default="snn_ms_tb.dut.u_snn_analog",
                    help="Verilog instance(s) SpiceBind runs in ngspice (comma-separated)")
    ap.add_argument("--macro", required=True, help="SPICE netlist of the macro (macro_sim.spice or macro_pex.spice)")
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--last", type=int, default=8)
    ap.add_argument("--jobs", type=int, default=8, help="simulations at a time")
    ap.add_argument("--settle", type=int, default=4000, help="us with in = 00 before each run")
    ap.add_argument("--run", type=int, default=3000, help="us per run")
    ap.add_argument("--trim", type=int, default=9, help="bias trim code (register 13)")
    ap.add_argument("--note", default="", help="extra text for the log header, e.g. the make settings")
    ap.add_argument("iverilog", nargs=argparse.REMAINDER, help="-- then the iverilog sources and flags")
    a = ap.parse_args()
    a.iverilog = [x for x in a.iverilog if x != "--"] if a.iverilog[:1] == ["--"] else a.iverilog

    scens = range(a.first, a.last + 1)
    header = (f"# snn_ms_run.py scenarios {a.first}-{a.last}, SETTLE={a.settle} RUN={a.run} TRIM={a.trim} "
              f"{a.note}").rstrip()
    netlist, so = write_netlist(a.out, a.macro, a.tb), shim()
    print(f"{header}: one simulation per scenario, {a.jobs} at a time -> {a.out}.log", flush=True)

    t0 = time.time()
    with ThreadPoolExecutor(a.jobs) as ex:
        futs = {ex.submit(run_one, n, a, netlist, so, header): n for n in scens}
        for fut in as_completed(futs):
            print(f"  scenario {futs[fut]}: {fut.result()}  ({time.time() - t0:.0f} s)", flush=True)
    print(f"simulations took {time.time() - t0:.0f} s")

    # One log for the whole run: every scenario's testbench lines, then one verdict
    lines, failed = [header], []
    for n in scens:
        text = Path(f"{a.out}_s{n}.log").read_text(errors="replace").replace("\r", "\n")
        keep = [l for l in text.splitlines() if re.match(r"snn_ms_tb: |.*(\*\* Error|singular)", l)
                and not re.match(r"snn_ms_tb: (PASS, all|FAIL, \d+ scen)", l)]
        lines += list(dict.fromkeys(keep))
        if "snn_ms_tb: PASS, all" not in text:
            failed.append(n)
    lines.append("snn_ms_tb: PASS, all scenarios" if not failed else
                 f"snn_ms_tb: FAIL, {len(failed)} scenarios failed ({', '.join(map(str, failed))})")
    Path(f"{a.out}.log").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[1:]))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
