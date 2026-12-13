#!/usr/bin/env python3
"""Pad-level simulations of the two analog pins, VT and Imon.

    python3 analog/testbenches/pads/run_pads.py                     # everything, about 7 minutes
    python3 analog/testbenches/pads/run_pads.py --only pad,imon     # some parts: pad, imon, settle, power, network
    python3 analog/testbenches/pads/run_pads.py --macro DIR         # another SNN_signed folder (with pex/)

Circuit: board source -> source resistance and board / cable capacitance -> bond wire -> analog
pad gf180mcu_fd_io__asig_5p0 -> macro pin of the post-layout SNN_signed (C-only extraction). The
default macro is the floorplan trial `trial1_vt_protection`, which has the organizers' secondary
ESD cell (io_secondary_5p0) between its VT pin and the neurons.

Parts
  pad      the pad and the ESD cell alone: leakage against pin voltage, capacitance
  imon     Imon at every trim code: at the macro pin without a pad, and measured through the pad,
           with and without an ESD cell of its own (a "what if": the layout has none on Imon)
  settle   Imon after a trim code step, for a few meter resistances
  power    VT applied while VDDA is off: current through the ESD diodes into the dead supply
  network  the eight scenarios of ../snn/run_snn_signed.py, without pads and with two boards

Models
  pad      PDK netlist (libs.ref/gf180mcu_fd_io/spice): the four ESD diode groups and the supply
           clamp capacitor. It has no wiring, so R_PAD and C_PAD are added. Both were measured on
           the organizers' extracted pad (sscs-chipathon-2026, examples/pads_simulation). That
           extraction is not used itself: its ~19000 milliohm resistors give a rounding error of
           about 0.9 nA at 1.65 V, with or without the diodes.
  supplies DVDD = VDD = VDDA = 3.3 V and DVSS = VSS = VSSA: the analog pads sit in the analog part of
           the ring. An assumption, as are the bond wire, package and board values below.
  leakage  the PDK diode models (typical / ss / ff). Real pads can leak more: see "Leakage limit"
           in the report. GMIN is lowered to 1e-15 S, because ngspice's default (1e-12) adds
           picoamps of its own.
Not covered: an ESD discharge, package coupling between pins, the digital pads.

Writes results/pads.md.
"""
import argparse
import re
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "snn")]
import tbtools as tb  # noqa: E402
import run_snn_signed as snn  # noqa: E402

TRIAL = tb.ROOT / "analog/layout_tools/floorplan/trials/trial1_vt_protection/SNN_signed"
IO_LIB = Path("/foss/pdks/gf180mcuD/libs.ref/gf180mcu_fd_io/spice/gf180mcu_fd_io.spice")
MODELS = "/foss/pdks/gf180mcuD/libs.tech/ngspice"
R_PAD, C_PAD = 1.5, 1.3e-12          # pad wiring, from the organizers' extraction (2.16 - 0.88 pF)
L_BOND, R_BOND, C_PKG = 5e-9, 0.2, 1e-12   # assumed
VT, VIM = 1.66, 1.65
RUNS = HERE / "runs"
# diode and MOS capacitor sections of each corner (tbtools.prepare does the rest)
EXTRA = {"tt": "typical", "ss": "ss", "ff": "ff", "sf": "typical", "fs": "typical"}

PADS = """* ---- pads ----
.subckt anapad board core VDD VSS
L1 board p1 {lb}
R1 p1 pad {rb}
C1 pad 0 {cpk}
C2 pad VSS {cp}
XP pad VDD VSS VDD VSS gf180mcu_fd_io__asig_5p0
R2 pad core {rp}
.ends
.subckt esdcell ASIG5V to_gate VDD VSS
D1 VSS to_gate diode_nd2ps_06v0 area=100p pj=40u m=4
D2 to_gate VDD diode_pd2nw_06v0 area=100p pj=40u m=4
XR1 to_gate ASIG5V VDD ppolyf_u r_width=40u r_length=10u
.ends
""".format(lb=L_BOND, rb=R_BOND, cpk=C_PKG, cp=C_PAD, rp=R_PAD)


