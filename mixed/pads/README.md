# Mixed-signal run through the pads

The gate-level mixed-signal run (`librelane/snn_top/gls_ms`: Icarus + SpiceBind + ngspice) with
the chip's pins going through the Chipathon pad cells, transistor level (`gf180mcu_fd_io`), so
the testbench sees the chip as a board would.

```sh
cd librelane/snn_top/gls_ms
make run PADS=all PEX=1 SETTLE=500 RUN=1500   # every signal pin through its pad
make run PADS=1 PEX=1                         # only the spike outputs through their pads
```

`PADS=all` covers all 17 signal pins:

| Pins | Pad cell | Setup (tie-offs as in `snn_top.v`) |
|---|---|---|
| `clk`, `rst`, `data[3:0]`, `addr[3:0]` | `in_c` | PU = PD = 0; the testbench drives the pad through 50 Ω; the pad's output drives the gate-level netlist |
| `out[4:0]` (spikes) | `bi_t` | OE = 1, IE = CS = SL = PU = PD = 0, 4 mA; 15 pF + 1 MΩ on the pin; the testbench reads the pin |
| `Imon`, `VT` | `asig_5p0` | between the bench sources (1.65 V, 1.66 V) and the macro pins |

The supplies (`VDDA`, `VSSA`, `VDDD`, `VSSD`) are ideal sources; their pads are not simulated.
The pads have their own 3.3 V sources (`Vpad_dvdd`, `Vpad_vdd`), so their current is saved
separately.

## Files

| File | |
|---|---|
| `pad_tb.py` | writes the padded SPICE testbench from `mixed/snn_ms_tb.spice` (`--inputs`, `--analog`) |
| `pad_tb_v.py` | writes the padded Verilog testbench: `clk`, `rst`, `data`, and `addr` go through `u_in_pads` to the dut |
| `snn_in_pads.v` | Verilog black box for the 10 input pads; SpiceBind runs it in ngspice |

`mixed/snn_ms_run.py` takes `--tb` (the padded SPICE testbench) and `--hdl-instance` (the
SpiceBind instances, here the macro and `snn_ms_tb.u_in_pads`).

The input pads run in SPICE but are driven from Verilog, so SpiceBind binds two instances. With
two (`HDL_INSTANCE` with a comma), SpiceBind uses full-path names: sources
`V<instance path>.<port>` and output nodes `<instance path>.<port>`. `pad_tb.py --inputs` writes
those names; with plain names every input stays at 0 V.

## Run time

With the clock through a pad, ngspice resolves every clock edge, so the run is about 20 times
slower than without pads: 0.15–0.23 µs of simulated time per second with the post-layout macro.
Hence the shorter settle and run times (0.5 ms and 1.5 ms instead of 4 ms and 3 ms). Three
scenarios at once took about 2.5 h, and five took about 4 h, on 16 cores. Every simulation uses
several cores, so running all 8 at once is slower per scenario.

## Results: `PADS=all PEX=1 SETTLE=500 RUN=1500`

**All 8 scenarios pass with every signal pin through its pad.**

| Scenario | Fired (expected) | Spikes at the pins, in0 / in1 / hid0 / hid1 / out |
|---|---|---|
| 1 all weights max, no input | 00000 (00000) | 0 / 0 / 0 / 0 / 0 |
| 2 pulse 0 → input 0 only | 00001 (00001) | 16 / 0 / 0 / 0 / 0 |
| 3 path in1 → hid1 → out | 11010 (11010) | 0 / 18 / 0 / 13 / 12 |
| 4 as 3, hid1 → out = 0 | 01010 (01010) | 0 / 17 / 0 / 13 / 0 |
| 5 as 3, plus in0 -\| hid1 | 00011 (00011) | 19 / 19 / 0 / 0 / 0 |
| 6 pulse 0 -\| input 0 | 00000 (00000) | 0 / 0 / 0 / 0 / 0 |
| 7 hid0 -\| out against hid1 → out (tie) | 01111 (01111) | 20 / 20 / 16 / 16 / 0 |
| 8 control for 7 | 11111 (11111) | 19 / 19 / 15 / 15 / 12 |

- The chip configures through the input pads in every scenario (the testbench's register setup
  check passes).
- In every scenario the spike counts at the pins equal those at the macro outputs
  (`spike_core`): the output pads lose and add no pulses.
- The counts are about half those of the unpadded run because the run window is 1.5 ms instead
  of 3 ms.
