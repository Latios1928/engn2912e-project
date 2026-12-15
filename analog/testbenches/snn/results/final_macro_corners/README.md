# Corners and mismatch of the published macro

Post-layout runs of `run_snn_signed.py --pex` on the published (hand-arranged) macro, made with
`analog/layout_tools/floorplan/sim.py`: all 8 scenarios at 5 corners x 0 / 27 / 70 C, and mismatch
runs (`__mc100_s57`: scenarios 5 and 7, 96 of 100 chips; `__mc50`: scenarios 2, 3, 4, and 8, 50 of 50).
The reports in the folder above are of the earlier arrangement.

The netlist paths inside these reports (`floorplan/trials/trial1_vt_protection/...`) are the flow's
working folder at the time of the runs; that arrangement is `floorplan/arrangements/final.json`.
