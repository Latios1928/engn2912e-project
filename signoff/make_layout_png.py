#!/usr/bin/env python3
"""Render gds/snn_top.gds as signoff/img/snn_top_layout.png (plain) and
signoff/img/snn_top_floorplan.png (with the blocks labeled).

    python3 signoff/make_layout_png.py

KLayout draws the layout with the PDK's layer colors; marker and boundary layers that cover
the whole macro (0/0, 63/0 and the ISOSUB marker 23/5) are hidden so the devices stay visible.
The block outlines come from the GDS itself (the placed analog cells GC_*, and each logic
standard cell), and the pad labels from the organizers' DEF, so they follow the layout after a
rebuild.
"""
import os
import re
from collections import defaultdict

import klayout.db as db
import klayout.lay as lay
import matplotlib

matplotlib.use("Agg")
import matplotlib.image as mpimg  # noqa: E402
import matplotlib.patches as patches  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
GDS = os.path.join(ROOT, "gds", "snn_top.gds")
DEF = os.path.join(ROOT, "librelane", "snn_top", "E01_A_librelane.def")
LYP = os.path.join(os.environ.get("PDK_ROOT", "/foss/pdks"), os.environ.get("PDK", "gf180mcuD"),
                   "libs.tech", "klayout", "tech", "gf180mcu.lyp")
OUT = os.path.join(ROOT, "signoff", "img")
HIDE = {(0, 0), (63, 0), (23, 5)}
PX_PER_UM = 2.0
MARGIN = 12.0   # um around the die

# label, color, cell names
BLOCKS = [
    ("DAC, one per synapse (8): weight → current", "#1f5fa8", ["GC_DAC"]),
    ("DPI filter, excitatory, one per neuron (5)", "#2e8b57", ["GC_DPI"]),
    ("DPI filter, inhibitory, hidden + output (3)", "#c0392b", ["GC_DPI_inh"]),
    ("neuron, leaky integrate-and-fire (5)", "#7c4dbd", ["GC_neuron"]),
    ("bias generator and trim", "#d9822b", ["GC_bias", "GC_bias_master", "GC_trim_steer"]),
]
LOGIC = "#b8860b"


def pads():
    """[(label, x, y)] in um: the center of each pad's pin in the organizers' DEF. Pad-control
    pins (<pin>_PU etc.) and the unused out_IN are left out; out_OUT[i] is labeled out[i]."""
    text = open(DEF).read()
    unit = float(re.search(r"UNITS DISTANCE MICRONS (\d+)", text).group(1))
    out = []
    for m in re.finditer(r"^- (\S+) (.*?);", text[text.index("\nPINS"):], re.M | re.S):
        name, body = m.groups()
        if re.search(r"_(PU|PD|OE|IE|CS|SL|PDRV[01])(\[|$)", name) or name.startswith("out_IN"):
            continue
        rects = [tuple(map(float, r)) for r in
                 re.findall(r"\( (-?\d+) (-?\d+) \) \( (-?\d+) (-?\d+) \)", body)]
        x0, y0 = map(float, re.search(r"(?:FIXED|PLACED) \( (-?\d+) (-?\d+) \)", body).groups())
        xs = [x0 + (r[0] + r[2]) / 2 for r in rects]
        ys = [y0 + (r[1] + r[3]) / 2 for r in rects]
        out.append((name.replace("out_OUT", "out"), sum(xs) / len(xs) / unit, sum(ys) / len(ys) / unit))
    return out


def block_boxes(layout):
    """{cell name: [DBox in top coordinates]} for the analog cells, the box around the logic
    standard cells, and the die box."""
    top = layout.top_cell()
    boxes = defaultdict(list)
    it = top.begin_instances_rec()
    while not it.at_end():
        c = layout.cell(it.inst_cell().cell_index())
        if c.name.startswith("GC_") or c.name == "snn_analog" or c.name.startswith("gf180mcu_fd_sc"):
            boxes[c.name].append(c.dbbox().transformed(it.dtrans() * it.inst_dtrans()))
        it.next()
    # logic cells only: fillers, end caps, and taps also line the die edges
    logic = [b for name, bs in boxes.items() if name.startswith("gf180mcu_fd_sc")
             and not re.search(r"__(fill|endcap|antenna|tap)", name) for b in bs]
    return boxes, logic, top.dbbox()


