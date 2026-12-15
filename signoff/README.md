# snn_top: chip signoff

Architecture of the chip: [main README](../README.md#architecture).

This page summarizes the signoff state of the full chip, as published on this branch, and how to re-run every check.

| | |
|---|---|
| Layout | [`gds/snn_top.gds`](../gds/snn_top.gds) (1110 × 1110 µm, the Chipathon slot; top cell `snn_top`) |
| Gate-level netlist | [`verilog/gl/snn_top.v`](../verilog/gl/snn_top.v) |
| Pins, supplies, power-up, and test procedure | [`PINLIST.md`](../PINLIST.md) |
| LibreLane run | key outputs in [`librelane/snn_top/results/`](../librelane/snn_top/results) (copied by `run.sh`); build notes in [`librelane/`](../librelane/README.md) |
| Collected results | [`signoff/results/`](results) (re-run with [`run_checks.sh`](run_checks.sh)) |

## Status at a glance

| Check | Result | Details |
|---|---|---|
| DRC, Magic (full deck) | ✅ 0 errors | [metrics](results/metrics.txt) |
| DRC, PDK KLayout deck (FEOL, BEOL, off-grid, connectivity, dummy: 648 rules) | ✅ 0 violations on this GDS; run by hand, not part of `run_checks.sh` | |
| Routing DRC | ✅ 0 errors | [metrics](results/metrics.txt) |
| Antenna, PDK KLayout deck (the organizers run it on the integrated layout) | ✅ no violations | [antenna](results/antenna.txt) |
| Antenna (LibreLane, macro black-boxed), power grid, max slew / cap / fanout | ✅ 0 violations | [metrics](results/metrics.txt) |
| Static timing, 9 corners (ss / tt / ff × min / nom / max RC), 1 MHz | ✅ no setup or hold violations | [metrics](results/metrics.txt) |
| Full-chip LVS, down to transistors | ✅ match, VSSA and VSSD kept separate | [chip_lvs](results/chip_lvs.txt) |
| Gate-level timing simulation with SDF (zero-delay, ss, tt, ff) | ✅ PASS, 22 checks each | [gls_timing](results/gls_timing.txt) |
| Mixed-signal gate-level simulation, **post-layout** analog macro, scenarios 1–8 | ✅ PASS, all 8 | [gls_ms_pex](results/gls_ms_pex.txt) |
| Mixed-signal gate-level simulation, schematic analog macro, scenarios 1–8 | ✅ PASS, all 8 | [gls_ms](results/gls_ms.txt) |
| Chipathon slot rules: pin list, PR boundary, pin names and positions against the organizers' DEF | ✅ 4 / 4 | [slot](results/slot.txt) |

The same eight scenarios also pass with every I/O going through its pad cell, and with a 10 ns maximum SPICE time step, which was used for the power figures: see [`mixed/results/`](../mixed/results/README.md).

What is still open before tape-out is in the [main README's TODO list](../README.md#todo).

## Physical verification

- **DRC.** Magic DRC and routing DRC are clean. The project GDS has no fill: the organizers add it at chip level, so density rules are theirs to close. The flow / glayout cell GDS and `SNN_signed.gds` use a
  0.005 µm database unit; the macro GDS LibreLane uses (`librelane/macros/snn_analog`) and the chip GDS use 0.001 µm.
- **LVS.** LibreLane's own LVS treats the analog macro as a black box, so it only checks the digital part. [`librelane/snn_top/chip_lvs.py`](../librelane/snn_top/chip_lvs.py) runs the full check:
  - it extracts the whole chip with Magic, down to every transistor of the macro;
  - it compares that with netgen against the gate-level netlist plus the macro's transistor-level reference;
  - result: *Circuits match uniquely* (3034 nFETs, 1766 pFETs, 18 MIM capacitors, 15 n-well resistor bars, and the ESD cell's poly resistor and 8 diodes in the macro), with the four supplies extracted as four separate nets.

  Two steps make Magic and netgen handle the bias generator's n-well resistors, as the cell and macro flows do. Magic's GDS import reads a resistor body as plain n-well, so the script paints Magic's `rnw` type over each body (n-well under the resistor marker) before extracting. The PDK's netgen setup makes resistor ends interchangeable only under its own device names, so the script adds that for `nwell`.

  It also checks that every step of the build chain is up to date:
  - the macro's own DRC/LVS signoff (this reads `top/SNN_signed/signoff.json`, which is from the earlier macro arrangement; for the published macro the full-chip LVS above is the check);
  - the macro GDS used in the chip equals `SNN_signed.gds`;
  - the published GDS and netlist equal the LibreLane run.

  The "8 known port errors" in [the summary](results/chip_lvs.txt) are the isolated p-wells of the `Isum` nodes in the DAC/DPI cells. Magic exports them as macro ports, and at the top level they connect to nothing. The script accepts only these and fails on any other port error.
- **Antenna.** LibreLane's check (0 violations) treats the analog macro as a black box, so it cannot see the macro's own routing. [`check_antenna.py`](check_antenna.py) runs the PDK's KLayout antenna deck on the full GDS, as the organizers do on the integrated layout: no violations.
- **Power grid, max slew, max cap, max fanout:** 0 violations.

## Timing

1 MHz clock (1000 ns period). The project SDC ([`snn_top.sdc`](../librelane/snn_top/snn_top.sdc)) leaves `Imon` and `VT` untimed, since they are analog.

| Corner | Worst setup slack (ns) | Worst hold slack (ns) |
|---|---|---|
| ss, 125 °C, 3.0 V | 791.67 | 2.17 |
| tt, 25 °C, 3.3 V | 795.68 | 0.95 |
| ff, −40 °C, 3.6 V | 797.40 | 0.43 |

These are the worst values over min/nom/max parasitics; all 9 corners are in [metrics](results/metrics.txt). Setup slack is large because the clock is slow by design: the network runs at 5 kHz spikes, and 200 cycles of a 1 MHz clock give that rate within the 8-bit period register.

## Functional verification

Every test runs on the **gate-level netlist from the layout** (`verilog/gl/snn_top.v`), not the RTL:

| Test | What it checks | Where |
|---|---|---|
| Gate-level timing | At the real 1 MHz clock: no pulses after reset until the input enables (register 14) are written, the pulse timing after reset and after reprogramming (period/width), that every weight and sign written arrives at the macro pins, and that a mid-run `rst` stops the pulses and keeps the weights. Run with zero delay and with the ss/tt/ff SDF back-annotated | [`gls/`](../librelane/snn_top/gls) `make timing`, [`tb_gls_timing.v`](../librelane/snn_top/gls/tb_gls_timing.v) |
| Mixed-signal gate-level | The netlist in Icarus Verilog and the analog macro in ngspice, coupled with SpiceBind. Eight network scenarios. Run once with the macro's **extracted layout parasitics** and once with its LVS netlist (schematic devices) | [`gls_ms/`](../librelane/snn_top/gls_ms) `make run PEX=1` / `make run`, testbench [`mixed/snn_ms_tb.v`](../mixed/snn_ms_tb.v) |

### Network scenarios (mixed-signal, post-layout macro)

Each scenario is its own simulation, started from the DC operating point, so none inherits charge from the one before (the network has no reset pin); the eight run in parallel. Each loads weights and signs through the chip's register interface, then waits 4 ms with `in = 00`. Next it enables the inputs for 3 ms (`in` is the input enable register, address 14) and checks which neurons fire. All synapses that are used have magnitude 15. tt, 27 °C, bias trim code 9 (on-chip 100 nA reference), `VT` = 1.66 V.

Spike counts are over the 3 ms run window; times are the first spike after `in` is applied, including up to 200 µs of waiting for the next `pulse_gen` period. Expected and observed patterns are `{output, hidden 1, hidden 0, input 1, input 0}`.

| # | Weights (others 0) | `in` | Expected | Observed (post-layout) | Spikes: count (first, µs), 10 ns step |
|---|---|---|---|---|---|
| 1 | all 8 synapses +15 | 00 | `00000` nothing | ✅ `00000` | none |
| 2 | k0, k1 +15 (pulse → input only) | 01 | `00001` input 0 only | ✅ `00001` | in0 44 (437) |
| 3 | path in1 → hid1 → out: k1, k5, k7 +15 | 11 | `11010` | ✅ `11010` | in1 45 (430) → hid1 37 (610) → out 34 (789) |
| 4 | as 3, but hid1 → out (k7) = 0 | 11 | `01010` | ✅ `01010` | in1 45 (430) → hid1 37 (610) |
| 5 | as 3, plus k0 +15 and **in0 → hid1 (k4) −15**: excitation and inhibition cancel at hid1 | 11 | `00011` | ✅ `00011` | in0 49 (399), in1 51 (398); hid1, out silent |
| 6 | **pulse 0 → in0 (k0) −15**: inputs have no inhibitory DPI, so the synapse is off | 01 | `00000` | ✅ `00000` | none |
| 7 | k0, k1, k2, k5, k7 +15, **hid0 → out (k6) −15**: a +15 / −15 tie at the output | 11 | `01111` output silent | ✅ `01111` | in0 50 (399), in1 52 (398), hid0 40 (554), hid1 41 (553); out silent |
| 8 | control for 7: k6 = 0 | 11 | `11111` all fire | ✅ `11111` | in0 49 (398), in1 51 (397), hid0 39 (553), hid1 40 (552), out 38 (683) |

The counts and times in the table are from runs with a 10 ns maximum SPICE step ([`mixed/results/network_power.md`](../mixed/results/network_power.md)). `run_checks.sh` uses the default 100 ns step, so its logs ([gls_ms_pex](results/gls_ms_pex.txt)) and the plots below show the same firing patterns with later first spikes and fewer of them (in scenario 3, input 1 fires 33 times instead of 45). Use the 10 ns figures for any rate or count.

The same eight scenarios also pass with the schematic macro ([gls_ms](results/gls_ms.txt)). Comparing the two macros at the default step, every neuron of the post-layout macro first fires at the same time or earlier, by up to 136 µs (the output in scenario 3), which fits the faster post-layout input firing listed under the known limitations in the [main README](../README.md#todo).

![Mixed-signal overview, schematic macro](img/gls_ms_overview.png)

Dashed lines mark the start of each run window, solid lines the start of the next simulation. Every check counts spikes inside the run window only.

The tie in scenario 7 is the tightest case: hidden 1 drives the output with +15 and hidden 0 holds it back with −15. Here the output stays silent:

![Scenario 7, schematic macro](img/gls_ms_scen7.png)

The other scenarios have the same per-scenario plots, showing membrane voltages and spikes, for both macro netlists: [`img/`](img). In the post-layout plots (`gls_ms_pex_*`) only the two input membranes are right: the extracted netlist does not name the hidden and output membranes as `tools/snn_waves.py` expects, so those traces are missing or flat. The spikes are correct.

Across mismatch, the analog-only testbench passes both scenarios 5 and 7 in 96 of 100 post-layout Monte Carlo chips of the published macro (scenario 5 alone: 100, scenario 7 alone: 96), with the on-chip reference at trim code 9. Each failure is one stray output spike in scenario 7 ([report](../analog/testbenches/snn/results/final_macro_corners/snn_signed_tb__pex__mc100_s57.md)).

## Re-running the checks

From the repository root, inside the IIC-OSIC-TOOLS container:

```bash
signoff/run_checks.sh             # full-chip LVS + gate-level timing + antenna deck + slot rules, about 6 min
signoff/run_checks.sh --spice     # also the post-layout mixed-signal run (8 scenarios in parallel)
signoff/run_checks.sh --collect   # only refresh signoff/results/ from the last outputs
```

The antenna deck alone (about a minute): `python3 signoff/check_antenna.py`. The slot rules alone (seconds): `python3 signoff/check_slot.py`, which checks the pin list, the PR
boundary, and the pin names and positions against the organizers' DEF,
`librelane/snn_top/E01_A_librelane.def`.

The script writes the verdict lines of each check, with the date and commit, to [`results/`](results) and a one-line-per-check summary to [`results/STATUS.txt`](results/STATUS.txt). It also redraws the plots in [`img/`](img) and exits non-zero if anything fails. To rebuild the chip itself after a design change, follow *Build and verification flow* in the [main README](../README.md#build-and-verification-flow).
