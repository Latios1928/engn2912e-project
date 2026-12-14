| # | test | expected | observed | spikes out / hid1 / hid0 / in1 / in0 | first spike (µs) | analog settle / run (µW) | digital (µW) |
|---|---|---|---|---|---|---|---|
| 1 | All $+15$, inputs off | 00000 | 00000 (PASS) | 0 / 0 / 0 / 0 / 0 | - | 4.16 / 4.16 | 58.7 |
| 2 | Input 0 only | 00001 | 00001 (PASS) | 0 / 0 / 0 / 0 / 44 | input 0 437 | 4.16 / 4.97 | 58.7 |
| 3 | in1 $\rightarrow$ hid1 $\rightarrow$ out | 11010 | 11010 (PASS) | 34 / 37 / 0 / 45 / 0 | input 1 430, hidden 1 610, output 789 | 4.16 / 6.52 | 58.7 |
| 4 | As 3, hid1 $\rightarrow$ out $= 0$ | 01010 | 01010 (PASS) | 0 / 37 / 0 / 45 / 0 | input 1 430, hidden 1 610 | 4.16 / 5.84 | 58.7 |
| 5 | As 3, in0 $\rightarrow$ hid1 $= -15$ | 00011 | 00011 (PASS) | 0 / 0 / 0 / 51 / 49 | input 1 398, input 0 399 | 4.16 / 7.07 | 58.7 |
| 6 | $-15$ on an input | 00000 | 00000 (PASS) | 0 / 0 / 0 / 0 / 0 | - | 4.16 / 4.21 | 58.7 |
| 7 | Tie at output | 01111 | 01111 (PASS) | 0 / 41 / 40 / 52 / 50 | input 1 398, input 0 399, hidden 1 553, hidden 0 554 | 4.16 / 8.97 | 58.7 |
| 8 | Control for 7 | 11111 | 11111 (PASS) | 38 / 40 / 39 / 51 / 49 | input 1 397, input 0 398, hidden 1 552, hidden 0 553, output 683 | 4.16 / 8.75 | 58.7 |

Average over the 8 scenarios: analog 6.31 µW in the run window, digital 58.7 µW (internal 46.5, switching 11.9, leakage 346 nW).
