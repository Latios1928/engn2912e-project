# trial1_vt_protection: a smaller `SNN_signed`, for review

A proposal, not part of the chip. The published macro, schematics, and chip files are unchanged.

Two changes to the macro:

1. **Blocks rearranged by hand.** Same blocks, new positions and routing, plus Metal5 jumpers on
   `w[30]`, `w[26]`, `w[22]`, and `w[18]`. Arrangement: [`trial1_vt_protection.json`](../../arrangements/trial1_vt_protection.json).
2. **ESD protection on `VT`.** The Chipathon organizers' cell `io_secondary_5p0` (87.5 Ω, then diodes to
   `VDD` and `VSS`) sits between the `VT` pin and the neurons, strapped to the supply bands.
   `VT` drives transistor gates, and the analog pad alone only has the primary diodes.

![today's macro and the trial at the same scale](layout.png)

Sizes in the picture are of the drawn shapes; the table gives the macro outline, which has a margin around them.

| | Published | Trial |
|---|---|---|
| Macro outline | 859.6 × 818.7 µm, 0.704 mm² | 859.6 × 636.3 µm, 0.547 mm² (−22 %) |
| Antenna violations on the chip, `signoff/check_antenna.py` | 15 | 0 |
| Secondary ESD protection on `VT` | none | yes |

## Checks

The chip rows are from a scratch LibreLane build of the whole chip with the trial macro.

| Check | Result | Report |
|---|---|---|
| Macro DRC and LVS | clean, match | |
| Chip: routing DRC, Magic DRC, XOR, setup and hold | no violations | |
| Chip: KLayout DRC | 32 × `DCF.1a` and nothing else (the published chip has 39) | |
| Chip: antenna, PDK KLayout deck | 0 | |
| Chip: LVS down to the transistors | match, 9 of 9 checks; a deliberate `VDDA`–`VSSA` short is caught | [chip_lvs.txt](chip_lvs.txt) |
| Network, 5 corners × 0 / 27 / 70 °C, post-layout | 8 of 8 scenarios at all 15 points | [corners_mismatch/](corners_mismatch/) |
| Network, mismatch, scenarios 5 and 7 | 96 of 100 chips (published macro: 96 of 100) | [mc100_s57](corners_mismatch/snn_signed_tb__pex__mc100_s57.md) |
| Network, mismatch, scenarios 2, 3, 4, and 8 | 50 of 50 chips | [mc50](corners_mismatch/snn_signed_tb__pex__mc50.md) |
| `VT` and `Imon` through the analog pad | 8 of 8; the pad changes `Imon` by 2 pA at most | [pads.md](../../../../testbenches/pads/results/pads.md) |
| Gate-level timing, zero delay and ss / tt / ff | 22 of 22 checks each | [gls_timing.txt](gls_timing.txt) |
| Gate-level mixed-signal, post-layout macro | 8 of 8 scenarios | [gls_ms_pex.txt](gls_ms_pex.txt) |

Notes:

- The four failing mismatch chips each give one stray output spike in scenario 7 (+15 against −15),
  the near tie already listed in the main README.
- Input neurons fire about 14 % less often than in the published macro. Which neurons fire does not change.
- Two nets run beside a spike line for longer than `top_flow.yaml` allows: `VMEM_2` 21.6 µm (limit 20)
  and `Vb` 157.6 µm (limit 50). Every simulation above includes their coupling.
- Antenna count: the deck in the current container also lists the other shapes on the violating nets,
  49 items on the published chip. The 15 are among them. The trial has none either way.

## Not checked

- An ESD discharge. The path is drawn and connected; its strength is not simulated.
- The digital pads, supplies other than 3.3 V, wiring resistance, and mismatch away from tt 27 °C.

## On the board

Do not drive `VT` while `VDDA` is off: the diodes feed current into the unpowered supply. Turn `VDDA` on
first, or put 10 kΩ in series with `VT` (about 97 µA). This comes from the pad itself, so it holds for
the published chip too.

## Open questions

- Organizers: does their pad frame already have secondary protection on `VT`? Do the analog pads run from
  `VDDA` (3.3 V), as assumed here?
- Team: should `Imon` get the same cell? It would not change the reading by more than 2 pA.

## To adopt it

1. Add `io_secondary_5p0` to `analog/snn/snn_analog_signed.sch` on `VT`, and the new placement to the macro flow.
2. Move the strap drawing from [`make_macro.py`](../../make_macro.py) to `librelane/macros/snn_analog/make_macro.py`.
3. Three scripts need small changes:
   - `analog/testbenches/snn/run_snn_signed.py`: load the `diode_typical` models; accept `neuron_k.VMEM`
     as a membrane name (Magic picks the label, and the arrangement changes which). [`sim.py`](../../sim.py) does both.
   - `mixed/snn_ms_tb.spice`: load `diode_typical`.
   - `librelane/snn_top/chip_lvs.py`: brace cell names in `extract.tcl` (the ESD cell's contain `$`), and
     skip resistor markers over poly, or the cell's poly resistor is extracted as an n-well resistor.
4. Rebuild and check from step 3 of the main README's flow.

## Files

[`snn_analog.gds.gz`](snn_analog.gds.gz) is the trial macro with its LibreLane wrapper; KLayout opens it directly.
To rebuild it, from the repo root, with `$F` as in the [tool's README](../../README.md):

```sh
$F trial analog/layout_tools/floorplan/arrangements/trial1_vt_protection.json --jumpers --signoff
python3 analog/layout_tools/floorplan/make_macro.py trial1_vt_protection
bash analog/layout_tools/floorplan/pex.sh trial1_vt_protection
python3 analog/layout_tools/floorplan/sim.py trial1_vt_protection
python3 analog/testbenches/pads/run_pads.py
```