def io_lib():
    """Copy of the analog pad's netlist that ngspice can read: it rejects `m=` on the voltage
    dependent MOS capacitor. That capacitor scales with area only, so m goes into the width."""
    s = IO_LIB.read_text()
    sub = re.search(r"^\.SUBCKT gf180mcu_fd_io__asig_5p0 .*?^\.ENDS", s, re.M | re.S).group(0)
    sub, n = re.subn(r"cap_nmos_06v0 m=([\d.]+) c_length=(\S+) c_width=(\S+)",
                     lambda m: f"cap_nmos_06v0 c_length={m[2]} c_width={float(m[1]) * float(m[3]):g}", sub)
    if n != 1:
        raise RuntimeError("asig_5p0: unexpected netlist")
    return sub + "\n"


def header(corner):
    x = EXTRA[corner]
    return (f".lib {MODELS}/sm141064.ngspice diode_{x}\n.lib {MODELS}/sm141064.ngspice moscap_{x}\n"
            ".options gmin=1e-15\n")


def macro_deck(corner):
    """The SNN testbench with the post-layout macro, with the models the pads need."""
    i = max(k for k, ln in enumerate(DECK) if ln.startswith(".lib"))
    return "\n".join(DECK[:i + 1]) + "\n" + header(corner) + io_lib() + PADS + "\n".join(DECK[i + 1:]) + "\n"


def load_macro(src):
    """Netlist the SNN testbench and swap in the extraction of `src`, from a private copy."""
    global DECK, CORE
    d = RUNS / "_macro"
    shutil.rmtree(d, ignore_errors=True)
    (d / "pex").mkdir(parents=True)
    for f in ("SNN_signed.gds", "pex/SNN_signed.gds", "pex/SNN_signed_pex.spice"):
        shutil.copy(src / f, d / f)
    p = d / "pex/SNN_signed_pex.spice"
    t = p.read_text()
    core = re.search(r"^X\S+ (\S+) VT VDD ppolyf_u ", t, re.M)     # the ESD cell's resistor
    CORE = re.sub(r"\W", "__", core[1]).lower() if core else None
    # Magic names a membrane net after either block on it, and which one depends on the
    # arrangement. use_pex expects the DPI's name.
    t = re.sub(r"(?<=\s)neuron_(\d)\.VMEM(?=\s)", r"DPI_\1.Isyn", t)
    p.write_text(t)
    snn.MACRO, snn.PEX = d, p
    text = snn.use_pex(tb.netlist(snn.HERE / f"{snn.TB}.sch", RUNS / "_netlist").read_text())
    if "res_typical" not in text:
        raise RuntimeError("this macro has no on-chip reference (Imon); use a newer SNN_signed")
    DECK = text.splitlines()


def patch(text, old, new):
    """Replace the one line that starts with `old`."""
    out, n = re.subn(rf"^{re.escape(old)}\b.*$", lambda m: new, text, flags=re.M)
    if n != 1:
        raise RuntimeError(f"{old}: {n} lines, expected 1")
    return out


def control(text, body):
    return re.sub(r"^\.control.*?^\.endc", lambda m: f".control\n{body}\n.endc", text, flags=re.M | re.S)


def vt_board(r, c):
    return (f"VVT vt_src 0 {VT}\nRVT vt_src vt_brd {r}\nCVT vt_brd 0 {c}\n"
            "XPVT vt_brd VT VDD VSS anapad")


def imon_board(r, c, cell=False, pad=True):
    """Meter at VIM behind r and c; i(Vimon) is the meter's reading. r = None: nothing connected."""
    s = f"Vimon im_src 0 {VIM}\n" + (f"RIM im_src im_brd {r}\n" if r is not None else "RIM im_src 0 1\n")
    if not pad:
        return s + "RIMC im_brd Imon 1m"
    s += f"CIM im_brd 0 {c}\n"
    if cell:
        return s + "XPIM im_brd im_pin VDD VSS anapad\nXEIM im_pin Imon VDD VSS esdcell"
    return s + "XPIM im_brd Imon VDD VSS anapad"


