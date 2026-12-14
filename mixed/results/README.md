# Simulation results of the final chip (report Results section)

Chip: `gds/snn_top.gds` (final analog macro, see
`analog/layout_tools/floorplan/results/trial1_vt_protection/chip_pads/`). All runs are
gate-level mixed-signal (Icarus + SpiceBind + ngspice), post-layout macro (`PEX=1`), typical
corner, 27 C, trim 9, VT = 1.66 V. Waveforms (`.raw`, `.vcd`) are not in git (1.3 GB); the
scripts below regenerate everything from them.

## 1. All 17 pins through the GF180 pad cells: 8/8 PASS

`make run PEX=1 PADS=all` (SETTLE=500, RUN=1500), one scenario per run; scenarios 1-4 on the
laptop, 5-8 on Oscar. Verdict and first-spike lines in `logs_final_macro_allpads/`.

| # | expected | fired | first spikes (us after the inputs are enabled) |
|---|---|---|---|
| 1 | 00000 | 00000 | - |
| 2 | 00001 | 00001 | in0 336 |
| 3 | 11010 | 11010 | in1 330, hid1 509, out 683 |
| 4 | 01010 | 01010 | in1 328, hid1 507 |
| 5 | 00011 | 00011 | in1 296, in0 297 |
| 6 | 00000 | 00000 | - |
| 7 | 01111 | 01111 | in1 299, in0 300, hid1 453, hid0 454 |
| 8 | 11111 | 11111 | in1 300, in0 302, hid0/hid1 455, out 568 |

## 2. Network behaviour and power: 8/8 PASS

`make run PEX=1 SETTLE=4000 RUN=3000 TB=../../../mixed/snn_ms_tb_tmax10n.spice`, one
scenario per run (Oscar). Tables: `network_power.md` / `.tex`, made by
`python3 mixed/results_tables.py <dir with the runs> -o <prefix> --run-dir librelane/snn_top/runs/trial1`.
Logs: `logs_final_macro_nopads_10n/`.

- Spike counts in the 3 ms run window per neuron, first spikes: see `network_power.md`.
- Analog macro (from SPICE i(Vdd)): 4.16 uW with no neuron firing, up to 8.97 uW with all five
  firing (average 6.31 uW over the 8 run windows).
- Digital (OpenSTA `report_power` on the routed layout, nominal SPEF, each run's own VCD,
  1404 pins annotated): 58.7 uW in every scenario (internal 46.5, switching 11.9, leakage
  0.35). The 1 MHz clock dominates, so the scenario hardly matters.
- Output pads (from the all-pads runs, scenarios 1-4, pad supplies DVDD + VDD): 2.1 uW idle,
  2.0-2.3 nJ per output spike; about 3/4 is crowbar current in the pad's input stage while the
  slow (~30 us) spike edge sits near its threshold.

`results_inhibition.png` (`mixed/results_fig.py`): scenario 7 vs 8, the -15 synapse
from hidden 0 silences the output.

## 3. Effect of the pads, scenario 3 (first macro vs final macro)

`pads_s3_*.png`, `pads_s3_table.md` (`mixed/pads/compare_s3.py`). No-pad runs use the 10 ns
maximum step; the pad runs get fine steps anyway from the clock edges in SPICE.

| first spike (us) | in1 | hid1 | out |
|---|---|---|---|
| first macro, no pads | 327 | 512 | 681 |
| first macro, all pads | 324 | 506 | 671 |
| final macro, no pads | 329 | 510 | 689 |
| final macro, all pads | 330 | 508 | 683 |

The pads make the spikes 1-4 % wider at the macro pin (output pad input load), so the next
layer gets more charge and fires slightly earlier: up to 6 us on the final macro, 3-10 us on the
first. At the package pin the spike is a 3.3 V square of ~21 us (input neurons) / ~17 us
(output). The "min" widths in the pad rows of `pads_s3_table.md` that are far below the rest
are the last spike cut off at the end of the run.

## Time step note

With the default `.tran 0.1u 65m 0 0.1u` (`mixed/snn_ms_tb.spice`) the no-pad spikes come ~6 %
late (e.g. output 713 vs 681-685 us); 10 ns and 2 ns maximum steps agree within 1 %. Pass/fail
does not change. `mixed/snn_ms_tb_tmax10n.spice` is the same bench with the 10 ns step.
