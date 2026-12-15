# Arranging the macro by hand

Drag the blocks of `SNN_signed` into a tighter arrangement, then route it. The blocks themselves
are not changed, and nothing here writes to `top/SNN_signed/`.

1. Open `floorplan.html` in a browser (it is one self-contained file; from outside the container,
   open it through the project folder). Arrange the blocks. Work is kept in the browser; **Export**
   writes it to a `.json`, **Open** reads one back. Keep the good ones in `arrangements/`.
2. Route it, from the repo root in the container:

   ```sh
   export PATH=/foss/tools/bin:/foss/tools/klayout:$PATH
   F="env -u PYTHONPATH -u FOSS_INIT_DONE PDK_ROOT=/foss/pdks .venv-glayout/bin/python analog/layout_tools/floorplan/floorplan.py"
   $F trial analog/layout_tools/floorplan/arrangements/<name>.json --signoff   # without --signoff: routing only
   ```

   The result is in `trials/<name>/SNN_signed/` (git-ignored): GDS, `route.json`, DRC, and LVS.
   `--jumpers` adds Metal5 jumpers on macro inputs where they lower the Metal4 antenna ratio by 20 %
   or more (report: `jumpers.json`). It leaves most nets alone: a cut also separates the gates from
   the chip driver's diode during the Metal4 etch, and the Metal4 inside `DAC` and `trim_steer` is
   then over the limit on its own.
3. If a block or the netlist changes, rebuild the page: `python3 analog/layout_tools/floorplan/floorplan.py page`.

| File | Contents |
|---|---|
| `floorplan.html` | the page, generated: do not edit |
| `page.html`, `estimator.js` | its source: view and checks, and the routing estimate |
| `floorplan.py` | `page` builds it; `trial` routes an exported arrangement with `top.py`'s router |
| `jumpers.py` | the Metal5 jumpers of `trial --jumpers` |
| `make_macro.py` | the macro wrapper script, with the protection straps: it built the published wrapper |
| `pex.sh` | C-only Magic extraction of a trial, for `sim.py` and the pad testbench |
| `sim.py` | post-layout SNN simulations of a trial (corners, mismatch); results stay in the trial's folder |
| `protection.py`, `protection/` | ESD protection cell for the `VT` pin ([source](protection/README.md)): the page's `VT protection` block |
| `arrangements/` | saved arrangements; `final.json` is the published macro (no antenna violations, ESD protection on `VT`); the example puts the two input rows side by side (0.600 mm², DRC clean, LVS match) |

## The `VT protection` block

The published macro has this cell; `snn_analog_signed.sch` does not yet. An arrangement that
holds it puts the cell between the `VT` pin and the neurons (net `VT_core`) and draws Metal5 straps
from its supply columns to the macro's bottom edge. Older arrangement files still open: the page puts
the block right of the outline, to be dragged in. "Today's layout" shows it parked in free space.

`make_macro.py <trial>` is `librelane/macros/snn_analog/make_macro.py` plus code that joins the
straps to the supply bands and writes `trials/<trial>/snn_analog/`. VDD runs straight into its band;
VSS passes under the VDD band on Metal3 and Metal4 and comes up on its own.

Placement rules the page does not check:
- The chip's Metal4 power straps come down at x = 740 to 752 um of the macro and stop 10 um short of any
  Metal4 beside them, which would cut them off from the supply bands. Keep the cell's
  `VSS` column at 760 um or more (the arrangement `final` has it at 760.2 um).
- Mirroring the cell made the router run `Isum_inh3` next to `spike[3]` for 294 um in all eight
  positions tried.

KLayout LVS of the wrapper reports a mismatch in the n-well resistors, for today's real macro too: its
`ISOSUB` marker (23/5) does it. Without that layer both match; the chip's own LVS is `chip_lvs.py`.

## How far to trust the checks

- **Overlaps, gaps, outline:** exact, with the limits in `top_flow.yaml`.
- **Routing space:** a coarse estimate, compared with the real router on 41 arrangements (most of
  them squeezed versions of the current one). No warning: 21 of 22 routed. "Tight": 7 of 9 routed.
  "Probably too narrow": 1 of 10 routed; most of the others were stopped after several minutes
  without a solution. When in doubt, run a trial (usually under a minute, longer for tight ones).
- **Wire length:** within about 7 % for loose arrangements, up to 20 % too long for tight ones.
- **Antenna (Metal4):** within about 1 % of the PDK deck on the macro as built, for macro inputs that
  only drive gates. Metal1 to Metal3 and the chip-level wiring are not checked.
- **Sensitive nets:** how far two nets share a channel, so an upper limit. The trial reports the real
  side-by-side length. Coupling needs extraction and simulation.

## Rebuilding the published macro

```sh
$F trial analog/layout_tools/floorplan/arrangements/final.json --jumpers --signoff
python3 analog/layout_tools/floorplan/make_macro.py final
bash analog/layout_tools/floorplan/pex.sh final
python3 analog/layout_tools/floorplan/sim.py final
```

The results are in `trials/final/` (git-ignored). The published copies are
`librelane/macros/snn_analog/` (wrapper) and `top/SNN_signed/` (`SNN_signed.gds`, LVS reference,
`pex/`). The other files in `top/SNN_signed/` (`route.json`, `placement.json`, `signoff.json`, ...)
still describe the earlier arrangement, and the page is built from them.