def run(cases, texts, jobs):
    """tbtools.run_cases with one netlist per case. Failed cases stop the report."""
    for c in cases:
        c.tb = c.name
    tb.run_cases(cases, texts, RUNS, jobs=jobs)
    bad = [c.name for c in cases if not c.ok]
    if bad:
        raise RuntimeError(f"failed: {', '.join(bad)} (see runs/<name>/ngspice.log)")


def si(x, unit, digits=3):
    if x == 0:
        return f"0 {unit}"
    for f, p in ((1, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p"), (1e-15, "f")):
        if abs(x) >= f * 0.9995:
            break
    return f"{float(f'{x / f:.{digits}g}'):g} {p}{unit}"


# ---------------------------------------------------------------------------- pad
VPIN = (0.1, 0.5, 1.0, 1.65, 2.0, 2.5, 3.0, 3.2)


def part_pad(a):
    cases, texts = [], {}
    for cor in ("tt", "ff", "ss"):
        for T in (27, 85):
            n = f"pad_{cor}{T}"
            body = "\n".join(
                f"alter V1 {v}\nalter V2 {v}\nop\nlet a=-i(v1)\nlet b=-i(v2)\n"
                f'echo "RES p{k}=$&a"\necho "RES e{k}=$&b"' for k, v in enumerate(VPIN))
            texts[n] = ("* pad alone\n" f".include {MODELS}/design.ngspice\n.lib {MODELS}/sm141064.ngspice typical\n"
                        f".lib {MODELS}/sm141064.ngspice res_typical\n" + header(cor) + io_lib() + PADS +
                        f"VDD VDD 0 3.3\nV1 p 0 {VIM} ac 1\nV2 e 0 {VIM} ac 1\n"
                        "XP p VDD 0 VDD 0 gf180mcu_fd_io__asig_5p0\nXE e g VDD 0 esdcell\n"
                        f".control\n{body}\nalter V1 {VIM}\nalter V2 {VIM}\nop\nac lin 1 1e6 1e6\n"
                        "let cp=-imag(i(v1))/(2*pi*1e6)\nlet ce=-imag(i(v2))/(2*pi*1e6)\n"
                        'echo "RES cp=$&cp"\necho "RES ce=$&ce"\n.endc\n.end\n')
            cases.append(tb.Case(name=n, tb=n, corner=cor, temp=T))
    run(cases, texts, a.jobs)
    L = ["## 1. Pad and ESD cell alone", "",
         "Current into the pin (+ = the pin sinks current), PDK diode models, 3.3 V.", "",
         "| diodes, temp | part | " + " | ".join(f"{v:g} V" for v in VPIN) + " | C at 1.65 V |",
         "|---|---|" + "---|" * (len(VPIN) + 1)]
    for c in cases:
        for key, name, cap in (("p", "pad", c.results["cp"] + C_PAD), ("e", "ESD cell", c.results["ce"])):
            L.append(f"| {c.corner}, {c.temp:g} °C | {name} | " +
                     " | ".join("< 0.01 pA" if abs(c.results[f"{key}{k}"]) < 1e-14 else
                                f"{c.results[f'{key}{k}'] * 1e12:.2f} pA" for k in range(len(VPIN))) + f" | {si(cap, 'F')} |")
    worst = max(abs(c.results[f"{k}{i}"]) for c in cases for k in "pe" for i in range(len(VPIN)))
    print(f"pad: largest leakage of one part {si(worst, 'A')}")
    return L + ["", f"Pad capacitance includes {C_PAD * 1e12:g} pF of wiring (extracted)."]


# --------------------------------------------------------------------------- imon
def part_imon(a):
    V = (("nopad", dict(pad=False)), ("pad", {}), ("cell", dict(cell=True)))
    cond = (("tt", 27), ("ss", 27), ("ff", 27), ("tt", 0), ("tt", 85), ("ff", 85))
    cases, texts = [], {}
    body = ["save i(Vimon) v(Imon)"]
    for k in range(16):
        body += [f"alter Vtrim{b} {3.3 * ((k >> b) & 1)}" for b in range(4)]
        body += ["op", "let x=-i(Vimon)", f'echo "RES i{k}=$&x"']
    body += [f"alter Vtrim{b} {3.3 * ((9 >> b) & 1)}" for b in range(4)]
    for j, v in enumerate((0.1, 0.3, 0.6, 1.2, 1.65, 2.1, 3.0)):
        body += [f"alter Vimon {v}", "op", "let x=-i(Vimon)", f'echo "RES v{j}=$&x"']
    for cor, T in cond:
        for n0, kw in V:
            n = f"imon_{n0}_{cor}{T}"
            t = patch(macro_deck(cor), "Vimon", imon_board(0.001, 100e-12, **kw))
            texts[n] = control(t, "\n".join(body))
            cases.append(tb.Case(name=n, tb=n, corner=cor, temp=T, params={"p_vt": VT}))
    run(cases, texts, a.jobs)
    R = {(c.tags.get("v") or c.name.split("_")[1], c.corner, c.temp): c.results for c in cases}
    L = ["## 2. Imon through its pad", "",
         f"Meter holds the pin at {VIM} V. Error = reading through the pad minus the macro pin's own "
         "current, largest over the 16 trim codes (ngspice prints 6 digits, so up to 1 pA is rounding). "
         "One trim step is about 4.35 nA.", "",
         "| corner, temp | Imon at code 0 / 9 / 15, no pad | smallest step | error, pad | error, pad + ESD cell |",
         "|---|---|---|---|---|"]
    top = 0
    for cor, T in cond:
        r0, r1, r2 = (R[(v, cor, T)] for v in ("nopad", "pad", "cell"))
        e1, e2 = (max(abs(r[f"i{k}"] - r0[f"i{k}"]) for k in range(16)) for r in (r1, r2))
        st = min(r0[f"i{k + 1}"] - r0[f"i{k}"] for k in range(15))
        top = max(top, e1, e2)
        L.append(f"| {cor}, {T} °C | " + " / ".join(f"{r0[f'i{k}'] * 1e9:.2f}" for k in (0, 9, 15)) +
                 f" nA | {si(st, 'A')} | {si(e1, 'A', 2)} | {si(e2, 'A', 2)} |")
    r = R[("cell", "tt", 27)]
    L += ["", "Reading against the voltage the meter holds (tt, 27 °C, code 9, pad + ESD cell):", "",
          "| pin voltage | " + " | ".join(f"{v} V" for v in (0.1, 0.3, 0.6, 1.2, 1.65, 2.1, 3.0)) + " |",
          "|---|" + "---|" * 7, "| Imon | " + " | ".join(f"{r[f'v{j}'] * 1e9:.2f} nA" for j in range(7)) + " |"]
    print(f"imon: largest pad error {si(top, 'A')}")
    return L


# ------------------------------------------------------------------------- settle
def part_settle(a):
    rs = (1e3, 100e3, 1e6)
    cases, texts = [], {}
    for r in rs:
        n = f"settle_{r:g}"
        stop = max(200e-6, 25 * r * 110e-12)
        t = patch(macro_deck("tt"), "Vimon", imon_board(r, 100e-12))
        t = patch(t, "Vtrim0", "Vtrim0 trim[0] 0 PULSE(0 3.3 10u 10n 10n 1 2)")      # code 8 -> 9
        t = patch(t, "Vcal", "Vcal cal 0 3.3")
        texts[n] = control(t, f"save i(Vimon)\ntran {stop / 2000:g} {stop:g}\nset wr_singlescale\nset wr_vecnames\n"
                              'wrdata out.txt i(Vimon)\necho "RES done=1"')
        cases.append(tb.Case(name=n, tb=n, params={"p_vt": VT}, tags={"r": r}))
    run(cases, texts, a.jobs)
    L = ["## 3. Imon after a trim step", "",
         "Code 8 -> 9 with `cal` = 1 (tt, 27 °C), 100 pF of cable and board. Settled = within a tenth "
         "of the step for good.", "", "| meter resistance | step | settled after | voltage lost in the meter |", "|---|---|---|---|"]
    for c in cases:
        d = tb.read_wrdata(RUNS / c.name / "out.txt")
        t, i = d["time"], [-x for x in d["i(vimon)"]]
        a0, a1 = i[next(k for k, x in enumerate(t) if x > 9e-6)], i[-1]
        late = [x for x, y in zip(t, i) if abs(y - a1) > 0.1 * abs(a1 - a0)]
        ts = max(late) - 10e-6 if late else 0
        L.append(f"| {si(c.tags['r'], 'Ω') if c.tags['r'] < 1e3 else f'{c.tags['r'] / 1e3:g} kΩ'} | "
                 f"{a0 * 1e9:.2f} -> {a1 * 1e9:.2f} nA | {si(ts, 's', 2)} | {si(a1 * c.tags['r'], 'V', 2)} |")
    return L


# -------------------------------------------------------------------------- power
def part_power(a):
    rs = (0.01, 100, 1e3, 10e3, 100e3)
    n, body = "power_tt27", []
    for k, r in enumerate(rs):
        body += [f"alter RVT {r}", "op", "let x=-i(VVT)", f'echo "RES i{k}=$&x"']
    texts = {n: (f"* VT on, VDDA off\n.include {MODELS}/design.ngspice\n.lib {MODELS}/sm141064.ngspice typical\n"
                 f".lib {MODELS}/sm141064.ngspice res_typical\n" + header("tt") + io_lib() + PADS +
                 "VDD VDD 0 0\nVSS VSS 0 0\n" + vt_board(1, 1e-12) + "\nXE VT g VDD VSS esdcell\n"
                 ".control\n" + "\n".join(body) + "\n.endc\n.end\n")}
    c = tb.Case(name=n, tb=n)
    run([c], texts, 1)
    L = ["## 4. VT applied while VDDA is off", "",
         f"VDDA held at 0 V, VT source at {VT} V. The current flows through the diodes to VDDA.", "",
         "| resistance in series with VT | current |", "|---|---|"]
    for k, r in enumerate(rs):
        L.append(f"| {'none' if r < 1 else f'{r:g} Ω' if r < 1e3 else f'{r / 1e3:g} kΩ'} | {si(c.results[f'i{k}'], 'A') if r >= 1 else 'limited only by the source'} |")
    return L


# ------------------------------------------------------------------------ network
BOARDS = [   # name, description, VT board, Imon board
    ("ideal", "no pads, ideal sources on the macro pins", None, None),
    ("good", "pads; VT from 100 Ω with 100 nF on the board; meter (1 kΩ, 100 pF) on Imon", (100, 100e-9), (1e3, 100e-12)),
    ("bad", "pads; VT from 100 kΩ with only 10 pF; Imon left open", (100e3, 10e-12), (None, 5e-12)),
]


def part_network(a):
    vec = ["v(vt)", "v(imon)"] + ([f"v(x1.{CORE})"] if CORE else [])
    cases, texts = [], {}
    for b, _, vt, im in BOARDS:
        t = macro_deck("tt")
        if vt:
            t = patch(patch(t, "VVT", vt_board(*vt)), "Vimon", imon_board(*im))
        t, n = re.subn(r"^(\s*(?:save|wrdata) .*)$", lambda m: m[1] + " " + " ".join(vec), t, flags=re.M)
        if n != 2:
            raise RuntimeError("unexpected .control block")
        for s in snn.SCENARIOS:
            name = f"net_{b}_s{s[0].split()[0]}"
            texts[name] = t
            cases.append(tb.Case(name=name, tb=name, params=snn.params(s[1], s[2]), tags={"scen": s, "b": b}))
    run(cases, texts, a.jobs)
    snn.HERE = HERE
    L = ["## 5. The network with pads", "", "Post-layout macro, tt 27 °C, 3 ms per scenario."]
    L += [f"- **{b}**: {d}" for b, d, _, _ in BOARDS]
    L += ["", "Spikes per neuron (" + ", ".join(snn.NEURONS) + "); bold = wrong neurons fired.", "",
          "| scenario | " + " | ".join(b[0] for b in BOARDS) + " |", "|---|" + "---|" * len(BOARDS)]
    rip, npass, shift = {}, {}, 0
    for s in snn.SCENARIOS:
        row, ref = [], None
        for c in (c for c in cases if c.tags["scen"] is s):
            cnt, first, ok = snn.evaluate(c)
            b = c.tags["b"]
            npass[b] = npass.get(b, 0) + ok
            x = " / ".join(map(str, cnt))
            row.append(x if ok else f"**{x}**")
            ref = ref or first
            shift = max([shift] + [abs(p - q) for p, q in zip(first, ref) if p and q])
            d = tb.read_wrdata(RUNS / c.name / f"{snn.TB}.txt")
            for v in vec:
                y = [q for tt, q in zip(d["time"], d[v]) if tt > 20e-6]
                o = rip.setdefault((b, v), [9, -9])
                o[0], o[1] = min(o[0], min(y)), max(o[1], max(y))
        L.append(f"| {s[0]} | " + " | ".join(row) + " |")
    L += ["| **pass** | " + " | ".join(f"{npass[b[0]]} / {len(snn.SCENARIOS)}" for b in BOARDS) + " |", "",
          f"Largest shift of any first spike: {si(shift, 's', 2)}.", "", "Lowest to highest voltage over all scenarios:", "",
          "| node | " + " | ".join(b[0] for b in BOARDS) + " |", "|---|" + "---|" * len(BOARDS)]
    names = {"v(vt)": "VT, macro pin", "v(imon)": "Imon, macro pin"}
    for v in vec:
        L.append(f"| {names.get(v, 'VT at the neurons (after the ESD cell)')} | " + " | ".join(
            f"{rip[(b[0], v)][0]:.4f} to {rip[(b[0], v)][1]:.4f} V" for b in BOARDS) + " |")
    print("network: " + ", ".join(f"{b} {k}/{len(snn.SCENARIOS)}" for b, k in npass.items()))
    return L


PARTS = {"pad": part_pad, "imon": part_imon, "settle": part_settle, "power": part_power, "network": part_network}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default=",".join(PARTS))
    ap.add_argument("--macro", type=Path, default=TRIAL)
    ap.add_argument("--jobs", type=int, default=8)
    a = ap.parse_args()
    t0 = time.time()
    want = a.only.split(",")
    load_macro(a.macro.resolve())
    L = ["# Pad-level simulation of VT and Imon", "",
         f"Generated by `run_pads.py` on {time.strftime('%Y-%m-%d %H:%M')}. Macro: "
         f"`{a.macro.resolve().relative_to(tb.ROOT)}` (post-layout, C only), "
         + ("with" if CORE else "**without**") + " a secondary ESD cell on VT.",
         "Circuit, models and assumptions: the docstring of `run_pads.py`."]
    for p in want:
        print(f"-- {p}", flush=True)
        L += [""] + PARTS[p](a)
    L += ["", "## Leakage limit", "",
          "The models give typical leakage; a real pad may leak more. What the circuit tolerates:", "",
          "- **Imon:** any leakage adds to the reading. Half a trim step is about 2.2 nA.",
          "- **VT:** the neurons draw no DC current, so the error is leakage times the source resistance: "
          "10 nA through 100 kΩ is 1 mV.", "", f"Run time {time.time() - t0:.0f} s."]
    full = want == list(PARTS) and a.macro.resolve() == TRIAL
    out = HERE / "results" / ("pads.md" if full else "pads__" + "-".join(want) + ".md")
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(L) + "\n")
    print(f"wrote {out} ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
