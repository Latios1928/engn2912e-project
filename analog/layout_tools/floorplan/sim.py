#!/usr/bin/env python3
"""Post-layout SNN simulations of a floorplan trial.

    python3 analog/layout_tools/floorplan/sim.py <trial> [options of run_snn_signed.py]
    python3 analog/layout_tools/floorplan/sim.py trial1_vt_protection --corner ss --temp 0
    python3 analog/layout_tools/floorplan/sim.py trial1_vt_protection --only 5,7 --mc 100

Runs analog/testbenches/snn/run_snn_signed.py --pex on trials/<trial>/SNN_signed/ (which needs
its pex/ folder) and writes to trials/<trial>/sim/results/, so the real macro's results stay as
they are. Two things differ from a direct run: the models of the VT protection cell's diodes are
loaded, and membrane nets that Magic named after the neuron are given the name the script expects.
"""
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SNN = HERE.parents[1] / "testbenches" / "snn"
sys.path.insert(0, str(SNN))
import run_snn_signed as snn  # noqa: E402

trial, args = sys.argv[1], sys.argv[2:]
src = HERE / "trials" / trial / "SNN_signed"
out = HERE / "trials" / trial / "sim"
mac = out / "macro"
shutil.rmtree(mac, ignore_errors=True)
(mac / "pex").mkdir(parents=True)
shutil.copy(SNN / f"{snn.TB}.sch", out)
for f in ("SNN_signed.gds", "pex/SNN_signed.gds", "pex/SNN_signed_pex.spice"):
    shutil.copy(src / f, mac / f)
pex = mac / "pex" / "SNN_signed_pex.spice"
pex.write_text(re.sub(r"(?<=\s)neuron_(\d)\.VMEM(?=\s)", r"DPI_\1.Isyn", pex.read_text()))
snn.HERE, snn.MACRO, snn.PEX = out, mac, pex

corner = args[args.index("--corner") + 1] if "--corner" in args else "tt"
diode = {"ss": "diode_ss", "ff": "diode_ff"}.get(corner, "diode_typical")
use_pex = snn.use_pex


def with_diodes(text):
    return re.sub(r"^(\.lib (\S+) res_typical)$", rf"\1\n.lib \2 {diode}", use_pex(text), count=1, flags=re.M)


old_header = snn.header
snn.use_pex = with_diodes
snn.header = lambda *a, **k: [x.replace("layout_tools/top/SNN_signed", f"layout_tools/floorplan/trials/{trial}/SNN_signed")
                              for x in old_header(*a, **k)]
sys.argv = [sys.argv[0], "--pex", *args]
snn.main()
