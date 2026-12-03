# Mixed-signal simulation: snn_top (regs, pulse_gen) in Icarus Verilog; the
# analog macro SNN_signed (its LVS reference netlist) in ngspice; coupled by
# SpiceBind. Run from this folder in the container.
#
#   make run                               scenarios 1-8, one simulation each, in parallel
#   make run SCEN_FIRST=5 SCEN_LAST=5      one scenario
#   make run JOBS=4                        at most 4 simulations at a time (default 8)
#   make run TRIM=12                       bias trim code, written to register 13 (default 9)
#   make run SETTLE=2000 RUN=1500          shorter windows (us)
#   make run PEX=1                         macro with its extracted parasitics (C-only Magic
#                                          extraction of SNN_signed.gds) instead of its LVS netlist
#   make regs                              ../digital/tb_snn_digital.v
#   make vcd                               .raw -> .vcd
#   make clean
#
# snn_ms_run.py does the run: every scenario is its own simulation, started from the DC
# operating point, and they run in parallel. With OUT = snn_ms_tb[_pex][__trim<TRIM>]: OUT.log
# (all scenarios, one verdict), and per scenario N OUT_sN.log, OUT_sN.raw, OUT_sN_digital.vcd.
# Plots: tools/snn_waves.py OUT_s*.raw. Power: tools/snn_power.py.

export PATH := /foss/tools/bin:$(PATH)

SCEN_FIRST ?= 1
SCEN_LAST  ?= 8
JOBS       ?= 8
SETTLE     ?= 4000
RUN        ?= 3000
TRIM       ?= 9
PEX        ?= 0

MACRO     := ../analog/layout_tools/top/SNN_signed/SNN_signed_lvs_ref.spice
MACRO_PEX := ../analog/layout_tools/top/SNN_signed/pex/SNN_signed_pex_sim.spice
MACRO_SIM := $(if $(filter 1,$(PEX)),macro_pex.spice,macro_sim.spice)
OUT       := snn_ms_tb$(if $(filter 1,$(PEX)),_pex)$(if $(filter 9,$(TRIM)),,__trim$(TRIM))

.DEFAULT_GOAL := run
.PHONY: run regs vcd clean

# Simulation copy of the macro netlist: dummy FETs dropped, MIM cap model renamed
macro_sim.spice: $(MACRO) macro_sim.py
	python3 macro_sim.py $< $@

# Post-layout macro (PEX=1): the extraction with the LVS reference's pin order
macro_pex.spice: $(MACRO_PEX) $(MACRO) pex_macro.py
	python3 pex_macro.py $(MACRO_PEX) $(MACRO) $@

run: $(MACRO_SIM)
	python3 snn_ms_run.py --out $(OUT) --macro $(MACRO_SIM) --first $(SCEN_FIRST) --last $(SCEN_LAST) \
	  --jobs $(JOBS) --settle $(SETTLE) --run $(RUN) --trim $(TRIM) --note "PEX=$(PEX)" -- -Wall -f sim.f

regs:
	cd ../digital && iverilog -g2012 -Wall -o sim.vvp tb_snn_digital.v snn_digital.v regs.v pulse_gen.v
	cd ../digital && vvp -n sim.vvp | grep 'tb_snn_digital:'

vcd:
	for f in $(OUT)_s*.raw; do rawtovcd $$f > $${f%.raw}.vcd; done

clean:
	rm -f no_passwd_shim.so snn_ms_tb*_run.spice snn_ms_tb*.raw snn_ms_tb*.log snn_ms_tb*.vcd \
	      macro_sim.spice macro_pex.spice
