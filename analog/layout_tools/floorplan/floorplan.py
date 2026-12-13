#!/usr/bin/env python3
"""Arrange the blocks of the analog macro by hand, then try to route the arrangement.

    python3 analog/layout_tools/floorplan/floorplan.py page
        writes floorplan/floorplan.html: open it in a browser, drag the blocks, Export.

    env -u PYTHONPATH -u FOSS_INIT_DONE PDK_ROOT=/foss/pdks .venv-glayout/bin/python \\
        analog/layout_tools/floorplan/floorplan.py trial <exported>.json [--jumpers] [--signoff]
        routes that arrangement with top.py's router into floorplan/trials/<name>/
        (--jumpers: Metal5 jumpers where they lower the antenna ratio, see jumpers.py;
        --signoff: KLayout DRC + LVS as well). top/<top>/ is never written.

The page reads what top.py wrote for the macro (netlist.json, abstracts/, placement.json) and the
rules in top_flow.yaml. Its routing estimate is estimator.js; only `trial` gives a real answer.
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

import protection

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
TOP = "SNN_signed"
NEW_SPOT = dict(x=650.0, y=660.0)      # um: where the page parks the VT protection in today's layout
DRIVER_DIODE = 0.8976     # um2: diffusion of the chip-level buffer on a macro input (antenna deck)
ANTENNA = dict(limit=400, thickness=0.54, diode_factor=2)          # ANT.16_i_ANT.5 (Metal4)


def read(p: Path):
    return json.loads(p.read_text())


def pin_facts(cell: str) -> dict:
    """Per pin of a flow cell: gate area it drives (um2), whether it touches a source / drain, and
    the Metal4 it already has inside the cell (um). From the LVS reference and the shape list."""
    d = TOOLS / "flow" / cell
    gate, sd = {}, set()
    for line in (d / f"{cell}_lvs_ref.spice").read_text().splitlines():
        m = re.match(r"X\S+ (\S+) (\S+) (\S+) (\S+) [np]fet_03v3 L=([\d.]+)u W=([\d.]+)u nf=(\d+)", line)
        if m:
            drain, g, source, _b, length, width, nf = m.groups()
            gate[g] = gate.get(g, 0.0) + float(length) * float(width) * int(nf)
            sd.update((drain, source))
        elif line.startswith("X"):                     # caps, resistors: no gate, but a path off the net
            sd.update(line.split()[1:3])
    met4 = {}
    shapes = read(d / f"{cell}.shapes.json")
    for x0, y0, x1, y1, net, *_ in shapes.get("met4", []):
        length = max(x1 - x0, y1 - y0)
        if length > 1.0:                               # skip via pads
            met4[net] = met4.get(net, 0.0) + length
    return dict(gate=gate, sd=sd, met4=met4)


def page_data() -> dict:
    import yaml
    d = TOOLS / "top" / TOP
    conf = yaml.safe_load((TOOLS / "top_flow.yaml").read_text())
    nl, plan, today = read(d / "netlist.json"), read(d / "plan.json"), read(d / "placement.json")
    abstracts = {a["symbol"]: a for a in map(read, sorted((d / "abstracts").glob("*.json")))}
    nl = protection.protect(nl)                        # proposed block, see protection.py
    abstracts[protection.CELL] = protection.abstract()
    today["blocks"][protection.ID] = dict(NEW_SPOT, mirrored=False)
    cells = {}
    for a in abstracts.values():
        facts = (dict(gate={}, sd={p["net"] for p in a["ports"]}, met4={}) if a["kind"] == "esd"
                 else pin_facts(a["cell"]))
        x0, y0 = a["bbox"][:2]
        cells[a["cell"]] = dict(
            kind=a["kind"], w=a["size"][0], h=a["size"][1],
            pins=[dict(pin=p["net"], x=round(p["x"] - x0, 3), y=round(p["y"] - y0, 3), side=p["side"])
                  for p in a["ports"]],
            gate={k: round(v, 4) for k, v in facts["gate"].items()}, sd=sorted(facts["sd"]),
            met4={k: round(v, 1) for k, v in facts["met4"].items()})
    role = {protection.ID: "VT protection"}
    for r in plan["rows"]:
        role[r["neuron"]] = f"neuron {r['role']}"
        for k, n in enumerate(r["dac"]):
            role[n] = f"DAC {r['role']}" + (" ab"[k + 1] if len(r["dac"]) > 1 else "")
        role.update({n: f"DPI {r['role']}" for n in r["dpi"]})
        role.update({n: f"DPI_inh {r['role']}" for n in r["dpi_inh"]})
    blocks = [dict(id=n, cell=i["cell"], label=role.get(n, i["cell"]), nets=i["nets"])
              for n, i in nl["instances"].items()]
    rt, pads = conf["routing"], conf["macro_pins"]
    pad = next(iter(today["pads"].values()))
    return dict(
        top=TOP, cells=cells, blocks=blocks, ports=nl["ports"],
        today=dict(W=today["width"], H=today["height"],
                   blocks={n: dict(x=b["x"], y=b["y"], mirrored=b["mirrored"])
                           for n, b in today["blocks"].items()},
                   pads={n: p["x"] for n, p in today["pads"].items()}),
        optional=[protection.ID],
        rules=dict(min_gap=conf["floorplan"]["min_block_gap_um"], margin=conf["floorplan"]["margin_um"],
                   pad_pitch=pads["spacing_um"], pad_w=pad["w"], pad_h=pad["h"],
                   sensitive=rt["sensitive"], driver_diode=DRIVER_DIODE, antenna=ANTENNA))


def st_page(out: Path):
    html = (HERE / "page.html").read_text()
    data = json.dumps(page_data(), separators=(",", ":")).replace("</", "<\\/")
    html = html.replace("/*ESTIMATOR*/", (HERE / "estimator.js").read_text()).replace("/*DATA*/null", data)
    out.write_text(html)
    print(f"wrote {out}")


def check(g: dict, min_gap: float) -> list[str]:
    """Overlaps, gaps and blocks or pads outside the outline."""
    boxes = [(n, b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"])
             for kind in ("blocks", "pads") for n, b in g[kind].items()]
    n_blocks, bad = len(g["blocks"]), []
    for i, a in enumerate(boxes):
        if min(a[1], a[2]) < 0 or a[3] > g["width"] + 1e-6 or a[4] > g["height"] + 1e-6:
            bad.append(f"{a[0]} outside the outline")
        for j, b in enumerate(boxes[i + 1:], i + 1):
            gap = max(b[1] - a[3], a[1] - b[3], b[2] - a[4], a[2] - b[4])
            limit = min_gap if j < n_blocks else 0.8
            if gap < limit - 1e-6:
                bad.append(f"{a[0]} / {b[0]}: gap {gap:.2f} um < {limit} um")
    return bad


def st_trial(src: Path, signoff: bool, jump: bool = False) -> bool:
    """Route an exported arrangement with top.py's own stages, in floorplan/trials/<name>/."""
    sys.path.insert(0, str(TOOLS))
    import top
    g = read(src)
    run = HERE / "trials" / re.sub(r"[^A-Za-z0-9_-]", "_", src.stem)
    work = run / TOP
    shutil.rmtree(run, ignore_errors=True)
    work.mkdir(parents=True)
    ref = TOOLS / "top" / TOP
    for f in ("netlist.json", "abstract.json", "plan.json"):
        shutil.copy(ref / f, work)
    shutil.copytree(ref / "abstracts", work / "abstracts")
    esd = g["blocks"].get(protection.ID)
    if esd:
        protection.add_to(work)
    top.TOPDIR = run                                   # every stage reads and writes here, not in top/
    inst, abstracts = read(work / "netlist.json")["instances"], top.abstracts(TOP)
    if set(g["blocks"]) != set(inst):
        raise SystemExit(f"error: {src} does not hold exactly the macro's blocks: "
                         f"{sorted(set(g['blocks']) ^ set(inst))}")
    for n, b in g["blocks"].items():                   # sizes always from the built cells
        b["w"], b["h"] = abstracts[inst[n]["symbol"]]["size"]
    conf = top.conf()
    conf["routing"]["grow_attempts"] = 0               # the arrangement is the designer's: never widen it
    bad = check(g, float(conf["floorplan"]["min_block_gap_um"]))
    if bad:
        print("\n".join(["NOT routed, placement errors:"] + bad))
        return False
    top.conf = lambda: conf
    top.layout_geometry = lambda _top, _growth=None: g
    top._region_of = lambda _g, x, y: f"({x:.0f}, {y:.0f})"            # failures by position
    top.save(TOP, "place", dict(ok=True, problems=[], **g))
    print(top.st_route(TOP))
    ok = read(work / "route.json")["ok"]
    if ok and esd:
        s = protection.straps(work / f"{TOP}.gds", esd)
        print("VT protection: Metal5 supply straps to the macro's bottom edge: " + ", ".join(
            f"{n} {v['width_um']} um wide, {v['vias_per_layer']} vias per layer" for n, v in s.items()))
    if ok and jump:
        import jumpers
        r = jumpers.add(work / f"{TOP}.gds", work / "placement.json", jumpers.is_input)
        (work / "jumpers.json").write_text(json.dumps(r, indent=1))
        worst = max(r["nets"], key=lambda n: r["nets"][n]["after"])
        print(f"jumpers: {r['jumpers']} on {[n for n, v in r['nets'].items() if v['cuts']]}; highest "
              f"Metal4 antenna ratio {r['nets'][worst]['after']} on {worst} (limit {r['limit']})")
    if ok and signoff:
        print(top.st_signoff(TOP))
        ok = read(work / "signoff.json")["ok"]
    print(f"files: {work}")
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("page")
    p.add_argument("--out", type=Path, default=HERE / "floorplan.html")
    t = sub.add_parser("trial")
    t.add_argument("placement", type=Path)
    t.add_argument("--jumpers", action="store_true")
    t.add_argument("--signoff", action="store_true")
    a = ap.parse_args()
    if a.cmd == "page":
        st_page(a.out)
    else:
        sys.exit(0 if st_trial(a.placement, a.signoff, a.jumpers) else 1)


if __name__ == "__main__":
    main()
