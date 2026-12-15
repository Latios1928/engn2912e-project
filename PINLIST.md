# Pin list: final top level

Chip top `snn_top.v` = digital `snn_digital` (LibreLane, `librelane/snn_top`) + analog macro
`SNN_signed` (`analog/layout_tools/top/SNN_signed/SNN_signed.gds`: bias generator + `analog/snn/snn_analog_signed.sch`).
Sources: `snn_top.v`, `digital/regs.v`, `SNN_signed.gds` (pin labels),
`SNN_signed_lvs_ref.spice`.

## 1. Chip pins (external)

| Pin | Dir | Domain | Width | Function | Connects to |
|---|---|---|---|---|---|
| `clk` | in | digital | 1 | system clock, **1 MHz** (LibreLane `CLOCK_PERIOD` 1000 ns). With the reset pulse timing (period 200, width 10 clk cycles) the inputs spike at the network's **5 kHz** operating rate, 10 µs wide | digital: `regs`, `pulse_gen` |
| `rst` | in | digital | 1 | synchronous reset, active high: pulse generator, pulse timing, trim code, `cal`, and input enables (not weights or signs) | digital: `regs`, `pulse_gen` |
| `data[3:0]` | in | digital | 4 | value to write | digital: `regs` |
| `addr[3:0]` | in | digital | 4 | register address, written every clock; `4'hF` = idle (no `wren` pin). 0–7 magnitudes (synapse k, see §3), 8–9 signs, 10–11 pulse period, 12 pulse width, 13 trim code, 14 `cal` and input enables (below) | digital: `regs` |
| `out[4:0]` | out | analog → pin | 5 | spikes `{output, hidden[1:0], input[1:0]}`, full-swing 0 … VDD, ≈ 9–13 µs pulses | analog `spike[4:0]` |
| `Imon` | out (current) | analog | 1 | bias current monitor: held at 1.65 V, it sinks a copy of the bias current; used only to trim (§5), otherwise may be left open | analog `Imon` |
| `VT` | in (voltage) | analog | 1 | neuron firing threshold, **1.66 V** (high-impedance gate input) | analog `VT` |
| `VDDA` | supply | analog | 1 | 3.3 V | analog `VDD` |
| `VSSA` | ground | analog | 1 | 0 V, analog ground | analog `VSS` |
| `VDDD` | supply | digital | 1 | 3.3 V, separate from `VDDA` so digital switching noise stays off the analog supply | digital VDD |
| `VSSD` | ground | digital | 1 | 0 V, digital ground, separate from `VSSA` for the same reason | digital VSS |

Total: 15 digital signal pins (`clk`, `rst`, 4 + 4 inputs, 5 outputs) + `Imon` + `VT` + 4 supplies (`VDDA`, `VSSA`, `VDDD`, `VSSD`) = **21 pads**, one under the limit of 22.

**Pad slots and block ports.** The Chipathon integrates the block (team E01, slot A) into a
shared pad frame. The block is 1110 × 1110 µm, with its pins on the west (left) and north (top)
edges in `info.yaml` order; the organizers' DEF `librelane/snn_top/E01_A_librelane.def` fixes every
pin rectangle (Metal2), and `signoff/check_slot.py` checks the GDS against it. The block's ports
differ from the pad names in two ways:

- an `out[i]` pad is a bidirectional cell used as an output: the spike drives `out_OUT[i]`, and the
  pad's input side `out_IN[i]` is unused;
- every input and `out` pad has pad-control ports `<pin>_<CTRL>`, tied to constants in
  `snn_top.v`: `clk`, `rst`, `data`, `addr` get `_PU = _PD = 0` (no pulls); `out` gets
  `_OE = 1`, `_IE = 0`, `_CS = _SL = _PU = _PD = 0`, `_PDRV1/0 = 00` (4 mA).

| Edge | Pins, in order |
|---|---|
| west, bottom to top | `VDDD`, `VSSD`, `clk`, `rst`, `data[0:3]`, `addr[0:2]` |
| north, left to right | `addr[3]`, `out[0:4]`, `VDDA`, `VSSA`, `Imon`, `VT` |

**Input enables and `cal` (register 14).** The two input pulse channels are switched on and off by
register 14: write `data = 4'b0 c b1 b0` to `addr = 14`, where bit i enables channel i (`0011` both,
`0001` input 0 only, `0000` off) and `c` is `cal` (1 only while trimming, §5; `data[3]` is
ignored). `rst` clears it to `000`.
`pulse_gen` samples the enables only at period boundaries (every 200 µs by default), so a 3 µs register
write takes effect at the next one.
Below, "`in`" means the two enable bits.

**Trim code (register 13).** The analog biases are made inside `SNN_signed` from an on-chip
reference; the code scales its current by (14 + code) / 23, nominal at 9 (the `rst` value).
Details: [`analog/bias/`](analog/bias/README.md).

**Pulse width (register 12)** is 4 bits: 1–15 clk cycles (10 µs at 1 MHz by default), 0 = no
pulses. The pulse period (registers 10, 11) is 8 bits in steps of 4 clk cycles: 4–1020 cycles,
0 = 1024; the reset value 50 gives 200 µs at 1 MHz.

## 2. Internal top-level nets (digital ↔ analog macro)

