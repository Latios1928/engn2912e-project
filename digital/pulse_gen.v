`timescale 1ns / 1ns

// Input pulse generator. Two channels share one counter. Every period, each
// channel whose en bit was high at the end of the previous period outputs a
// pulse of width clk cycles. en, period and width are sampled only at period
// boundaries, so a pulse is never cut short or stretched. Outputs come straight
// from flip-flops, since they drive the analog DAC enables.
//
// period: 4 clk cycles per step, 4-1020 cycles; 0 means 1024. width: 0-15 clk
// cycles, 0 = no pulses. The rate needs no fine steps but the charge per pulse
// does, so the period is scaled and the width is not.
// At a 1 MHz clk the reset values in regs (50, 10) give 10 us pulses every
// 200 us.
module pulse_gen (
    input  wire       clk,
    input  wire       rst,     // synchronous, active high
    input  wire [7:0] period,
    input  wire [3:0] width,
    input  wire [1:0] en,
    output reg  [1:0] pulse
);
  reg  [9:0] cnt;  // position in the period (clk cycles)
  reg  [1:0] en_q;  // en as sampled at the start of this period
  reg  [7:0] period_q;  // timing of this period
  reg  [3:0] width_q;

  // Last count of this period, 4 * period_q - 1; with 10-bit wraparound,
  // period_q = 0 gives 1023 (a 1024-cycle period).
  wire [9:0] last = {period_q, 2'b00} - 10'd1;
  wire       wrap = (cnt == last);

  wire [9:0] cnt_n = wrap ? 10'd0 : cnt + 10'd1;
  wire [1:0] en_n = wrap ? en : en_q;
  wire [3:0] width_n = wrap ? width : width_q;

  always @(posedge clk) begin
    if (rst) begin
      cnt      <= 10'd0;
      en_q     <= 2'b00;
      period_q <= period;
      width_q  <= width;
      pulse    <= 2'b00;
    end else begin
      cnt   <= cnt_n;
      en_q  <= en_n;
      pulse <= en_n & {2{cnt_n < {6'd0, width_n}}};
      if (wrap) begin
        period_q <= period;
        width_q  <= width;
      end
    end
  end

endmodule
