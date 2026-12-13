"""Metal5 jumpers on the macro inputs, against the antenna rule ANT.16_i_ANT.5 (Metal4).

A macro input only reaches gates, and its routed Metal4 is connected to them while Metal4 is being
etched. A jumper cuts a vertical Metal4 wire and bridges the cut on Metal5, which is made later, so
the Metal4 beyond the cut no longer counts for those gates. Metal1 to Metal3 are unchanged.

A cut also separates the gates from the diode of the chip-level driver during the Metal4 etch. The
DAC and trim_steer cells hold Metal4 of their own, and on their smallest gates that alone is over
the limit without the diode: a cut there makes a violation instead of fixing one. So the ratios
here count the driver diode on the pad's side of a cut, and a net is cut only if its worst ratio
drops by at least MIN_GAIN.

Only the wires of the top cell are cut, never a block. `floorplan.py trial --jumpers` runs this
after routing.
"""
import json
from pathlib import Path

import klayout.db as db

LAYERS = [("poly", 30), ("cont", 33), ("m1", 34), ("v1", 35), ("m2", 36), ("v2", 38), ("m3", 42),
          ("v3", 40), ("m4", 46)]
COMP, VIA4, MET5 = 22, 41, 81
THICK, LIMIT, TARGET = 0.54, 400, 200      # um, ratio of the rule, ratio aimed for
DRIVER, MF = 0.8976, 2                     # um2: diode of the chip-level driver; its weight in the rule
MIN_GAIN = 0.2
GAP, VIA, WIRE = 1.0, 0.26, 0.5            # um: cut in Metal4, Via4 size, Metal4 / Metal5 width
REACH = 1.0                                # um: the Metal5 strap ends this far from the cut's center
SPACE = 0.5                                # um: between jumpers (MT.2a 0.46)
STEP, MAX_CUTS = 2.0, 6


