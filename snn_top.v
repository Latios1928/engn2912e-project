`timescale 1ns / 1ns

// Chip top level: wires the digital part (digital/snn_digital.v) to the analog
// 2-2-1 network snn_analog. Wiring only.
//
// Pins: clk, rst, data[3:0], addr[3:0] (addr = 4'hF is idle), and out_OUT[4:0] =
// spikes of all 5 neurons {output, hidden[1:0], input[1:0]}.
//
// Pad controls: the Chipathon pad frame puts a GF180 I/O cell at every pin, and
// each cell's control inputs come from this block as <pin>_<CTRL> ports with
// constant values (names and positions: librelane/snn_top/E01_A_librelane.def).
// Inputs (in_c / in_s): no pull-up or pull-down. The out pads (bi_t) are used
// as outputs only: driver on (OE), input path off (IE), CMOS input type,
// fast slew, no pulls, 4 mA drive. Their input side, out_IN, is unused.
//
// Analog pins Imon (copy of the bias current, measured off chip to set the
// trim code) and VT (neuron threshold, 1.66 V) go straight to the analog
// macro. They exist only when ANALOG_PINS is defined: the layout build
// (LibreLane) defines it, so the chip top has them as ports and the router
// connects them to the macro. The simulations do not: in mixed/ the SPICE side
// sets Imon and VT itself. Supplies are not Verilog signals.
//
// snn_analog is the black box analog/snn/snn_analog.v. In mixed/, SpiceBind
// connects it to the transistor-level network; on the chip it is the analog
// macro librelane/macros/snn_analog (SNN_signed with power rings).
module snn_top (
`ifdef ANALOG_PINS
    inout  wire       Imon,  // analog: bias current monitor (hold at 1.65 V)
    inout  wire       VT,    // analog: neuron threshold voltage
`endif
    input  wire       clk,
    input  wire       rst,   // synchronous, active high
    input  wire [3:0] data,
    input  wire [3:0] addr,  // 4'hF = idle (no write)
    output wire [4:0] out_OUT,  // spikes
    /* verilator lint_off UNUSEDSIGNAL */
    input  wire [4:0] out_IN,   // pad input side, unused
    /* verilator lint_on UNUSEDSIGNAL */

    // Pad controls, constant
    output wire       clk_PU,
    output wire       clk_PD,
    output wire       rst_PU,
    output wire       rst_PD,
    output wire [3:0] data_PU,
    output wire [3:0] data_PD,
    output wire [3:0] addr_PU,
    output wire [3:0] addr_PD,
    output wire [4:0] out_OE,
    output wire [4:0] out_IE,
    output wire [4:0] out_CS,
    output wire [4:0] out_SL,
    output wire [4:0] out_PU,
    output wire [4:0] out_PD,
    output wire [4:0] out_PDRV0,
    output wire [4:0] out_PDRV1
);
  assign {clk_PU, clk_PD, rst_PU, rst_PD} = 4'b0;
  assign {data_PU, data_PD, addr_PU, addr_PD} = 16'b0;
  assign out_OE = 5'h1F;  // output driver on
  assign {out_IE, out_CS, out_SL, out_PU, out_PD, out_PDRV0, out_PDRV1} = 35'b0;

  wire [31:0] w;
  wire [ 7:0] s;
  wire [ 1:0] pulse;
  wire [ 3:0] trim;
  wire        cal;

  snn_digital u_digital (
      .clk(clk),
      .rst(rst),
      .data(data),
      .addr(addr),
      .w(w),
      .s(s),
      .pulse(pulse),
      .trim(trim),
      .cal(cal)
  );

  snn_analog u_snn_analog (
`ifdef ANALOG_PINS
      .Imon(Imon),
      .VT(VT),
`endif
      .w(w),
      .s(s),
      .pulse(pulse),
      .trim(trim),
      .cal(cal),
      .spike(out_OUT)
  );

endmodule
