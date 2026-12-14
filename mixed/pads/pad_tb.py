#!/usr/bin/env python3
"""Padded copy of the mixed-signal SPICE testbench: the chip's pins go through the Chipathon
pad cells (gf180mcu_fd_io, transistor level), as on the chip. Used by `make run PADS=1` and
`make run PADS=all` in librelane/snn_top/gls_ms; see README.md.

    python3 mixed/pads/pad_tb.py [mixed/snn_ms_tb.spice] [-o out.spice] [--load 15p]
                                 [--inputs] [--analog]

Output pads (always). In mixed/snn_ms_tb.spice the macro (X1) drives the nets spike[4:0]
directly. Here:

    X1 ... spike_core[i]  ->  A  gf180mcu_fd_io__bi_t  PAD = spike[i]  -> 15 pF + 1 Mohm
                              (OE = 1, IE = CS = SL = PU = PD = 0, PDRV = 00, as in snn_top.v)

so the Verilog testbench reads the pad pin, as a scope on the board would.

--inputs: also the 10 digital input pads (gf180mcu_fd_io__in_c, PU = PD = 0). SpiceBind drives
  the board side (clk_pad, rst_pad, data_pad[3:0], addr_pad[3:0], each through 50 ohm to the
  pad), and the pads' core side (clk_core, ...) goes back to Verilog, into snn_top. Needs the
  Verilog black box snn_in_pads.v and the padded Verilog testbench from pad_tb_v.py. With two
  SpiceBind instances (HDL_INSTANCE with a comma) SpiceBind uses full-path names: sources
  V<instance path>.<port> and output nodes <instance path>.<port>, which this script writes.
--analog: also the analog pads (gf180mcu_fd_io__asig_5p0) on Imon and VT, on the nets between
  the bench sources and the macro pins.

The pads get their own supplies (Vpad_dvdd: pad ring DVDD, Vpad_vdd: the pads' core-side VDD,
both at p_vdd), so their current is saved separately from the macro's i(Vdd).
"""
import argparse
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IO_SPICE = Path(os.environ.get("PDK_ROOT", "/foss/pdks")) / os.environ.get("PDK", "gf180mcuD") \
    / "libs.ref/gf180mcu_fd_io/spice/gf180mcu_fd_io.spice"