class Net:
    """One net: gates per piece of Metal1-Metal3, the pieces joined by its Metal4 polygons."""

    def __init__(self, l2n, net, regs, gate, u, pad):
        get = lambda r: l2n.shapes_of_net(net, r, True).merged()
        self.u, self.m4 = u, get(regs["m4"])
        v3 = get(regs["v3"])
        self.v3 = [v.bbox() for v in v3.each()]
        low = [(n, get(regs[n])) for n in ("poly", "cont", "m1", "v1", "m2", "v2", "m3")]
        shapes = [(k, p) for k, (_n, r) in enumerate(low) for p in r.each()]
        parent = list(range(len(shapes)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        by = {}
        for i, (k, _p) in enumerate(shapes):
            by.setdefault(k, []).append(i)
        for k in range(len(low) - 1):
            for i in by.get(k, []):
                for j in by.get(k + 1, []):
                    a, b = shapes[i][1], shapes[j][1]
                    if a.bbox().touches(b.bbox()) and not (db.Region(a) & db.Region(b)).is_empty():
                        parent[find(i)] = find(j)
        self.gate = {}                                    # piece -> gate area, um2
        m2 = [n for n, _r in low].index("m2")
        self.pad = next(find(i) for i in by[m2] if shapes[i][1].inside(pad))
        g = get(gate)
        for i in by.get(0, []):
            a = (db.Region(shapes[i][1]) & g).area() * u * u
            self.gate[find(i)] = self.gate.get(find(i), 0.0) + a
        self.via_piece = []                               # Via3 -> piece of Metal1-Metal3
        for v in self.v3:
            hit = [i for i in by.get(len(low) - 1, []) if shapes[i][1].bbox().touches(v)
                   and not (db.Region(shapes[i][1]) & db.Region(v)).is_empty()]
            self.via_piece.append(find(hit[0]) if hit else None)

    def ratios(self, m4, driver=DRIVER):
        """Antenna ratio of every gate-carrying piece of the net up to Metal4, highest first.
        driver: diode area on the macro pin (0: the macro alone)."""
        polys = [p for p in m4.each()]
        parent = {("m", i): ("m", i) for i in range(len(polys))}
        parent.update({("p", k): ("p", k) for k in [*self.gate, self.pad]})
        parent.update({("p", k): ("p", k) for k in self.via_piece if k is not None})

        def find(i):
            while parent[i] != i:
                i = parent[i]
            return i
        boxes = [p.bbox() for p in polys]
        for v, k in zip(self.v3, self.via_piece):
            c = v.center()
            for i, b in enumerate(boxes):
                if k is not None and b.contains(c) and polys[i].inside(c):
                    parent[find(("m", i))] = find(("p", k))
        per, area = {}, {}
        root = find(("p", self.pad))
        for i, p in enumerate(polys):
            per[find(("m", i))] = per.get(find(("m", i)), 0.0) + p.perimeter() * self.u
        for k, a in self.gate.items():
            area[find(("p", k))] = area.get(find(("p", k)), 0.0) + a
        return sorted((per.get(r, 0.0) * THICK / (a + (MF * driver if r == root else 0)) for r, a in area.items() if a > 0), reverse=True)


def _cut_box(x, y, u):
    return db.Box(round((x - WIRE) / u), round((y - GAP / 2) / u), round((x + WIRE) / u), round((y + GAP / 2) / u))


def add(gds: Path, placement: Path, inputs) -> dict:
    """Cut and bridge the nets that `inputs(name)` selects, in place. Returns ratios per net."""
    ly = db.Layout()
    ly.read(str(gds))
    top = max(ly.top_cells(), key=lambda c: c.dbbox().area())
    u = ly.dbu
    pads = json.loads(Path(placement).read_text())["pads"]
    l2n = db.LayoutToNetlist(db.RecursiveShapeIterator(ly, top, []))
    regs = {}
    for n, num in LAYERS:
        regs[n] = l2n.make_layer(ly.layer(num, 0), n)
        l2n.connect(regs[n])
    comp = l2n.make_layer(ly.layer(COMP, 0), "comp")
    gate = regs["poly"] & comp
    l2n.register(gate, "gate")
    l2n.connect(gate)
    l2n.connect(gate, regs["poly"])
    for (a, _), (b, _) in zip(LAYERS, LAYERS[1:]):
        l2n.connect(regs[a], regs[b])
    l2n.extract_netlist()
    own = db.Region(top.shapes(ly.layer(46, 0))).merged()          # wires of the top cell only
    taken = [p.bbox().to_dtype(u) for p in db.Region(top.begin_shapes_rec(ly.layer(MET5, 0))).merged().each()]
    cuts, report = [], {}
    nets = {}
    for name, p in pads.items():
        if inputs(name):
            at = db.Point(round((p["x"] + p["w"] / 2) / u), round((p["y"] + p["h"] / 2) / u))
            nets[name] = Net(l2n, l2n.probe_net(regs["m2"], at), regs, gate, u, at)
    for name, n in nets.items():
        m4, before, here = n.m4.dup(), n.ratios(n.m4), []
        while len(here) < MAX_CUTS:
            now = n.ratios(m4)
            over = sum(max(0.0, r - TARGET) for r in now)
            if over == 0:
                break
            best = None
            for rect in (m4 & own).decompose_trapezoids_to_region(db.Polygon.TD_vtrapezoids).merged().each():
                for b in _vertical(rect, u):
                    x, y0, y1 = b.center().x * u, b.bottom * u + 1.5, b.top * u - 1.5
                    y = y0
                    while y <= y1:
                        box = db.DBox(x - WIRE / 2, y - REACH, x + WIRE / 2, y + REACH)
                        clear = box.enlarged(SPACE - 1e-4, SPACE - 1e-4)
                        near = box.enlarged(0.1, 0.1).to_itype(u)
                        if not any(clear.overlaps(t) for t in taken) and not any(near.overlaps(v) for v in n.v3):
                            r = n.ratios(m4 - db.Region(_cut_box(x, y, u)))
                            s = (sum(max(0.0, q - TARGET) for q in r), r[0])
                            if best is None or s < best[0]:
                                best = (s, x, y, box)
                        y += STEP
            if best is None or best[0][0] >= over - 1e-6:
                break
            _s, x, y, box = best
            m4 -= db.Region(_cut_box(x, y, u))
            taken.append(box)
            here.append((round(x, 3), round(y, 3)))
        after = n.ratios(m4)
        if here and after[0] > (1 - MIN_GAIN) * before[0]:     # not worth it: leave the net whole
            m4, after = n.m4, before
            del taken[-len(here):]
            here = []
        cuts += here
        report[name] = dict(before=round(before[0]), after=round(after[0]),
                            without_driver=round(n.ratios(m4, 0)[0]), cuts=here)
    l4 = ly.layer(46, 0)
    removed = db.Region([_cut_box(x, y, u) for x, y in cuts])
    kept = own - removed
    top.shapes(l4).clear()
    top.shapes(l4).insert(kept)
    for x, y in cuts:
        for s in (-1, 1):
            c = y + s * (GAP / 2 + WIRE / 2)
            top.shapes(ly.layer(VIA4, 0)).insert(db.DBox(x - VIA / 2, c - VIA / 2, x + VIA / 2, c + VIA / 2))
        top.shapes(ly.layer(MET5, 0)).insert(db.DBox(x - WIRE / 2, y - REACH, x + WIRE / 2, y + REACH))
    ly.write(str(gds))
    return dict(jumpers=len(cuts), target=TARGET, limit=LIMIT, nets=report)


def _vertical(poly, u):
    """Straight vertical stretches of a wire polygon: boxes exactly one wire wide."""
    out = []
    for t in db.Region(poly).decompose_trapezoids(db.Polygon.TD_htrapezoids):
        b = t.bbox()
        if abs(b.width() * u - WIRE) < 2e-3 and b.height() * u > 4:
            out.append(b)
    return out


def is_input(name: str) -> bool:
    return name.startswith(("trim[", "w[", "s[", "pulse[")) or name == "cal"