| Net | Width | From → To | Notes |
|---|---|---|---|
| `w[31:0]` | 32 | `snn_digital.w` → `SNN_signed.w[31:0]` | magnitude of synapse k = `w[4k+3:4k]` (0–15), static while running |
| `s[7:0]` | 8 | `snn_digital.s` → `SNN_signed.s[7:0]` | sign of synapse k (1 = inhibitory), static while running |
| `pulse[1:0]` | 2 | `snn_digital.pulse` → `SNN_signed.pulse[1:0]` | input spike trains, gate the input-layer DAC enables |
| `trim[3:0]` | 4 | `snn_digital.trim` → `SNN_signed.trim[3:0]` | bias trim code (register 13), static while running |
| `cal` | 1 | `snn_digital.cal` → `SNN_signed.cal` | 1 while trimming: code changes are glitch-free; 0 otherwise |
| `spike[4:0]` | 5 | `SNN_signed.spike[4:0]` → `out_OUT[4:0]` → pads `out[4:0]` | no logic in between (`snn_top.v`) |

## 3. Analog macro `SNN_signed` pins (850.1 × 632.3 µm, all on the bottom edge, Metal2)

The LibreLane wrapper `snn_analog` (`librelane/macros/snn_analog/`) adds two Metal5 supply bands
along the bottom edge (`VSS` at y = 0.5–2.5 µm, `VDD` at 3.2–5.2 µm) and is 854.1 × 650.3 µm.
Positions below are from its LEF (x from the wrapper's left edge, 1.6 µm pitch within a group).
In the chip the macro is flipped (`FS`), so this edge faces the logic at the top.

| Pin(s) | x (µm) |
|---|---|
| `trim[3]` … `trim[0]` | 45.5 … 50.3 |
| `cal` | 51.9 |
| `w[27:24]`, `w[19:16]`, `w[11:8]` | 56.5 … 61.3, 62.9 … 67.7, 69.3 … 74.1 (MSB first) |
| `s[6]`, `s[4]`, `s[2]` | 75.7, 77.3, 78.9 |
| `w[31:28]`, `w[23:20]`, `w[15:12]` | 305.4 … 310.2, 311.8 … 316.6, 318.2 … 323.0 (MSB first) |
| `s[7]`, `s[5]`, `s[3]` | 324.6, 326.2, 327.8 |
| `w[7:0]` | 489.5 … 500.7 (MSB first) |
| `s[1]`, `s[0]` | 502.3, 503.9 |
| `pulse[1]`, `pulse[0]` | 505.5, 507.1 |
| `Imon` | 626.3 |
| `VT` | 782.1 |
| `spike[4]` … `spike[0]` | 845.1 … 851.5 |

Synapse map (as in the macro's netlist):

| k | Magnitude | Sign | Synapse | DAC in the layout |
|---|---|---|---|---|
| 0, 1 | `w[3:0]`, `w[7:4]` | `s[0]`, `s[1]` | `pulse[i]` → input neuron i (inhibitory = off: the input neurons have no inhibitory DPI) | xdac0_0, xdac1_0 |
| 2 … 5 | `w[23:8]` | `s[5:2]` | input i → hidden j (k = 2 + 2j + i) | xdac2_0 … xdac3_1 |
| 6, 7 | `w[31:24]` | `s[7:6]` | hidden j → output (k = 6 + j) | xdac4_0, xdac4_1 |

## 4. Supplies and domains

- Analog macro: 3.3 V devices only (`nfet_03v3`, `pfet_03v3`) on `VDDA` / `VSSA`.
  The bias generator draws ≈ 1.29 µA (plus ≈ 0.1 µA into `Imon` while it is measured); the five
  neurons ≈ 0.3–0.5 µW each.
- Digital (`librelane/snn_top/config.json`): cell library `gf180mcu_fd_sc_mcu7t5v0` on `VDDD` / `VSSD`,
  signed off at the 3.3 V corners (`tt_025C_3v30`, `ss_125C_3v00`, `ff_n40C_3v60`), so the digital
  outputs `w`, `s`, `pulse` swing 0–3.3 V like the macro's inputs, and no level shifters are needed.
- The two grounds are separate nets and pads, so digital switching current does not flow in the
  analog ground. They share the p-substrate; the macro's `ISOSUB` marker (GDS 23/5, extraction / LVS
  only) keeps them separate nets in chip-level extraction (main README, *Supplies*).

## 5. Power-up and operating procedure

The weight and sign registers (addresses 0–9) have **no reset**: they power up in an arbitrary
state, and `rst` does not change them. `rst` resets only the pulse timing (200 / 10), the trim
code (9), `cal` (0), the input enables (`in = 00`) and the pulse generator. An arbitrary weight set is harmless while `in = 00`: no input pulses means no DAC is ever
enabled, so nothing fires (scenario 1, all weights at maximum with `in = 00`, passes in every
simulation, RTL to post-layout). Procedure:

1. Power up with `addr = 4'hF`. The register file writes on every clock edge while `addr` is not
   `4'hF` (there is no write-enable pin), so the board must hold `addr` at `4'hF` from power-on
   (pull-ups), or registers are overwritten continuously.
2. Run `clk` at 1 MHz and pulse `rst` for at least one clock: pulse timing 200 / 10 (10 µs pulses at
   5 kHz), trim code 9, inputs off (`in = 00`), no pulses pending. Until this reset the input
   enable register is in an arbitrary state, so apply it right after power-up.
3. Optional, once per chip: trim the biases. Hold `Imon` at 1.65 V, write `cal = 1` (register 14,
   `data = 4'b0100`), step register 13 until `Imon` is closest to 102.7 nA (2.7 % above the
   100 nA target by design), then write `cal = 0`. `rst` restores code 9, so rewrite the code after
   a reset.
4. Write all 10 weight / sign registers (addresses 0–9).
5. Then write the input enables (register 14, keeping `cal = 0`).

Between test cases, write `in = 00` (register 14) and wait at least 8 ms: the neurons have no
membrane reset, and the leak needs about 8 ms to empty any membrane. A mid-run `rst` keeps the
weights (no reload needed) and also stops the input pulses (it clears `in`), but it does not empty
the membranes: the 8 ms wait still applies.