N = 5
MACRO_PATH = "snn_ms_tb.dut.u_snn_analog"  # SpiceBind instances (full-path mode, --inputs)
PADS_PATH = "snn_ms_tb.u_in_pads"
IN_PORTS = ["clk", "rst"] + [f"{b}[{i}]" for b in ("data", "addr") for i in range(4)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tb", nargs="?", type=Path, default=ROOT / "mixed/snn_ms_tb.spice")
    ap.add_argument("-o", type=Path, default=Path("snn_ms_tb_pads.spice"))
    ap.add_argument("--load", default="15p", help="board load on each output pad (plus 1 Mohm)")
    ap.add_argument("--inputs", action="store_true", help="also the 10 digital input pads")
    ap.add_argument("--analog", action="store_true", help="also the analog pads on Imon and VT")
    a = ap.parse_args()

    s = a.tb.read_text()
    spikes = " ".join(f"spike[{i}]" for i in reversed(range(N)))
    if s.count(spikes) != 1:
        sys.exit(f"pad_tb.py: expected the macro's spike ports '{spikes}' once in {a.tb}")
    s = s.replace(spikes, " ".join(f"spike_core[{i}]" for i in reversed(range(N))))

    # pad models: the 6 V devices and diodes they use need these model sections too
    libs = "".join(f".lib @PDK@/sm141064.ngspice {sec}\n" for sec in ("diode_typical", "moscap_typical")
                   if f"sm141064.ngspice {sec}" not in s)
    s, n = re.subn(r"^(\.include @MACRO@)", libs + f".include {IO_SPICE}\n" + r"\1", s, flags=re.M)
    if n != 1:
        sys.exit(f"pad_tb.py: no '.include @MACRO@' line in {a.tb}")

    pads = ["", f"* Output pads (pad_tb.py): spike_core[i] -> bi_t -> pad spike[i] -> {a.load} + 1 Mohm",
            "Vpad_dvdd pad_dvdd 0 {p_vdd}", "Vpad_vdd pad_vdd 0 {p_vdd}"]
    for i in range(N):
        # bi_t: A CS DVDD DVSS IE OE PAD PD PDRV0 PDRV1 PU SL VDD VSS Y
        pads += [f"Xpad{i} spike_core[{i}] 0 pad_dvdd 0 0 pad_vdd spike[{i}] 0 0 0 0 0 pad_vdd 0 "
                 f"pad_y{i} gf180mcu_fd_io__bi_t",
                 f"Cpad{i} spike[{i}] 0 {a.load}", f"Rpad{i} spike[{i}] 0 1Meg"]
    saves = [f"v(spike_core[{i}])" for i in range(N)]
    if a.inputs:
        pads.append("* Input pads: SpiceBind drives <port>_pad (board side, 50 ohm), <port>_core goes to snn_top")
        for p in IN_PORTS:
            base, idx = (p.split("[") + [""])[:2]
            pad_net = f"{base}_pad" + (f"[{idx}" if idx else "")
            core_net = f"{base}_core" + (f"[{idx}" if idx else "")
            pin = f"{base}{idx.rstrip(']')}_pin"
            # in_c: DVDD DVSS PAD PD PU VDD VSS Y
            pads += [f"V{pad_net} {pad_net} 0 0 external", f"R{base}{idx.rstrip(']')}_pad {pad_net} {pin} 50",
                     f"Xin_{base}{idx.rstrip(']')} pad_dvdd 0 {pin} 0 0 pad_vdd 0 {core_net} gf180mcu_fd_io__in_c"]
        saves += ["v(clk_pin)", "v(clk_core)", "v(rst_core)"]
    if a.analog:
        # asig_5p0: ASIG5V DVDD DVSS VDD VSS (the pad is wired straight to the macro pin)
        pads += ["* Analog pads on the bench-held pins Imon and VT",
                 "Xpad_imon Imon pad_dvdd 0 pad_vdd 0 gf180mcu_fd_io__asig_5p0",
                 "Xpad_vt VT pad_dvdd 0 pad_vdd 0 gf180mcu_fd_io__asig_5p0"]
    pads += [".save i(Vpad_dvdd) i(Vpad_vdd) " + " ".join(saves), ""]
    if a.inputs:
        # Two HDL instances: SpiceBind (HDL_INSTANCE with a comma) switches to full-path names.
        # Its inputs are sources named V<instance path>.<port>, its outputs nodes named
        # <instance path>.<port>. The plain nets stay as they are (waveform tools read spike[i]);
        # 0 V sources tie each output node to them.
        pads.append("* SpiceBind full-path outputs (two HDL instances)")
        for i in range(N):
            pads.append(f"Vhdl_spike{i} {MACRO_PATH}.spike[{i}] spike[{i}] 0")
        for p in IN_PORTS:
            base, idx = (p.split("[") + [""])[:2]
            core = f"{base}_core" + (f"[{idx}" if idx else "")
            pads.append(f"Vhdl_{base}{idx.rstrip(']')}_core {PADS_PATH}.{core} {core} 0")
        pads.append(".save " + " ".join([f"v({MACRO_PATH}.spike[{i}])" for i in range(N)]
                                        + [f"v({PADS_PATH}.{b}_core" + (f"[{i}])" if i else ")")
                                           for b, i in [("clk", ""), ("rst", "")]
                                           + [(b, str(k)) for b in ("data", "addr") for k in range(4)]]))
    s, n = re.subn(r"^(\* Gear integration)", "\n".join(pads) + r"\n\1", s, flags=re.M)
    if n != 1:
        sys.exit(f"pad_tb.py: no '* Gear integration' line in {a.tb} to insert the pads before")
    if a.inputs:
        def rename(m):
            net = m.group(2)
            path = PADS_PATH if net.split("[")[0].endswith("_pad") else MACRO_PATH
            return f"V{path}.{net} {net} 0 0 external"
        s, n = re.subn(r"^V(\S+) (\S+) 0 0 external$", rename, s, flags=re.M)
        print(f"pad_tb.py: {n} SpiceBind sources renamed to full paths")
    a.o.write_text(s)
    extra = (", 10 input pads" if a.inputs else "") + (", 2 analog pads" if a.analog else "")
    print(f"pad_tb.py: {a.o} ({N} output pads, {a.load} each{extra})")


if __name__ == "__main__":
    main()
