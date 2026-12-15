# analog/layout_tools/

Layout of the analog cells (gLayout, `flow.py`) and of the analog macro `SNN_signed` assembled
from them (`top.py`). Every stage reads and writes files, prints a short status and refuses to
run if the stage before it has not passed, so any cell or the macro can be resumed from scratch.

| Path | Contents |
|---|---|
| `flow/<cell>/` | one cell (`DAC`, `DPI`, `DPI_inh`, `neuron`, `bias`, `bias_master`, `trim_steer`): `<cell>.gds`, LVS reference, pins, PEX netlist, `signoff.json` |
| `top/SNN_signed/` | the macro: `SNN_signed.gds`, `SNN_signed_lvs_ref.spice`, `signoff.json`, `pex/` |
| [`floorplan/`](floorplan/README.md) | arranging the macro's blocks by hand in a browser, routing and checking the result; the published macro comes from here (`arrangements/final.json`) |
| `flow_cells.yaml`, `layout_policy.yaml` | cell registry (schematic, symbol, testbench) and designer defaults |
| `top_flow.yaml` | macro settings: blocks, floorplan, routing, macro pins, signoff |
| `RC_extract.sh` | Magic extraction (devices + R + C) that `flow.py signoff` runs for every cell |

`drc/` and `lvs/` folders and Magic `*_flat.*` intermediates are rewritten by every signoff and
are not tracked.

## Running

The flow runs in the gLayout environment `.venv-glayout` at the repo root (git-ignored): Python
3.11 with gdsfactory 7.7.0, klayout 0.30.13, and the
[`floorplan-router` fork of gLayout](https://github.com/martinatilla/gLayout/tree/floorplan-router)
at commit `6fa5bca`. The gLayout on PyPI lacks `glayout.floorplan`, which the macro router needs.
Setup notes: entry 75 of [`ai/Analog_AI_Documentation.md`](../../ai/Analog_AI_Documentation.md).

To build it from scratch in the container (about 20 s; checked on ARM, where `gdstk` has no wheel):

```sh
unset PYTHONPATH; export CC=/usr/bin/gcc CXX=/usr/bin/g++       # the image points CXX at an x86 compiler
git clone --depth 1 --branch 2020.2 https://github.com/qhull/qhull.git /tmp/qhull
cmake -S /tmp/qhull -B /tmp/qhull/b -DCMAKE_INSTALL_PREFIX=/tmp/qh -DBUILD_SHARED_LIBS=OFF \
      -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DCMAKE_BUILD_TYPE=Release && cmake --build /tmp/qhull/b --target install
git clone https://github.com/martinatilla/gLayout.git /tmp/gLayout && git -C /tmp/gLayout checkout 6fa5bca
uv venv -p 3.11 .venv-glayout && export VIRTUAL_ENV=$PWD/.venv-glayout
CMAKE_PREFIX_PATH=/tmp/qh uv pip install 'numpy<2' gdsfactory==7.7.0 klayout==0.30.13 docopt   # builds gdstk
uv pip install --no-deps -e /tmp/gLayout
```

Two more requirements: numpy must stay below 2 (gdsfactory 7.7.0 uses `np.float_`), and the repo must be
at `/foss/designs/engn2912e-project`, because the committed `abstract.json` files hold that absolute path.
README step 3 ran this way and reproduced the published macro's GDS exactly (XOR on all layers empty).
From the repo root, inside the container:

```sh
F="env -u PYTHONPATH PDK_ROOT=/foss/pdks .venv-glayout/bin/python analog/layout_tools/flow.py"
$F status  neuron          # what exists, what passed, what blocks the next stage
$F run     neuron          # table -> decide -> build -> signoff (decisions automatic)
$F run     neuron --manual # stop at every open decide question instead
$F answer  neuron Q-dummy_l "cap 2"    # answer a decide question
$F sim     neuron          # predicted-parasitic sim vs PEX sim

T="env -u PYTHONPATH PDK_ROOT=/foss/pdks .venv-glayout/bin/python analog/layout_tools/top.py"
$T netlist  SNN_signed     # the macro's block files, which floorplan/ reads
$T abstract SNN_signed
$T plan     SNN_signed
```

Single cell stages: `flow.py table|decide|build|signoff <cell>`.

**The published macro is placed by hand** and routed by [`floorplan/`](floorplan/README.md), which
uses `top.py`'s router. Do not run `top.py run SNN_signed` (or its `place`, `route`, or `signoff`
stages) on `top/SNN_signed/`: that places the blocks automatically and overwrites the published
macro with the earlier arrangement. The rebuild steps are in the
[main README](../../README.md#build-and-verification-flow).

`api_driver.py` drives the cell flow with one Claude API call (`AGENT_BRIEF.md` is its system
prompt): `python3 analog/layout_tools/api_driver.py neuron "build and sign off this cell"`.
