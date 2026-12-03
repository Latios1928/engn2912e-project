#!/usr/bin/env python3
"""KLayout antenna rules of the GF180MCU PDK on the chip GDS (the Chipathon organizers run the
same deck on the integrated layout).

    python3 signoff/check_antenna.py [gds/snn_top.gds] [--collect]

Runs the PDK's run_drc.py with --antenna_only (variant D, about a minute) and summarizes its
report: violations per rule, and how many lie inside the analog macro (its own routing, which
LibreLane's antenna check cannot see: it treats the macro as a black box) and how many in the
digital part. --collect skips the run and reads the last report. Work files:
librelane/snn_top/antenna/ (gitignored). Exit status 1 if there is any violation, or no report.
"""
import argparse
import collections
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import klayout.db as db

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "librelane/snn_top/antenna"
PDK_ROOT = os.environ.get("PDK_ROOT", "/foss/pdks")
PDK = os.environ.get("PDK", "gf180mcuD")
DECK = Path(PDK_ROOT) / PDK / "libs.tech/klayout/tech/drc/run_drc.py"
MACRO = "snn_analog"


def run_deck(gds, top, report):
    """The deck, antenna rules only, in WORK. run_drc.py starts `klayout` through the shell."""
    WORK.mkdir(parents=True, exist_ok=True)
    report.unlink(missing_ok=True)
    env = dict(os.environ, PATH=f"/foss/tools/klayout:/foss/tools/bin:{os.environ['PATH']}")
    log = WORK / "run.log"
    with open(log, "w") as f:
        subprocess.run([sys.executable, str(DECK), f"--path={gds}", "--variant=D", "--antenna_only",
                        f"--topcell={top}", f"--run_dir={WORK}", "--mp=2"],
                       stdout=f, stderr=subprocess.STDOUT, env=env, cwd=DECK.parent)


def markers(report):
    """[(rule, (x0, y0, x1, y1))] in um: the first geometry of every report item."""
    out = []
    for it in ET.parse(report).getroot().find("items"):
        rule = it.findtext("category").strip("'")
        for v in it.iter("value"):
            xy = [float(x) for x in re.findall(r"-?\d+\.?\d*", v.text or "")]
            if len(xy) >= 2:
                out.append((rule, tuple(xy[:4]) if len(xy) >= 4 else (xy[0], xy[1], xy[0], xy[1])))
                break
    return out


def macro_boxes(layout, top):
    """Boxes (um) of the analog macro instances in the top cell."""
    return [i.dbbox() for i in layout.cell(top).each_inst() if layout.cell(i.cell_index).name == MACRO]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("gds", nargs="?", type=Path, default=ROOT / "gds/snn_top.gds")
    ap.add_argument("--collect", action="store_true", help="do not run the deck; read the last report")
    a = ap.parse_args()
    layout = db.Layout()
    layout.read(str(a.gds))
    top = layout.top_cell().name
    report = WORK / f"{a.gds.stem}_antenna.lyrdb"
    if not a.collect:
        run_deck(a.gds.resolve(), top, report)
    if not report.exists():
        print(f"FAIL  no antenna report: {report.relative_to(ROOT)} (see {(WORK / 'run.log').relative_to(ROOT)})")
        return 1
    found = markers(report)
    boxes = macro_boxes(layout, top)
    inside = lambda m: any(b.contains(db.DPoint(m[1][0], m[1][1])) for b in boxes)
    n_macro = sum(inside(m) for m in found)
    by_rule = collections.Counter(r for r, _ in found)
    print(f"KLayout antenna rules, PDK deck ({DECK.parent.relative_to(PDK_ROOT)}), variant D, {a.gds.name}")
    if not found:
        print("PASS  no antenna violations")
        return 0
    print(f"FAIL  {len(found)} antenna violations: "
          + ", ".join(f"{r} {n}" for r, n in sorted(by_rule.items())))
    print(f"      {n_macro} inside the analog macro {MACRO} (its own routing: LibreLane's check treats "
          f"the macro as a black box), {len(found) - n_macro} in the digital part")
    print("rule, x0 y0 x1 y1 (um, chip coordinates), where")
    for r, m in sorted(found):
        print(f"{r}  {m[0]:.3f} {m[1]:.3f} {m[2]:.3f} {m[3]:.3f}  {'macro' if inside((r, m)) else 'digital'}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
