# LibreLane: the chip build

| Path | Contents |
|---|---|
| `macros/snn_analog/` | the analog macro `SNN_signed` wrapped for LibreLane (published files built by [`floorplan/make_macro.py`](../analog/layout_tools/floorplan/README.md), not the `make_macro.py` here) |
| `snn_top/config.json`, `snn_top.sdc` | chip place and route: 1110 × 1110 µm, 1 MHz clock |
| `snn_top/E01_A_librelane.def` | the organizers' pin DEF for our Chipathon slot (E01, slot A) |
| `snn_top/pdn_hookup.tcl` | connects the DEF's supply pins to the power grid (below) |
| `snn_top/run.sh` | runs LibreLane and copies the results to `gds/` and `verilog/gl/` |
| `snn_top/chip_lvs.py` | full-chip LVS down to transistors, and build-chain checks |
| `snn_top/gls/`, `snn_top/gls_ms/` | gate-level simulations: timing, and mixed-signal with the macro in ngspice |

Run order and the checks after a build: *Build and verification flow* in the
[main README](../README.md#build-and-verification-flow).

## Pins from the organizers' DEF

`config.json` loads `E01_A_librelane.def` with `FP_DEF_TEMPLATE`, so LibreLane places no pins
itself: the die area and all 86 pins (pad-control pins included) come from the DEF.
`signoff/check_slot.py` checks the GDS against it.

- **`FP_TEMPLATE_MATCH_MODE` is `"permissive"`.** The organizers suggested `"strict"`, but in
  LibreLane 3.0.2 strict mode always fails once `FP_TEMPLATE_COPY_POWER_PINS` is on:
  `relocate_pins` in `scripts/odbpy/defutil.py` drops the supply pins from the DEF's pin list
  but keeps them in the design's, so `VDDA`, `VSSA`, `VDDD`, and `VSSD` always look missing from
  the DEF. Permissive mode reports those four as warnings and copies every pin. The 82 signal
  pins match by name, and `check_slot.py` checks all 86 by name and position.
- **`FP_TEMPLATE_COPY_POWER_PINS` is `true`**, or the supply pins are not copied at all.

## `pdn_hookup.tcl`: supply pins to the power grid

LibreLane copies the DEF's supply pins (six Metal2 fingers per supply on the die edge) but does
not connect them to the power grid; the IR-drop step then fails with
`[PSM-0069] Check connectivity failed`. `pdn_hookup.tcl` (`PDN_CFG`) runs LibreLane's standard
grid, then adds the connections:

- **VDDD, VSSD (west edge):** a Metal2 stub per finger onto a vertical Metal4 bus near the edge
  (VDDD at x = 8–11 µm, VSSD at x = 13–16 µm), running up to the net's first Metal5 strap.
- **VDDA, VSSA (north edge):** a Metal2 bar joining each net's six fingers, and Metal2 stubs
  with via stacks down to the net's top Metal5 strap.

Positions are read from the DEF and from the straps pdngen drew, so the script still works if
the grid or the macro moves. Keep:

- North stubs clear of the other nets' Metal4 straps: pdngen puts a Metal2 pad at every cell
  rail under each strap, and a stub across them shorts the supplies.
- Via stacks clear of the net's own straps: overlapping vias stream out differently in Magic and
  KLayout (XOR differences).
- Soft placement blockages under the stubs: hard ones cover tap cells already placed
  (`DPL-0033`).

After a run, the IR-drop log must show `All shapes on net ... are connected` for all four
supplies.

## Macro placement

`u_snn_analog` is at `[50, 16]`, orientation `FS`. At x = 18 µm there were no standard-cell rows
between the die edge and the macro, so the input buffers for the west-edge pins sat about 500 µm
from their pins and max slew failed on `rst`, `data[0]`, and `data[1]` (ss corners). At x = 50 µm
they sit next to their pins.
