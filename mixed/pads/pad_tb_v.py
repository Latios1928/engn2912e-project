#!/usr/bin/env python3
"""Padded copy of the mixed-signal Verilog testbench: clk, rst, data and addr reach snn_top
through the input pads (snn_in_pads, a SpiceBind black box run in ngspice).

    python3 mixed/pads/pad_tb_v.py <snn_ms_tb*.v> <out.v>

The testbench keeps driving its own clk / rst / data / addr (the board side). They go into
u_in_pads (*_pad ports); its core-side outputs (*_core) replace them on the dut's ports. Every
other line, including what the testbench checks, is unchanged. Use with pad_tb.py --inputs
(the SPICE side of the pads) and SpiceBind bound to both snn_ms_tb.dut.u_snn_analog and
snn_ms_tb.u_in_pads.
"""
import re
import sys


def main(src, dst):
    t = open(src).read()
    ports = {"clk": "clk", "rst": "rst", "data": "data", "addr": "addr"}
    for p in ports:
        t, n = re.subn(rf"(\n\s*\.{p}\s*)\(\s*{p}\s*\)", rf"\1({p}_core)", t, count=1)
        if n != 1:
            sys.exit(f"pad_tb_v.py: no '.{p}({p})' connection on the dut in {src}")
    m = re.search(r"\n(\s*)snn_top dut \(", t)
    if not m:
        sys.exit(f"pad_tb_v.py: no 'snn_top dut (' in {src}")
    ind = m.group(1)
    block = (f"\n{ind}// Input pads (mixed/pads/pad_tb_v.py): board side from the testbench, core side to the dut\n"
             f"{ind}wire clk_core, rst_core;\n{ind}wire [3:0] data_core, addr_core;\n"
             f"{ind}snn_in_pads u_in_pads (\n"
             f"{ind}    .clk_pad(clk), .rst_pad(rst), .data_pad(data), .addr_pad(addr),\n"
             f"{ind}    .clk_core(clk_core), .rst_core(rst_core), .data_core(data_core), .addr_core(addr_core)\n"
             f"{ind});\n")
    t = t[:m.start()] + block + t[m.start():]
    open(dst, "w").write(t)
    print(f"pad_tb_v.py: {dst}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
