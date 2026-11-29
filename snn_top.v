`timescale 1ns / 1ns

// Chip top level: wires the digital part (digital/snn_digital.v) to the analog
// 2-2-1 network snn_analog. Wiring only.
//
// Pins: clk, rst, data[3:0], addr[3:0] (addr = 4'hF is idle), and out[4:0] =
// spikes of all 5 neurons {output, hidden[1:0], input[1:0]}.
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
    output wire [4:0] out
);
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
      .spike(out)
  );

endmodule
