# Gate-level mixed-signal simulation of snn_top: the LibreLane netlist (GF180 standard
# cells) in Icarus Verilog, the analog macro SNN_signed (its LVS reference netlist) in
# ngspice, coupled by SpiceBind. Same testbench, SPICE side, options, and runner as
# ../../../mixed (which runs the RTL); only the digital side differs. Run in the container, from here.
#
#   make run                               scenarios 1-8, one simulation each, in parallel
#   make run SCEN_FIRST=2 SCEN_LAST=2      one scenario
#   make run JOBS=4                        at most 4 simulations at a time (default 8)
#   make run SETTLE=2000 RUN=1500          shorter windows (us)
#   make run TRIM=12                       bias trim code, written to register 13 (default 9)
#   make run NETLIST=path/to/x.nl.v        another netlist (default: results/, the published run)
#   make run PEX=1                         macro with its extracted parasitics (C-only Magic
#                                          extraction of SNN_signed.gds) instead of its LVS netlist
#   make run PADS=1                        the spikes leave through the Chipathon output pads
#                                          (bi_t, 15 pF board load each; mixed/pads/pad_tb.py):
#                                          the testbench reads the pads. Combines with PEX=1
#   make run PADS=all                      every I/O through its pad: also clk, rst, data, addr
#                                          through the input pads (in_c) and Imon, VT through
#                                          the analog pads (asig_5p0)
#   make clean
#
# With OUT = gls_ms (gls_ms_pex with PEX=1): OUT.log (all scenarios, one verdict), and per
# scenario N OUT_sN.log, OUT_sN.raw, OUT_sN_digital.vcd (gate-level activity). Plots:
# tools/snn_waves.py OUT_s*.raw. Power: tools/snn_power.py. Nothing in mixed/ is modified:
# prep.py writes simulation copies of the netlist and the testbench here.

ROOT  := ../../..
MIXED := $(ROOT)/mixed
export PATH := /foss/tools/bin:$(PATH)

SCEN_FIRST ?= 1
SCEN_LAST  ?= 8
JOBS       ?= 8
SETTLE     ?= 4000
RUN        ?= 3000
TRIM       ?= 9
NETLIST    ?= $(ROOT)/librelane/snn_top/results/snn_top.nl.v
PEX        ?= 0
PADS       ?= 0

PDK_ROOT  ?= /foss/pdks
PDK       ?= gf180mcuD
CELLS     := $(PDK_ROOT)/$(PDK)/libs.ref/gf180mcu_fd_sc_mcu7t5v0/verilog
MACRO     := $(ROOT)/analog/layout_tools/top/SNN_signed/SNN_signed_lvs_ref.spice
MACRO_PEX := $(ROOT)/analog/layout_tools/top/SNN_signed/pex/SNN_signed_pex_sim.spice
MACRO_SIM := $(if $(filter 1,$(PEX)),macro_pex.spice,macro_sim.spice)
OUT       := $(if $(filter 1,$(PEX)),gls_ms_pex,gls_ms)$(if $(filter 1,$(PADS)),_pads)$(if $(filter all,$(PADS)),_allpads)$(if $(filter 9,$(TRIM)),,__trim$(TRIM))
TB        := $(if $(filter 1,$(PADS)),snn_ms_tb_pads.spice)$(if $(filter all,$(PADS)),snn_ms_tb_allpads.spice)
TB_V      := $(if $(filter all,$(PADS)),snn_ms_tb_gls_allpads.v $(MIXED)/pads/snn_in_pads.v,snn_ms_tb_gls.v)
COMMA     := ,
INSTANCES := snn_ms_tb.dut.u_snn_analog$(if $(filter all,$(PADS)),$(COMMA)snn_ms_tb.u_in_pads)

VSRC := $(CELLS)/primitives.v $(CELLS)/gf180mcu_fd_sc_mcu7t5v0.v snn_top_gls.nl.v \
        $(ROOT)/analog/snn/snn_analog.v $(TB_V)

.DEFAULT_GOAL := run
.PHONY: run clean

snn_top_gls.nl.v snn_ms_tb_gls.v: $(NETLIST) $(MIXED)/snn_ms_tb.v prep.py
	python3 prep.py $(NETLIST) $(MIXED)/snn_ms_tb.v snn_top_gls.nl.v snn_ms_tb_gls.v

snn_ms_tb_pads.spice: $(MIXED)/snn_ms_tb.spice $(MIXED)/pads/pad_tb.py
	python3 $(MIXED)/pads/pad_tb.py $< -o $@

snn_ms_tb_allpads.spice: $(MIXED)/snn_ms_tb.spice $(MIXED)/pads/pad_tb.py
	python3 $(MIXED)/pads/pad_tb.py $< -o $@ --inputs --analog

snn_ms_tb_gls_allpads.v: snn_ms_tb_gls.v $(MIXED)/pads/pad_tb_v.py
	python3 $(MIXED)/pads/pad_tb_v.py $< $@

macro_sim.spice: $(MACRO) $(MIXED)/macro_sim.py
	python3 $(MIXED)/macro_sim.py $< $@

macro_pex.spice: $(MACRO_PEX) $(MACRO) $(MIXED)/pex_macro.py
	python3 $(MIXED)/pex_macro.py $(MACRO_PEX) $(MACRO) $@

# FUNCTIONAL: cell models without delays
run: $(MACRO_SIM) $(VSRC) $(TB)
	python3 $(MIXED)/snn_ms_run.py --out $(OUT) --macro $(MACRO_SIM) $(if $(TB),--tb $(TB)) \
	  --hdl-instance "$(INSTANCES)" --first $(SCEN_FIRST) --last $(SCEN_LAST) \
	  --jobs $(JOBS) --settle $(SETTLE) --run $(RUN) --trim $(TRIM) --note "PEX=$(PEX) PADS=$(PADS) NETLIST=$(NETLIST)" \
	  -- -DFUNCTIONAL $(VSRC)

clean:
	rm -f gls_ms*_run.spice macro_sim.spice macro_pex.spice snn_ms_tb_pads.spice \
	      snn_ms_tb_allpads.spice snn_ms_tb_gls_allpads.v snn_top_gls.nl.v snn_ms_tb_gls.v \
	      gls_ms*.raw gls_ms*.log *.vcd
