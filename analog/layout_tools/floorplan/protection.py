"""Secondary ESD protection of the VT pin, as an extra block of the floorplan.

VT is an analog pad that drives the gates of the five neurons directly. The pad itself only has the
HBM diodes; the PDK asks for a resistor (> 50 ohm) and clamp diodes (perimeter > 25 um) next to the
protected gates. The block is the Chipathon organizers' cell (protection/README.md):

    macro pin VT -- ASIG5V [87.5 ohm] to_gate -- VT_core -- five neurons
                                         |-- 4 diodes to VDD, 4 diodes to VSS (160 um each)

It is a proposal: it is not in analog/snn/snn_analog_signed.sch nor in top/SNN_signed/. An
arrangement that holds the block ID gets it; one without it is routed as the macro is today.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DIR = HERE / "protection"
CELL, ID, PIN, CORE = "io_secondary_5p0", "xesd", "VT", "VT_core"
BBOX = (-41.685, 0.0, 37.81, 75.65)                  # um, of the cell's GDS
COLUMN = {"VSS": (-41.685, 25.445, -37.685, 73.295), # the cell's wide Metal2 supply columns
          "VDD": (29.35, 26.95, 37.56, 71.85)}
PORTS = [dict(net="ASIG5V", layer="met2", x=-20.0, y=0.0, orientation=270, width=0.5, side="S"),
         dict(net="to_gate", layer="met2", x=-5.0, y=75.65, orientation=90, width=0.5, side="N"),
         dict(net="VSS", layer="met2", x=-41.685, y=50.0, orientation=180, width=0.5, side="W"),
         dict(net="VDD", layer="met1", x=37.81, y=40.0, orientation=0, width=1.0, side="E")]


def instance() -> dict:
    return dict(symbol=CELL, cell=CELL, source="chipathon",
                nets=dict(ASIG5V=PIN, to_gate=CORE, VDD="VDD", VSS="VSS"))


def abstract() -> dict:
    x0, y0, x1, y1 = BBOX
    gds = DIR / f"{CELL}.gds"
    return dict(cell=CELL, symbol=CELL, kind="esd", source="chipathon", gds=str(gds), gds_src=str(gds),
                lvs_ref=str(DIR / f"{CELL}_lvs_ref.spice"), lvs_pins=["ASIG5V", "to_gate", "VDD", "VSS"],
                bbox=list(BBOX), size=[round(x1 - x0, 4), round(y1 - y0, 4)], ports=PORTS)


def protect(netlist: dict) -> dict:
    """The macro's netlist with the block between the VT pin and everything VT reaches."""
    for i in netlist["instances"].values():
        i["nets"] = {p: CORE if n == PIN else n for p, n in i["nets"].items()}
    netlist["instances"][ID] = instance()
    return netlist


def add_to(work: Path) -> None:
    """Add the block to a trial's copies of netlist.json and abstracts/."""
    sys.path.insert(0, str(HERE.parent))
    import top
    f = work / "netlist.json"
    f.write_text(json.dumps(protect(json.loads(f.read_text())), indent=1))
    a = abstract()
    a["gds"] = str(work / "abstracts" / f"{CELL}_nolabels.gds")
    top._unlabeled(Path(a["gds_src"]), Path(a["gds"]))
    (work / "abstracts" / f"{CELL}.json").write_text(json.dumps(a, indent=1))


def straps(gds: Path, b: dict) -> dict:
    """Discharge path: each supply column of the block goes up to Metal5 through via arrays and
    runs at full width straight down to the macro's bottom edge, where the supply bands of
    librelane/macros/snn_analog are. The router's 0.5 um supply wires would be too thin for it."""
    import klayout.db as db
    ly = db.Layout()
    ly.read(str(gds))
    top = max(ly.top_cells(), key=lambda c: c.dbbox().area())
    layer = lambda n: top.shapes(ly.layer(n, 0))
    size, pitch, enc, out = 0.26, 0.62, 0.2, {}
    snap = lambda v: round(v / 0.005) * 0.005
    for net, (x0, y0, x1, y1) in COLUMN.items():
        if b["mirrored"]:
            x0, x1 = b["x"] + BBOX[2] - x1, b["x"] + BBOX[2] - x0
        else:
            x0, x1 = b["x"] + x0 - BBOX[0], b["x"] + x1 - BBOX[0]
        box = [snap(v) for v in (x0, b["y"] + y0, x1, b["y"] + y1)]
        for metal in (42, 46):
            layer(metal).insert(db.DBox(*box))
        layer(81).insert(db.DBox(box[0], 0, box[2], box[3]))
        nx = int((box[2] - box[0] - 2 * enc - size) / pitch) + 1
        ny = int((box[3] - box[1] - 2 * enc - size) / pitch) + 1
        for via in (38, 40, 41):
            for i in range(nx):
                for j in range(ny):
                    x, y = snap(box[0] + enc + i * pitch), snap(box[1] + enc + j * pitch)
                    layer(via).insert(db.DBox(x, y, x + size, y + size))
        # named, so that make_macro.py finds the strap and knows its net
        top.shapes(ly.layer(81, 10)).insert(db.DText(net, db.DTrans((box[0] + box[2]) / 2, 0.5)))
        out[net] = dict(width_um=round(box[2] - box[0], 2), length_um=round(box[1], 1), vias_per_layer=nx * ny)
    ly.write(str(gds))
    return out
