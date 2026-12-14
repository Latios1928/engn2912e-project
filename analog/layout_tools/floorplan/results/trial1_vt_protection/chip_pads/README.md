# trial1: the chip with Martin's macro, and the all-pads simulation

Everything here is ready to use; nothing needs to be rebuilt. This is now the chip's top: the
chip with Martin's macro replaces the earlier published chip (commit `de4b868` and before), and
is published like any chip build (as `librelane/snn_top/run.sh` does), so the usual paths hold it:

| Path | Contents |
|---|---|
| `gds/snn_top.gds` | the chip with Martin's macro |
| `librelane/snn_top/results/` | its `snn_top.gds`, `snn_top.nl.v`, `snn_top.pnl.v`, `sdf/` (3 corners), `metrics.json`, `metrics.csv`, `snn_top.png` |
| `verilog/gl/snn_top.v` | its powered netlist (for chip LVS) |
| `librelane/macros/snn_analog/` | Martin's macro: `snn_analog.gds`, `.lef`, `_lvs_ref.spice` (so `config.json` builds this chip unchanged) |
| `analog/layout_tools/top/SNN_signed/` | `SNN_signed.gds`, `SNN_signed_lvs_ref.spice`, and `pex/` (its extraction), so `make run PEX=1` uses Martin's macro |

Not updated yet, so do not use:
- `gds/snn_top_filled.gds`: metal fill of an older chip (from before `de4b868`); fill has to be
  redone for this chip.
- The other files in `analog/layout_tools/top/SNN_signed/` (`route.json`, `placement.json`,
  `signoff.json`, ...): they describe the earlier macro. `chip_lvs.py`'s first check reads that
  `signoff.json` (the earlier macro's DRC/LVS of 2026-11-29); Martin's macro's own checks are in `../README.md`. Martin's macro comes from his
  floorplan tool (`../../README.md`); rerunning `top.py` or `top_pex.sh` there would mix the two.
- Gate-level timing simulation (`librelane/snn_top/gls`, `make timing`) was not rerun with this
  build's SDF. Martin ran it on his own build of the trial chip (`../gls_timing.txt`: PASS, 22
  checks, in 3 corners and zero delay), and this build's static timing passes in all 9 corners
  (`metrics.json`).

## Run the all-pads simulation (scenarios 5–8)

In the container, from the repo root:

```sh
cd librelane/snn_top/gls_ms
make run PADS=all PEX=1 SETTLE=500 RUN=1500 SCEN_FIRST=5 SCEN_LAST=8 JOBS=4 \
  MACRO_SIM=../../../analog/layout_tools/floorplan/results/trial1_vt_protection/chip_pads/macro_pex_trial1.spice \
  OUT=gls_ms_trial1_allpads_b2
```

- `MACRO_SIM` hands the simulation Martin's macro as it is laid out (`macro_pex_trial1.spice`,
  below), so nothing is extracted or converted. Keep it: without it, `make` reuses any
  `macro_pex.spice` already in that folder, which may be the published macro from an earlier run.
- `OUT` names the outputs (`gls_ms_trial1_allpads_b2.log`, `_s5.log` … `_s8.log`, `.raw`), so
  they do not overwrite other runs in that folder.
- It takes about 3–4 hours with 4 simulations at once on 16 cores (each uses about 3 cores).
  With fewer cores, use `JOBS=2`; it takes longer but each simulation gets the cores it needs.
  Keep the machine awake: sleep pauses the run.
- The make target builds the padded testbenches itself (`mixed/pads/pad_tb.py`,
  `mixed/pads/pad_tb_v.py`; see `mixed/pads/README.md`).

The results of all 8 scenarios on this chip are added here when the runs finish. The result is in `gls_ms_trial1_allpads_b2.log`: one line per scenario, then a verdict, e.g.

```
snn_ms_tb: PASS scenario 5: fired 00011
...
snn_ms_tb: PASS, all scenarios
```

Expected: 5 → `00011`, 6 → `00000`, 7 → `01111`, 8 → `11111`. Scenarios 1–4 are run separately
(Ema); their expected results are 1 → `00000`, 2 → `00001`, 3 → `11010`, 4 → `01010`.

What the run includes: the gate-level netlist (zero delay) in Icarus; in ngspice, Martin's macro
with its extracted wiring capacitance and the `VT` ESD cell, and every signal pin through its
Chipathon pad cell: `clk`, `rst`, `data`, `addr` (input pads, `in_c`), `out[4:0]` (output pads,
`bi_t`, 15 pF on each pin), `Imon` and `VT` (analog pads, `asig_5p0`).

## Files

| File | |
|---|---|
| `macro_pex_trial1.spice` | Martin's macro for the simulation: transistors and wiring capacitance extracted from his pushed GDS (`../snn_analog.gds.gz`), with the `VT` ESD cell |
| `snn_top_trial1.gds.gz` | the whole chip with Martin's macro (LibreLane, same config as the published chip) |
| `config_trial1.json` | that LibreLane config: `librelane/snn_top/config.json` with the macro files swapped |
| `snn_analog.lef`, `snn_analog_lvs_ref.spice` | the macro's views for LibreLane and LVS (made with `../../make_macro.py`) |
| `metrics.json` | LibreLane's signoff numbers of the chip |
| `chip_lvs.txt`, `lvs.rpt` | full-chip LVS (`librelane/snn_top/chip_lvs.py`) |
| `antenna.txt` | PDK antenna check (`signoff/check_antenna.py`) |

## Checks of the chip

| | This chip (Martin's macro) | Earlier chip |
|---|---|---|
| Macro | 854 × 650 µm | 860 × 837 µm |
| Routing DRC, Magic DRC | 0, 0 | 0, 0 |
| Full-chip LVS | match (9 of 9 checks) | match |
| PDK antenna violations | 0 | 15 |
| Setup / hold slack | 792 ns / 0.43 ns | 791 ns / 0.41 ns |
| `VT` ESD cell | yes | no |

The full-chip LVS ran with Martin's two changes to `chip_lvs.py` (cell names in braces, and
resistor markers over poly skipped), which are in this branch.

## How the files were made

1. The `SNN_signed` cell of Martin's `snn_analog.gds.gz`, extracted with
   `analog/layout_tools/top_pex.sh` (C only), with the n-well resistor bodies taken from the GDS
   (NWELL under RES_MK, not over poly). On the published macro this gives the router's 15 bodies
   exactly.
2. Cleaned up as `analog/testbenches/snn/run_snn_signed.py` does for the published macro, after
   `../../sim.py`'s rename of the membrane nets, then `mixed/pex_macro.py`. Magic labelled only
   three of the five membrane nets after their neurons, so `VMEM_2` and `VMEM_4` are not saved;
   this affects only plots, not the verdicts.
3. `../../make_macro.py trial1_vt_protection` on that cell, with an LVS reference that puts the
   ESD cell between the `VT` pin and the neurons; the wrapper GDS it writes is identical (XOR) to
   `../snn_analog.gds.gz`.
4. LibreLane with `config_trial1.json`, then `chip_lvs.py` and `check_antenna.py`.
