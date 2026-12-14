`timescale 1ns / 1ns

// Verilog view of the chip's 10 digital input pads (gf180mcu_fd_io__in_c, PU = PD = 0 as tied
// in snn_top.v) for the mixed-signal run with all pads (make run PADS=all in
// librelane/snn_top/gls_ms). An empty black box: SpiceBind connects its ports to the pads in
// the SPICE testbench (mixed/pads/pad_tb.py --inputs). The testbench drives the board side
// (*_pad); the pads' core side (*_core) drives snn_top.
/* verilator lint_off UNUSEDSIGNAL */
/* verilator lint_off UNDRIVEN */
(* blackbox *)
module snn_in_pads (
    input  wire       clk_pad,
    input  wire       rst_pad,
    input  wire [3:0] data_pad,
    input  wire [3:0] addr_pad,
    output wire       clk_core,
    output wire       rst_core,
    output wire [3:0] data_core,
    output wire [3:0] addr_core
);
endmodule
/* verilator lint_on UNDRIVEN */
/* verilator lint_on UNUSEDSIGNAL */
