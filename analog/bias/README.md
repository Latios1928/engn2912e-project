# analog/bias/

The macro's bias generator, `bias_generator.sch`: `bias_master` (a beta-multiplier reference,
about 100 nA) feeds `trim_steer` (a 4-bit trim of that current), which feeds the bias cell
`analog/neuron/bias.sch` (the 11 bias voltages). The layout flow builds the three cells separately
and `top.py` places them in the macro. Design notes and results:
[`bias_generator.md`](../testbenches/bias/results/bias_generator.md).

`trim_steer` follows Apple's patent US 10,938,380 B1 (Fayazi et al., 2021), Fig. 2. This is a
class tape-out, but anyone taking the circuit further commercially should know it is claimed.

## Running

1. Open `bias_generator_tb.sch` in xschem (from the project root, with the project `xschemrc`).
2. Set the trim code with `b3..b0` and `cal` in the PARAMS block (code 9 = 1001 is nominal).
3. Netlist and simulate. The operating point prints Imon (102.7 nA at code 9) and the supply
   current (1.29 µA), then all 11 biases, then a supply sweep from 2.97 to 3.63 V.

`biasgen.spice` is the same circuit as a flat netlist with every unit as its own device, for Monte
Carlo or for including in another testbench (`.include` it with `res_typical` loaded).
