# Protection cell for the `VT` pin

`io_secondary_5p0.gds` is [`resources/Analog/secondary_ESD_m2.gds`](https://github.com/sscs-ose/sscs-chipathon-2026/blob/main/resources/Analog/secondary_ESD_m2.gds)
of the Chipathon 2026 organizers (commit `e5bb601305`, Apache 2.0), unchanged. It holds an 87.5 Ω
poly resistor (40 × 10 µm) and eight 10 × 10 µm 6 V diodes, four to each supply.
`io_secondary_5p0_lvs_ref.spice` is ours, written from the devices LVS extracts; the cell matches it.
DRC finds only the two rules the flow waives (`DBU`, `DCF.1a`).

`../protection.py` adds it to a trial.
