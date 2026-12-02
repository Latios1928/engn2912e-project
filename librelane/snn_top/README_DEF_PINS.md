# LibreLane with the organizers' DEF: notes

Notes from the rerun of LibreLane with `E01_A_librelane.def` (root README, TODO "Rerun LibreLane
with the organizers' DEF"). The run passes: DRC, LVS (macro black-boxed), XOR, antenna,
setup, hold and max slew are all 0 in every corner, and `signoff/check_slot.py` passes 4 / 4.

## 1. `FP_TEMPLATE_MATCH_MODE` is `"permissive"`, not `"strict"`

`"strict"` together with `"FP_TEMPLATE_COPY_POWER_PINS": true` always fails in LibreLane 3.0.2:

```
[ERROR] VDDA not found in template layout, but found in design layout.
[ERROR] VSSA / VDDD / VSSD ... (the same for the other three supplies)
```

The pin-name comparison in LibreLane's `scripts/odbpy/defutil.py` (`relocate_pins`) leaves the
supply pins out of the DEF's list, but keeps them in the design's list when copying power pins is
on. So the four supplies always look like they are missing from the DEF, even though it has
them. In strict mode that is an error, whatever the DEF and the design look like.

`"permissive"` runs the same comparison, only as warnings, and then copies all pins, the supply
pins included. The only warnings are those four supplies; all 82 signal pins match the DEF by
name. `signoff/check_slot.py` independently checks every pin's name and position against the
DEF on the final GDS, so nothing is lost.

## 2. `pdn_hookup.tcl` connects the supply pins to the power grid

LibreLane copies the DEF's supply pins (six Metal2 fingers per supply on the die edge) *after*
the power grid is built and does not connect them to it. The IR-drop step then fails with
`[PSM-0069] Check connectivity failed on VDDD`.

`pdn_hookup.tcl` (`PDN_CFG` in `config.json`) runs LibreLane's standard power grid and then adds
the hook-ups (it wraps `pdngen`):

- **VDDD / VSSD (west edge):** a Metal2 stub per finger onto a vertical Metal4 bus near the die
  edge (VDDD at x 8-11 µm, VSSD at x 13-16 µm). Each bus runs up to the net's first Metal5
  strap above the macro.
- **VDDA / VSSA (north edge):** a Metal2 bar joining each net's six fingers above the straps,
  and Metal2 stubs with via stacks down to the net's top Metal5 strap.

The positions come from the DEF and from the straps pdngen actually drew, so the script still
works if the grid or the macro moves. Things to keep, learned the hard way:

- The north stubs stay clear of the *other* nets' Metal4 straps: under each strap, pdngen
  stacks vias down to the cell rails with a Metal2 pad at every rail. A stub across them
  shorted all four supplies (LVS: 452 nets vs 455).
- The via stacks also stay clear of the net's *own* straps. Extra vias overlapping pdngen's own
  vias stream out differently in Magic and KLayout (3 XOR differences on Via4).
- The placement blockages under the stubs are soft: hard ones covered tap cells already placed
  in those rows (`DPL-0033`).

Check after a run: the IR-drop step's log shows `All shapes on net ... are connected` for all
four supplies.

## 3. The macro moved to x = 50 µm

`u_snn_analog` is at `[50, 16]` (was `[18, 16]`), still `FS`. At x = 18 the gap between the die
edge and the macro had no standard-cell rows. The input buffers for the west-edge pins
(`rst`, `data[*]`) could only go above the macro, about 500 µm from their pins, and max slew
failed on `rst`, `data[0]` and `data[1]` (up to 5.6 ns against 3 ns, ss corners). With
x = 50, the buffers sit next to their pins and max slew is 0 in all corners.

## 4. Post-layout mixed-signal test: scenario 5 carry-over

`signoff/run_checks.sh --spice` on this layout:
- the gate-level timing test passes;
- the schematic-macro mixed-signal run passes 8 / 8;
- the post-layout-macro run (`gls_ms`, `PEX=1`) passes **7 / 8**.

Scenario 5 (in0 inhibits hid1) expects `fired 00011` and gets `10011`: the output neuron fires
once at 112 µs, before any input neuron has spiked (they start at 235 µs).

Scenario 5 run on its own passes:

```
make -C librelane/snn_top/gls_ms run PEX=1 SCEN_FIRST=5 SCEN_LAST=5 OUT=gls_ms_pex_s5only
snn_ms_tb: PASS scenario 5: fired 00011
```

So the circuit is fine. The failure is state carried over from scenario 4 when the
scenarios run back to back. The digital logic is the same as in the previous layout, which
passed 8 / 8. Only the edge timing changed, by a few ns, and the settle time between scenarios
(`SETTLE`) is marginal for the post-layout macro. Open: lengthen `SETTLE` (or reset the
membranes between scenarios) and rerun, or accept it with this explanation.

## Still open

- Chip LVS (`chip_lvs.py`) fails only on the known `ISOSUB` issue: the 15 n-well resistors
  are lost in extraction, so netgen flattens the macro and pairs VSSA with an internal node.
  In the extracted layout, VSSA does connect to the macro's VSS pin, and the four supplies are
  separate. Ask the organizers whether their precheck accepts `ISOSUB` (23/5).
- `drc_ready` / `lvs_ready` in `info.yaml` are still `false`.
- Clock root `clkbuf_0_clk`: max fanout (16 vs 10) and max capacitance warnings. These are
  warnings only, unchanged from the earlier runs.
