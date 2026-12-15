# mixed/

RTL mixed-signal simulation: `../snn_top.v` and `../digital/` run as Verilog in Icarus, and the
analog macro `SNN_signed` runs in ngspice. [SpiceBind](https://themperek.github.io/spicebind)
couples them through the black box `../analog/snn/snn_analog.v`.

The SPICE side is the macro in one of two forms:

- **pre-layout** (default): its LVS reference netlist
  (`analog/layout_tools/top/SNN_signed/SNN_signed_lvs_ref.spice`: drawn device sizes, no
  parasitics). `macro_sim.py` makes a simulation copy: the MIM cap gets its simulation model
  name, and the layout's dummy FETs (all four terminals on one net, about 80 % of the macro's
  FETs) are dropped: they carry no current and add no capacitance;
- **post-layout** (`PEX=1`): its extraction from `SNN_signed.gds`
  (`top/SNN_signed/pex/SNN_signed_pex_sim.spice`, written by
  `analog/testbenches/snn/run_snn_signed.py --pex`). `pex_macro.py` gives it the LVS reference's
  pin order.

`snn_ms_tb.spice` sets `VT` = 1.66 V and VDD = 3.3 V, and holds `Imon` at 1.65 V. The testbench
writes the bias trim code through the register interface (`TRIM`, default 9).

## Running

From this folder, in the container:

```bash
make run                              # scenarios 1-8, pre-layout macro, in parallel
make run PEX=1                        # scenarios 1-8, post-layout macro
make run SCEN_FIRST=3 SCEN_LAST=3     # one scenario
make run JOBS=4                       # at most 4 simulations at a time (default 8)
make run TRIM=12                      # another bias trim code (default 9)
make run SETTLE=2000 RUN=1500         # shorter windows (us)
make regs                             # ../digital/tb_snn_digital.v
make vcd                              # .raw -> .vcd
make clean
```

The Makefile only builds the macro netlist; `snn_ms_run.py` does the run. Every scenario is its
own simulation, started from the DC operating point, so none inherits charge from the one
before, and up to `JOBS` run at once. With `OUT` = `snn_ms_tb[_pex][__trim<TRIM>]`:
`OUT.log` holds every scenario's testbench lines and one verdict (the first line records the
settings), and per scenario N `OUT_sN.log` (full output), `OUT_sN.raw` (analog, supply and
`Imon` currents included; `.vcd` after `make vcd`), and `OUT_sN_digital.vcd`. `make run` fails
unless every scenario passes. Plots: `python3 ../tools/snn_waves.py OUT_s*.raw -o <prefix>`
draws the scenarios one after the other, and one plot per scenario.
`../librelane/snn_top/gls_ms` runs the same testbench and runner on the gate-level netlist.

The scenarios are listed at the top of `snn_ms_tb.v`. Each one loads the weights and signs
through the register interface, waits `SETTLE` µs with the inputs off, then enables the inputs
for `RUN` µs. First-spike times include up to 200 µs of waiting for the next `pulse_gen` period,
and shift by tens of µs with pulse phase: which neurons fire is reliable, exact times are not.

## Results

The table below is of the earlier macro arrangement; for the published chip see [results/](results/README.md).

tt, 27 °C, trim code 9, `SETTLE` 4 ms, `RUN` 3 ms. All 8 scenarios pass with both macros.
First spike after the inputs are enabled, in µs (`{out, hid1, hid0, in1, in0}` = fired):

| # | Fired | Pre-layout macro | Post-layout macro |
|---|---|---|---|
| 1 | `00000` | none | none |
| 2 | `00001` | in0 488 | in0 448 |
| 3 | `11010` | in1 477 → hid1 720 → out 946 | in1 447 → hid1 639 → out 818 |
| 4 | `01010` | in1 478 → hid1 718 | in1 447 → hid1 639 |
| 5 | `00011` | in0, in1 415 | in0, in1 401 |
| 6 | `00000` | none | none |
| 7 | `01111` | in0, in1 415 → hid0, hid1 616 | in0, in1 403 → hid0 573, hid1 575 |
| 8 | `11111` | in0, in1 414 → hid0, hid1 615 → out 834 | in0, in1 410 → hid0 584, hid1 588 → out 761 |

The post-layout macro fires earlier, by up to 128 µs (the output in scenario 3). The gate-level
runs in `../librelane/snn_top/gls_ms` give the same times to within 1 µs.

## Pitfalls

- **ngspice crashes at start with a bus error and no output.** In this container uid 1000 has no
  `/etc/passwd` entry, and `ngSpice_Init` dereferences `getpwuid()` unchecked. `snn_ms_run.py`
  preloads `no_passwd_shim.so`.
- **Verilog-driven nets** must be `external` sources named `V<net>` in the netlist
  (`Vw[5] w[5] 0 0 external`). Outputs are plain nodes.
- **Parameter names.** A `.param` named like a net (e.g. `VT`) makes ngspice rename that net.
  Testbench parameters start with `p_`.
- **`.tran` stop time.** The Verilog `$finish` ends the run, but ngspice reserves memory for
  tstop/step points, so a huge bound segfaults in `OUTpData` at random times. It is set to 65 ms
  (the eight scenarios need about 58 ms); raise it only for longer runs.
- **Time step.** Keep 0.1–0.5 µs. At 0.02 µs SpiceBind came out 4–5 % early while pure ngspice
  did not move.
