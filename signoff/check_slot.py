#!/usr/bin/env python3
"""Check the chip GDS against the Chipathon slot rules for our block (E01, slot A).

    python3 signoff/check_slot.py [gds/snn_top.gds]

The organizers integrate the block into a shared pad frame and gave us its pin DEF,
librelane/snn_top/E01_A_librelane.def: every pin rectangle, pad-control pins included, on the
west (left) and north (top) edges. LibreLane builds from it (FP_DEF_TEMPLATE). Checks:
  1. pin list: info.yaml has at most 22 pins, and every one is in the DEF (a bidirectional
     pin <p> appears there as <p>_OUT)
  2. PR boundary: a 0/0 rectangle equal to the DEF die area, in the top cell
  3. pin names: every DEF pin has a label in the top cell (case-sensitive)
  4. pin positions: each of those labels lies inside one of its DEF rectangles
"""
import re
import sys
from pathlib import Path

import klayout.db as db
import yaml

ROOT = Path(__file__).resolve().parents[1]
DEF = ROOT / "librelane/snn_top/E01_A_librelane.def"
SLOTS = 22
TOL = 0.5  # um, slack around a DEF rectangle


def read_def(path):
    """(die DBox, {pin: [DBox, ...]}) in um."""
    t = path.read_text()
    unit = int(re.search(r"UNITS DISTANCE MICRONS (\d+)", t).group(1))
    x0, y0, x1, y1 = map(int, re.search(r"DIEAREA \( (-?\d+) (-?\d+) \) \( (-?\d+) (-?\d+) \)", t).groups())
    die = db.DBox(x0 / unit, y0 / unit, x1 / unit, y1 / unit)
    pins = {}
    for m in re.finditer(r"^- (\S+) \+ NET .*?;", t, re.S | re.M):
        pins[m.group(1)] = [db.DBox(*(int(v) / unit for v in r)) for r in
                            re.findall(r"LAYER \w+ \( (-?\d+) (-?\d+) \) \( (-?\d+) (-?\d+) \)", m.group(0))]
    return die, pins


def def_name(pin):
    """info.yaml pin -> its data pin in the DEF (bidirectional pads: <p>_OUT)."""
    if pin["io_type"].startswith("bidirectional"):
        m = re.fullmatch(r"(\w+)(\[\d+\])?", pin["name"])
        return f"{m.group(1)}_OUT{m.group(2) or ''}"
    return pin["name"]


def main(gds):
    pins = yaml.safe_load((ROOT / "info.yaml").read_text())["pins"]
    die, dpins = read_def(DEF)
    ly = db.Layout()
    ly.read(str(gds))
    top = ly.top_cells()
    results = []

    def report(name, ok, detail):
        results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")

    absent = [p["name"] for p in pins if def_name(p) not in dpins]
    report("pin list", len(pins) <= SLOTS and not absent,
           f"{len(pins)} pins for {SLOTS} slots; {len(dpins)} DEF pins"
           + (f"; not in the DEF: {absent}" if absent else ""))
    if len(top) != 1:
        report("top cell", False, f"{len(top)} top cells")
        return 1
    top = top[0]
    print(f"      top cell {top.name}: {top.dbbox().width():.2f} x {top.dbbox().height():.2f} um")

    l00 = ly.find_layer(0, 0)
    boxes = [s.dbbox() for s in top.shapes(l00).each()] if l00 is not None else []
    report("PR boundary", any(b == die for b in boxes),
           f"want {die}; 0/0 shapes in the top cell: {[str(b) for b in boxes] or 'none'}")

    labels = {}
    for li in ly.layer_indexes():
        for s in top.shapes(li).each():
            if s.is_text():
                labels.setdefault(s.text_string, []).append(db.DPoint(s.text_dpos.x, s.text_dpos.y))

    missing = [n for n in dpins if n not in labels]
    report("pin names", not missing, f"{len(dpins) - len(missing)} / {len(dpins)} DEF pins labeled"
           + (f"; missing e.g. {missing[:6]}" if missing else ""))

    bad = []
    for n, rects in dpins.items():
        pts = labels.get(n)
        if pts and not any(r.enlarged(TOL, TOL).contains(p) for r in rects for p in pts):
            c = rects[0].center()
            bad.append(f"{n}: label at ({pts[0].x:.1f}, {pts[0].y:.1f}), DEF at ({c.x:.1f}, {c.y:.1f})")
    placed = len(dpins) - len(missing) - len(bad)
    report("pin positions", not bad and not missing, f"{placed} / {len(dpins)} inside their DEF rectangle"
           + "".join(f"\n        {b}" for b in bad[:12]) + ("\n        ..." if len(bad) > 12 else ""))

    print(f"\n{sum(results)} / {len(results)} checks pass")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "gds/snn_top.gds"))
