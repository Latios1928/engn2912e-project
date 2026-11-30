#!/usr/bin/env python3
"""Simulation copies for the gate-level mixed-signal run (the originals are not changed).

    python3 prep.py <netlist.nl.v> <mixed/snn_ms_tb.v> <out netlist> <out tb>

Netlist (LibreLane final/nl): drop the .Imon / .VT connections of u_snn_analog. In this
run the SPICE side (mixed/snn_ms_tb.spice) sets Imon and VT itself, so the black box
analog/snn/snn_analog.v is compiled without ANALOG_PINS and SpiceBind sees the same
ports as in mixed/.

Testbench (mixed/snn_ms_tb.v): it peeks at RTL-internal signals that a flat gate-level
netlist does not have:
  - dut.pulse (waveform only)          -> dut.u_snn_analog.pulse (same nets)
  - setup check of period / width      -> dropped (internal to regs; ../gls measures the
    pulse timing exactly)
  - setup check of dut.trim / dut.cal  -> dut.u_snn_analog.trim / .cal (macro ports)
"""
import re
import sys


def sub_once(text, old, new, what):
    n = text.count(old)
    if n < 1:
        sys.exit(f"prep.py: {what}: pattern not found: {old!r}")
    return text.replace(old, new)


def main(nl_in, tb_in, nl_out, tb_out):
    nl = open(nl_in).read()
    nl, n = re.subn(r"(snn_analog u_snn_analog \()\.Imon\(Imon\),\s*\.VT\(VT\),\s*", r"\1", nl)
    if n != 1:
        sys.exit(f"prep.py: expected one u_snn_analog with .Imon/.VT first, found {n}")
    open(nl_out, "w").write(nl)

    tb = open(tb_in).read()
    tb = sub_once(tb, "dut.pulse;", "dut.u_snn_analog.pulse;", "pulse")
    # Setup check: period / width are internal to regs (not in the flat netlist; gls/'s
    # timing testbench measures them exactly). trim / cal are ports of the macro instance,
    # so that part of the check stays.
    tb, n = re.subn(r"if \(dut\.u_digital\.period !== 8'd\d+ \|\| dut\.u_digital\.u_regs\.width !== 4'd\d+ \|\|\s*"
                    r"dut\.trim !== TRIM \|\| dut\.cal !== 1'b0\) begin",
                    "if (dut.u_snn_analog.trim !== TRIM || dut.u_snn_analog.cal !== 1'b0) begin"
                    "  // GLS: period / width not visible in the flat netlist", tb)
    if n != 1:
        sys.exit("prep.py: setup check pattern not found in the testbench (did mixed/snn_ms_tb.v change?)")
    tb = sub_once(tb, "dut.u_digital.period, dut.u_digital.u_regs.width, dut.trim, dut.cal);",
                  "8'd0, 4'd0, dut.u_snn_analog.trim, dut.u_snn_analog.cal);", "display")
    for bad in ("u_digital", "dut.trim", "dut.cal"):
        assert bad not in tb, f"prep.py: {bad} still referenced"
    open(tb_out, "w").write(tb)
    print(f"prep.py: {nl_out}, {tb_out}")


if __name__ == "__main__":
    main(*sys.argv[1:5])