def render(die, path):
    v = lay.LayoutView()
    v.load_layout(GDS)
    v.load_layer_props(LYP)
    v.max_hier()
    it = v.begin_layers()
    while not it.at_end():
        p = it.current()
        if (p.source_layer, p.source_datatype) in HIDE:
            p.visible = False
            v.set_layer_properties(it, p)
        it.next()
    for k, val in (("background-color", "#ffffff"), ("grid-visible", "false"), ("text-visible", "false")):
        v.set_config(k, val)
    view = die.enlarged(MARGIN, MARGIN)
    v.zoom_box(view)
    v.save_image(path, int(view.width() * PX_PER_UM), int(view.height() * PX_PER_UM))
    return view


def main():
    os.makedirs(OUT, exist_ok=True)
    layout = db.Layout()
    layout.read(GDS)
    boxes, logic, die = block_boxes(layout)
    plain = os.path.join(OUT, "snn_top_layout.png")
    view = render(die, plain)
    print("wrote", plain)

    img = mpimg.imread(plain)
    lx, ty, leg = 75, 75, 560   # um of room for the west labels, the north labels, the legend
    fig, ax = plt.subplots(figsize=(14, 14 * (view.height() + ty) / (view.width() + lx + leg)))
    ax.imshow(img, extent=(view.left, view.right, view.bottom, view.top), alpha=0.55)
    ax.set_xlim(view.left - lx, view.right + leg)
    ax.set_ylim(view.bottom, view.top + ty)
    ax.set_aspect("equal")
    ax.axis("off")

    def outline(b, color, lw=2.0, ls="-"):
        ax.add_patch(patches.Rectangle((b.left, b.bottom), b.width(), b.height(), fill=False,
                                       ec=color, lw=lw, ls=ls))

    legend = []
    outline(die, "#333333", 1.5)
    if "snn_analog" in boxes:
        outline(boxes["snn_analog"][0], "#555555", 1.5, "--")
        legend.append(("analog macro snn_analog (SNN_signed)", "#555555", "--"))
    for b in logic:
        ax.add_patch(patches.Rectangle((b.left, b.bottom), b.width(), b.height(), fc=LOGIC, ec=LOGIC, lw=0.6))
    legend.append((f"digital: regs, pulse_gen, pin buffers ({len(logic)} standard cells)", LOGIC, "fill"))
    for label, color, cells in BLOCKS:
        for cell in cells:
            for b in boxes.get(cell, []):
                outline(b, color)
        legend.append((label, color, "-"))

    # pads, from the organizers' DEF: west edge labels to the left, north edge labels above
    for name, x, y in pads():
        analog = name in ("VDDA", "VSSA", "Imon", "VT")
        color = "#c0392b" if name.startswith("out") else ("#555555" if analog or name[:2] in ("VD", "VS") else "#222222")
        weight = "bold" if name.startswith("out") else "normal"
        if x < die.left + 1:
            ax.plot([die.left - 6, die.left], [y, y], color=color, lw=1)
            ax.text(die.left - 9, y, name, fontsize=7, ha="right", va="center", color=color, weight=weight)
        else:
            ax.plot([x, x], [die.top, die.top + 6], color=color, lw=1)
            ax.text(x, die.top + 9, name, fontsize=7, ha="center", va="bottom", rotation=90, color=color,
                    weight=weight)

    # legend to the right of the die
    x0, y = view.right + 20, view.top - 40
    ax.text(x0, y, f"snn_top  ·  GF180MCU  ·  {die.width():.0f} × {die.height():.0f} µm", fontsize=12,
            weight="bold", va="top")
    y -= 55
    for label, color, ls in legend:
        if ls == "fill":
            ax.add_patch(patches.Rectangle((x0, y - 14), 34, 22, fc=color, ec=color))
        else:
            ax.add_patch(patches.Rectangle((x0, y - 14), 34, 22, fill=False, ec=color, lw=2.2, ls=ls))
        ax.text(x0 + 48, y - 3, label, fontsize=10, va="center")
        y -= 45
    y -= 20
    notes = ["Pads from the Chipathon slot DEF (E01, slot A);",
             "pad-control pins not shown. Spikes leave",
             "through out[4:0] (red), on the north edge.",
             "",
             "Network: 2 inputs → 2 hidden → 1 output,",
             "8 signed synapses (4-bit magnitude + sign).",
             "",
             "Separate supplies: VDDA / VSSA (analog),",
             "VDDD / VSSD (digital); ISOSUB marker",
             "(23/5, hidden here) over the macro keeps",
             "them apart in extraction / LVS."]
    for line in notes:
        ax.text(x0, y, line, fontsize=9.5, color="#444444", va="top")
        y -= 26
    path = os.path.join(OUT, "snn_top_floorplan.png")
    fig.savefig(path, dpi=140, facecolor="white", bbox_inches="tight", pad_inches=0.15)
    print("wrote", path)


if __name__ == "__main__":
    main()
