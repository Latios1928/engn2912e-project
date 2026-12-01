#!/usr/bin/env python3
"""Check the chip GDS against the Chipathon slot rules for our block (E01, slot A).

    python3 signoff/check_slot.py [gds/snn_top.gds]

The organisers integrate the block into a shared pad frame, drawn as NW: pads only on the
left and top edges, 11 each. The flow mirrors the block top-bottom into the chip's SW corner.
Checks:
  1. pin list: at most 22 pins, in info.yaml order: slots 1-11 on the left edge (bottom to
     top), 12-22 on the top edge (left to right)
  2. PR boundary: a 0/0 rectangle (0, 0)-(SIZE, SIZE) in the top cell
  3. pin positions: each pin labelled on its edge (x = 0 or y = SIZE), across from its pad
  4. pin names: exactly as in info.yaml (case-sensitive)
  5. pad-control pins: every <pin>_<CTRL> label present (see CONTROLS)

Pad centres: 100 um pitch, measured from the organisers' floorplan images. Confirm them against
the pad-frame DEF before relying on positions to better than a few um.
"""
import re
import sys
from pathlib import Path

import klayout.db as db
import yaml

ROOT = Path(__file__).resolve().parents[1]
SIZE = 1110.0
SLOTS = 11                 # per edge
PITCH = 100.0
LEFT_Y0 = 41.0             # first left-edge pad centre (bottom), um
TOP_X0 = 67.5              # first top-edge pad centre (left), um
TOL = 37.5                 # half a pad width: a label within this of the pad centre counts
EDGE_TOL = 1.0             # how close to the edge a label must be
# Control pins per io_type, named <pin>_<CTRL> (bus bits: <bus>_<CTRL>[i]). Assumed from the
# pad cells (in_c / in_s: PU, PD; bi_t: OE, CS, SL, IE, PU, PD, PDRV0, PDRV1); the organisers'
# exact list is still to be confirmed.
CONTROLS = {
    "input_cmos": ["PU", "PD"],
    "input_schmitt": ["PU", "PD"],
    "bidirectional": ["OE", "CS", "SL", "IE", "PU", "PD", "PDRV0", "PDRV1"],
}


def pad_centre(slot):
    """(edge, coordinate along it) of slot 0..21."""
    if slot < SLOTS:
        return "left", LEFT_Y0 + PITCH * slot
    return "top", TOP_X0 + PITCH * (slot - SLOTS)


def control_name(pin, ctrl):
    m = re.fullmatch(r"(\w+)\[(\d+)\]", pin)
    return f"{m.group(1)}_{ctrl}[{m.group(2)}]" if m else f"{pin}_{ctrl}"


def main(gds):
    pins = yaml.safe_load((ROOT / "info.yaml").read_text())["pins"]
    ly = db.Layout()
    ly.read(str(gds))
    top = ly.top_cells()
    results = []

    def report(name, ok, detail):
        results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")

    report("pin list", len(pins) <= 2 * SLOTS, f"{len(pins)} pins for {2 * SLOTS} slots")
    if len(top) != 1:
        report("top cell", False, f"{len(top)} top cells")
        return 1
    top = top[0]
    bb = top.dbbox()
    print(f"      top cell {top.name}: {bb.width():.2f} x {bb.height():.2f} um")

    l00 = ly.find_layer(0, 0)
    boxes = [s.dbbox() for s in top.shapes(l00).each()] if l00 is not None else []
    want = db.DBox(0, 0, SIZE, SIZE)
    report("PR boundary", any(b == want for b in boxes),
           f"0/0 shapes in the top cell: {[str(b) for b in boxes] or 'none'}")

    labels = {}
    for li in ly.layer_indexes():
        for s in top.shapes(li).each():
            if s.is_text():
                labels.setdefault(s.text_string, []).append((s.text_dpos.x, s.text_dpos.y))

    bad_pos, missing = [], []
    for slot, p in enumerate(pins):
        edge, c = pad_centre(slot)
        pts = labels.get(p["name"], [])
        if not pts:
            missing.append(p["name"])
            continue
        ok = any(abs(x) < EDGE_TOL and abs(y - c) <= TOL if edge == "left"
                 else abs(y - SIZE) < EDGE_TOL and abs(x - c) <= TOL for x, y in pts)
        if not ok:
            near = min(pts, key=lambda q: abs(q[1] - c) if edge == "left" else abs(q[0] - c))
            bad_pos.append(f"{p['name']} (slot {slot + 1}, {edge} at {c:.1f}; "
                           f"nearest label ({near[0]:.1f}, {near[1]:.1f}))")
    report("pin positions", not bad_pos and not missing,
           f"{len(pins) - len(bad_pos) - len(missing)} / {len(pins)} across from their pads"
           + "".join(f"\n        {b}" for b in bad_pos))
    report("pin names", not missing,
           "all present (case-sensitive)" if not missing else f"no label for {missing}")

    need = [control_name(p["name"], c) for p in pins for c in CONTROLS.get(p["io_type"], [])]
    absent = [n for n in need if n not in labels]
    report("pad-control pins", not absent,
           f"{len(need) - len(absent)} / {len(need)} present"
           + (f"; missing e.g. {absent[:6]}" if absent else ""))

    print(f"\n{sum(results)} / {len(results)} checks pass")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "gds/snn_top.gds"))
