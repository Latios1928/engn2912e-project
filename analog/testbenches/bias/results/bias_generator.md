# bias_generator: on-chip bias generator with steered-mirror trim

Written by hand, not by a runner: ngspice on `analog/bias/biasgen.spice` (how to run:
[`analog/bias/`](../../../bias/README.md)). Pins: `VDD VSS trim[3:0] cal Imon`, then the 11 biases
in the bias cell's order (that cell alone: [`bias_cell.md`](bias_cell.md)). How the chip is trimmed:
[PINLIST.md](../../../../PINLIST.md) §5.

![bias_generator](../../../bias/bias_generator.png)

## How it works

1. **Reference (`bias_master`).** A subthreshold beta multiplier: M1 (8 units) and M2 (64 units, K = 8) are nFETs in weak inversion, and M3 = M4 (4 units) are a pFET mirror. All units are 1/6 µm.
   - The loop settles where the voltage across R is n·UT·ln(K), so I0 = n·UT·ln(K)/R = 200 nA.
   - R is an n-well resistor, 2 µm wide and 585 µm long (292.7 squares). Its +2900 ppm/K nearly cancels UT's +3300 ppm/K, so I0 is flat with temperature.
   - Start-up: MS1 (ten 0.5/45.45 µm pFETs in series, the W/L of the earlier four 0.22/50 µm, always on; the models stop at L = 50 µm) pulls X up while the loop is off, and MS3 pulls Vgp down. Once the loop runs, MS2 holds X at VSS.
   - MREF (4 of M1's 8 units) sinks **Iref = 100 nA**, the patent's "reference current source".
2. **Trim (`trim_steer`), after Apple's patent US 10,938,380 B1 (Fayazi et al., 2021), Fig. 2.**
   - **M0**: a diode-connected pFET (23 units) carries Iref. **R0** (n-well, 75 squares, about 100 kΩ) joins M0's gate to the current-source gate line `Vgs`. With the 10×10 µm gate cap `MCG`, it filters M0's noise (patent claim 4).
   - **Current sources**: `MB` (14 units) always feeds the bias node, through an always-on switch `SB`, so it has the same drop as the others. M1–M4 (1, 2, 4, 8 units) each feed a complementary switch pair: **S_k** to the bias node when `trim[k]` = 1, **S_kX** to the auxiliary node when `trim[k]` = 0. Inverters make the `tb_k` gates.
   - Every source stays on, so a code change only moves current between the two nodes, and the gate line `Vgs` hardly moves. That is the patent's point.
   - **Ibias = (14 + code) × Iref / 23**, so 100 nA at code 9, 60.9 nA at code 0 and 126.1 nA at code 15, in exact steps of 4.35 nA.
   - **Aux path (M_Aux plus the analog control, patent claims 5–6).** M_Aux is an nFET the size of `bias_cell`'s MN0. While `cal` = 1, MCAL ties its gate to its drain: it is a diode, so the aux node sits at the same voltage as the bias node, and a source sees no change in drain voltage when it is steered. When `cal` goes to 0, MCAL opens and the pull-down MDIS (0.5/45.45 µm, the W/L of the earlier 0.22/20 µm) discharges the gate cap MCAUX and the aux current goes to zero. With full gate drive MDIS is not weak: in simulation (2026-11-21, gear integration) vaux falls within about 1 µs and Ibias does not move.
   - Switches are nFETs (1/0.5 µm): the bias node sits at about 0.6 V, too low for a pFET switch to turn on.
3. **Distribution.** The bias cell (`analog/neuron/bias.sch`, [`bias_cell.md`](bias_cell.md)) turns Ibias into the 11 bias voltages.
4. **Imon (`MMON`).** An nFET 10/8 µm, the same as `bias_cell`'s MN0, with its gate on the bias node. It sinks a copy of the *trimmed* Ibias from the Imon pad.

![trim_steer](../../../bias/trim_steer.png)

## Results (tt, 27 °C, code 9, `cal` = 0 unless stated)

Simulated in ngspice on `biasgen.spice`, where every unit is its own device, so the Monte Carlo is meaningful.

1. **Nominal.** Ibias = 100.00 nA. Every bias equals its value from an ideal 100 nA source to 0.01 mV: Vb 0.616, Vlk 0.425, VKdn 0.588, VIp 0.573, Vamp_bias 0.535, VK 1.220, VNA 1.930, VKup 2.350, Vthr 2.909, VT_dpi 2.900, VT_inh 2.790 V.
2. **Trim law.** Ibias is within 0.01 % of (14 + code) × 4.348 nA at every code, monotonic and linear (Vb 0.592 V at code 0 to 0.628 V at code 15).
3. **Process and temperature, after trim.** Untrimmed Ibias is 79–81 nA at ss and 125–129 nA at ff. The code whose Imon is closest to 102.7 nA (PINLIST.md §5) is 14–15 at ss, 4 at ff, and 9–10 elsewhere. That puts Ibias within −1.9 % / +2.1 % at all 5 corners × 0 / 27 / 85 °C.
   - A chip trimmed once at 27 °C stays within −3.3 % / +1.0 % from 0 to 85 °C.
4. **Supply.** Ibias 98.2 nA at 2.97 V and 102.7 nA at 3.63 V (±10 %).
5. **Start-up.** Supply ramps of 10 ns, 1 µs, 100 µs and 10 ms, all nodes from 0 V, 5 corners × 0 / 27 / 85 °C: 60 / 60 settle within 1 %.
6. **Mismatch** (200 samples). Untrimmed Ibias σ = 3.9 %, mostly the reference. Imon tracks Ibias with σ = 1.8 % (MMON vs MN0), which with the ±2.2 % code step leaves σ = 2.2 % after trimming.
7. **The patent's effect** (`--glitch`: code 7 → 8, every bit flips, at 50 µs):
   - With `cal` = 1 the source gate line `Vgs` moves 0.1 mV; with `cal` = 0 it moves 5.1 mV, 50× more.
   - At `bias_cell`'s output the difference is small: Vb moves transiently by up to 3.9 mV (`cal` = 1) or 2.5 mV (`cal` = 0) before settling, mostly from the switches' charge injection.
   - When `cal` then goes 1 → 0, the aux current fades from 30 nA to 5 pA and Vb moves by at most 1.2 mV.
8. **Schematic = simulated circuit.** `bias_generator.sch`, netlisted by xschem, was checked against `biasgen.spice` at 5 points: Ibias agrees to 0.001 %, every bias to 0.02 mV.

## Notes

1. **The patent's staggering circuit (Fig. 4) is not built.** It switches one bit per clock. Here the register writes all 4 bits at once, and with `cal` = 1 the gate line moves only 0.1 mV anyway.
2. **Mismatch of the bias cell itself** (its σ for Vthr, VT_dpi, Vamp_bias is about 23–25 mV here) is overstated in simulation: `bias_cell_lvs_ref.spice` uses `m=` for parallel copies, which the PDK's mismatch model ignores.
