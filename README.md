# A 98-cell AES S-box circuit, with a checker

*Version 1, 13 December 2026; updated 15 December 2026 (sections 2, 6, 8). Author: Otto Read. Contact: open an issue on the repository.*

*Tools: the code was written with Claude Code (an AI coding assistant) under the author's direction. Every result is checked by the included simulators, not taken on the assistant's word.*

## Summary

This note describes a combinational circuit for the AES S-box with **98 cells**
(42 XOR, 21 XNOR, 21 NAND, 7 NOR, 7 MUX, no inverters), **191.10 GE** under the
gate-equivalent table of Maximov and Ekdahl, and depth 29. It is verified
exhaustively on all 256 inputs by three independent simulators that are included.

What it is and is not:

- It is smaller than the smallest circuit in the peer-reviewed literature that
  I know of, the 102-cell "forward bonus" circuit of Maximov and Ekdahl
  (TCHES 2019), on both cell count (98 vs 102) and their own area measure
  (191.10 vs 195.10 GE). Most of that GE margin is not due to the search:
  rewriting their inverter without its two constant inputs, with no other
  change, brings their circuit to 192.44 GE at the same 102 cells (section 2).
  Against that form the margin is 1.34 GE.
- It is smaller, on both cells and GE, than every circuit published by others
  that I know of, including Calistra Labs' 101-gate circuit (101 cells,
  191.44 GE, and no MUX at all). The margin on GE is small: 0.34.
- Applying the same local search to Calistra's circuits gives smaller results
  still (97 cells, 188.44 GE; section 6), credited as derivatives of their
  work. So the smallest circuits in this note are not the own-pipeline one.
- In the 2-input model, where a MUX counts 2, it costs 105 and is not the
  smallest: Calistra's 101-gate circuit is.
- It wins on size only. Its depth is 29; Maximov and Ekdahl's circuit has
  depth 24.
- The two ideas that matter most in it (a multiplexer-based GF(16) inverter and
  the use of NOR gates in the first multiplication) are Maximov and Ekdahl's.
  The contribution here is a generator that places them in an arbitrary tower
  basis, a search over bases, and a gate-preserving local search that finishes
  the circuit.
- "GE" here is a weighted gate count from a fixed table, not a synthesis
  result. The table below repeats the count with the cell areas of a real
  open library; under open-source resynthesis (Yosys/ABC) the own-pipeline
  circuit does worse than Maximov and Ekdahl's (`docs/HANDOFF.md`, section 4s).
- All of this is for cells with two inputs plus MUX. With richer cells
  (3-input XOR, AND-OR-INVERT and similar), Feng, Zhao, Ye and Feng (2025)
  report an S-box of 93 gates and 171.00 GE in Nangate 45 nm. I have not
  obtained or checked that circuit, and it is not comparable cell for cell.
  Their 171.00 is also not on the same scale as the Nangate column below:
  their text prices Maximov and Ekdahl's circuit at 178.00 GE, counting a
  MUX as 3 GE, where the table below has 174.00 with a MUX at 2.33 (the
  area of MUX2_X1 over NAND2_X1). With a MUX at 3, the own-pipeline circuit
  is 175.00 GE and the circuit derived from Calistra's 101 is 169.00, so on
  their scale the first is above their 171.00 and the second slightly below.
  I do not know how their figures for 3- and 4-input cells were obtained.

**Cell-for-cell area in Nangate 45 nm** (each gate mapped to its own cell, no
resynthesis; NAND2 = 1 GE, NOR2 1.00, XOR2/XNOR2 2.00, MUX2 2.33):

| Circuit | Cells | 2019 table (GE) | Nangate 45 nm (GE) |
|---|---|---|---|
| Calistra 101 + the walk here (derived) | 98 | 188.44 | 167.00 |
| Calistra 101 as published | 101 | 191.44 | 169.00 |
| **This work, own pipeline** | 98 | 191.10 | 170.3 |
| Maximov–Ekdahl, constant-free form (section 2) | 102 | 192.44 | 171.3 |
| Calistra 105 + the walk here (derived) | 97 | 192.76 | 172.3 |
| Maximov–Ekdahl as published | 102 | 195.10 | 174.00 |
| Jain 106 | 106 | 201.76 | 178.00 |
| Boyar–Peralta 113 | 113 | 220.73 | 194.00 |

In this library a MUX costs more than an XOR, so Calistra's published
XOR/AND circuit is smaller in area than the own-pipeline circuit, and the
lead over Maximov and Ekdahl's circuit is 1 to 3.7 GE.

Everything needed to check these statements is in the repository: the circuit,
the checker, two further simulators, and the reference circuits.

## 1. Problem and cost models

The AES S-box maps a byte x to A(x^-1) + 0x63, where the inverse is taken in
GF(2^8) modulo x^8 + x^4 + x^3 + x + 1 (with 0 mapped to 0) and A is a fixed
linear map. The aim is a circuit with as few gates as possible.

Inputs are U0..U7 and outputs S0..S7, with U0 and S0 the most significant bits.
A circuit is a list of lines `name = OP(args)`.

Three cost models are in use in the literature, and results in one do not
transfer to another:

| Model | Allowed gates | Cost |
|---|---|---|
| XOR/AND | XOR, XNOR, AND (NAND) | 1 each |
| 2-input | XOR, XNOR, AND, NAND, OR, NOR; MUX allowed | 1 each; a MUX counts 2 |
| Cells | XOR, XNOR, AND, NAND, OR, NOR, MUX, NMUX | 1 each |

In all three, a NOT gate is avoided rather than counted: every circuit reported
here has none. MUX(s, a, b) returns a when s = 0 and b when s = 1.

**Gate equivalents.** Maximov and Ekdahl report area with a fixed table taken
from a Samsung 0.35 µm standard-cell library: NAND and NOR 1.00, AND and OR
1.33, XOR, XNOR, MUX and NMUX 2.33, NOT 0.67. `ge.py` applies this table. Before
counting, it turns every AND whose readers are all XOR/XNOR gates into a NAND
and flips those readers (XOR to XNOR and back), and likewise OR into NOR; this
is free, keeps the function, and is re-checked. With this table the script
reproduces the published figures exactly: 195.10 GE for their 102-cell circuit
and 220.73 GE for the Boyar–Peralta 113-gate circuit.

Two consequences of the table are worth stating plainly. A MUX costs the same
as an XOR, so replacing "AND then XOR" by a MUX saves 1.00 GE, not a whole
gate; the cells model therefore flatters MUX-heavy circuits. And the table is a
library from around 2000; a modern flow could rank these circuits differently.

## 2. Prior circuits used for comparison

All of these were run through the same checker. Counts are as measured here.

| Circuit | Model | Gates/cells | Depth | GE |
|---|---|---|---|---|
| Boyar–Peralta, `SLP_AES_113` | XOR/AND | 113 | 27 | 220.73 |
| Maximov–Ekdahl, forward bonus (TCHES 2019, App. D.5) | cells | 102 | 24 | 195.10 |
| Jain, `sbox106` (2026 preprint, Apache-2.0) | XOR/AND | 106 | 24 | 201.76 |
| Calistra Labs, 102 gates / 32 AND (MIT) | XOR/AND | 102 | 27 | 195.10 |
| Calistra Labs, 101 gates / 33 AND (MIT) | XOR/AND | 101 | 35 | 191.44 |

Notes:

- The Maximov–Ekdahl circuit was transcribed by hand from the paper
  (`reference/maximov-ekdahl/forward_bonus_102.txt`). Two of their MUXes have a
  constant-1 input; the checker has no constants, so the transcription adds one
  helper gate and counts 103 where they count 102. The GE figure above is for
  their 102. Run on the transcription, `ge.py` prints 197.43 GE and 103 cells;
  subtracting the helper gate (one XNOR, 2.33 GE) gives 195.10 and 102.
- **Constant-free form of the Maximov–Ekdahl circuit.** Their inverter
  `inv.a` can be rearranged to read two of its four inputs inverted (the
  same rearrangement as `--inv mux` in section 3.1). The two XORs that
  produce those inputs become XNORs, and the two MUXes with a constant-1
  input become NANDs. The result,
  `reference/derived/me_102_noconst.txt`, is still 102 cells and depth 24
  (57 XOR, 7 XNOR, 28 NAND, 6 NOR, 4 MUX), passes the three simulators, and
  costs **192.44 GE** instead of 195.10. It is a derivative of their circuit,
  not a new design. Neither ingredient is new: Wei et al. (2025) already
  give a GF(16) inverter with no constant-input multiplexers (10 cells,
  16.65 GE; put into this circuit it gives 193.44 GE), and absorbing an
  inversion into an XOR to make an XNOR is standard, as in Boyar and
  Peralta's circuit. I have not seen this particular 9-cell form or the
  192.44 figure stated, but did not search exhaustively.
- Calistra Labs cite a 101-gate, depth-44 circuit from another project
  ("Few Shots"). I did not obtain or check that circuit. The comparison still
  covers it, on Calistra's description of it as 101 XOR/XNOR/AND gates with
  33 ANDs: it has 101 cells, and even with every AND counted as a NAND it
  costs at least 33 × 1.00 + 68 × 2.33 = 191.44 GE, above the 191.10 here.
- I searched for, and did not find, any published cells-model circuit below
  102 other than what follows from these XOR/AND circuits. This was a web
  search, not a systematic survey.

## 3. Method

### 3.1 Tower-field generator (`make_tower.py`)

Every circuit above has the same skeleton, confirmed by `anatomy.py`
(section 7): write x = ah·W1 + al·W0 over GF(16); compute the norm d = x^17 in
GF(16) with nine products of linear forms of the input (Karatsuba); invert d
in GF(16); multiply the inverse e by ah and al with eighteen products; apply
the output linear map.

The generator takes a basis (W for GF(2^8) over GF(16), w and v for GF(16))
and emits this structure, solving every linear layer by Gaussian elimination
on truth tables. Two options are added on top of the plain XOR/AND form:

- **`--ormask`**: each of the nine first-layer products may be an OR instead of
  an AND. Since a OR b = ab + a + b, an OR delivers linear terms that the norm
  needs anyway. All 512 choices are ranked by a cheap proxy (how many existing
  signals are needed to supply the remaining linear parts) and the best few
  are built. This is the NOR idea of Maximov and Ekdahl's first multiplier.
- **`--inv mux`**: the GF(16) inverter is Maximov and Ekdahl's 9-cell circuit
  (their `inv.a`), rearranged to read two of its four inputs inverted. In that
  form it is 2 NOR, 2 NAND, 1 XOR and 4 MUX and needs no constant input and no
  inverter. For every basis tried there are 60 linear input maps for which
  this circuit computes a linear image of the inverse; the generator
  enumerates them.

### 3.2 Linear-layer resynthesis (`optimize.py`)

The circuit is flattened to its non-linear gates plus, for each of their
operands and each output, an XOR-sum of "leaves" (inputs and non-linear gate
outputs). The sums are rebuilt level by level with the Boyar–Peralta distance
heuristic (cancellation allowed), exact tables up to 18 leaves, with random
tie-breaking over many trials. An operand that is needed inverted is produced
for free by flipping the XOR that makes it (and every XOR that reads it), so
no NOT gates remain.

### 3.3 Gate-preserving walk (`walk.py`)

Following the local search in Jain's preprint: pick a random XOR gate and
either re-express it as the XOR of two other existing signals
(resubstitution; if an operand was used only here it dies and a gate is
saved), merge it with an existing gate computing the same function or its
complement, or re-associate a three-term XOR. No move ever adds a gate.
Non-linear gates are never rewritten, only re-fed.

### 3.4 Cells and GE walk (`walk_cells.py`)

`x XOR (s AND y)` equals `MUX(s, x, x XOR y)`. If `x XOR y` already exists
outside the fan-out of the gate, the XOR becomes a MUX, and if every reader of
the AND can be treated this way the AND disappears. The cells walk runs the
same moves as 3.3 but scores states by gate count minus absorbable ANDs (or
the GE equivalent with `--ge`), keeps the best state, and restarts from it
after a number of non-improving steps. Absorptions are then applied for real
and the result re-checked.

### 3.5 Search actually run

- About 930 random bases plus a refinement of the best 93, in plain XOR/AND
  form: best 111 gates; after the walk, 109.
- AND/OR choice on the 30 best bases: best 107 gates after the walk.
- MUX inverter: 84 bases with 3 input maps each, then all 60 maps for the four
  best bases, each with two OR masks and an all-AND control (about 1,500
  builds). Raw builds reach 102–103 gates; the walk reaches 100–101; the
  cells/GE walk reaches 98 cells.

Run time was minutes to tens of minutes per stage on a 16-core (32-thread) desktop, in
pure Python.

## 4. Result

Generator parameters: `--W 189,136 --w 188,12 --v 1,188 --core 30 --ormask 206 --inv mux`,
then `optimize.py` (20 trials), `walk.py` (110 s, seed 81), `walk_cells.py --ge`
(250 s, seed 102).

File: `out/own_best_ge.txt`. As written by the walk it has 56 XOR, 7 XNOR,
19 AND, 5 OR, 2 NAND, 2 NOR, 7 MUX = 98 cells, depth 29, no NOT. After the
free AND→NAND / OR→NOR conversion (`out/ge/`): 42 XOR, 21 XNOR, 21 NAND,
7 NOR, 7 MUX = **191.10 GE**. In the 2-input model it costs 105.

```
c1 = XOR(U3, U7)
c2 = XOR(c1, U6)
c3 = XOR(U6, U5)
c4 = XOR(U2, c3)
c5 = XOR(c4, c2)
c6 = XOR(U4, c3)
c7 = XOR(U0, U2)
c8 = XOR(c7, c6)
c9 = XOR(U6, c8)
c10 = XOR(U7, c9)
c11 = XOR(c5, c10)
c12 = XOR(U1, c4)
c13 = XOR(c12, c11)
c14 = XOR(U2, c13)
c15 = AND(c14, c5)
c16 = OR(c7, c10)
c17 = XOR(c16, c15)
c18 = XOR(U6, c14)
c19 = XOR(c6, c18)
c20 = XOR(c2, c13)
c21 = MUX(c20, c18, c19)
c22 = OR(c18, c2)
c23 = XOR(c22, c21)
c24 = XOR(c23, c17)
c25 = XOR(U0, c13)
c26 = OR(c11, c25)
c27 = XOR(c26, c15)
c28 = OR(U1, c8)
c29 = XOR(c28, c27)
c30 = XOR(c9, c29)
c31 = MUX(c12, c29, c30)
c32 = XOR(c31, U2)
c33 = NOR(c24, c32)
c34 = XOR(U3, c27)
c35 = OR(c19, c13)
c36 = XOR(c35, c22)
c37 = XNOR(c36, c34)
c38 = MUX(U6, c2, c5)
c39 = XOR(c30, c38)
c40 = XNOR(c39, c17)
c41 = NOR(c40, c37)
c42 = XOR(c41, c33)
c43 = MUX(c37, c42, c24)
c44 = AND(c10, c43)
c45 = NAND(c37, c32)
c46 = MUX(c42, c45, c24)
c47 = XOR(c46, c43)
c48 = AND(c11, c47)
c49 = MUX(c40, c42, c32)
c50 = NAND(c40, c24)
c51 = MUX(c42, c50, c32)
c52 = XOR(c51, c49)
c53 = XOR(c43, c52)
c54 = AND(c20, c53)
c55 = AND(c14, c46)
c56 = AND(c7, c43)
c57 = XOR(c56, c55)
c58 = AND(c9, c51)
c59 = XOR(c58, c57)
c60 = AND(U6, c49)
c61 = XOR(c60, c59)
c62 = XOR(c61, c54)
c63 = XOR(c47, c51)
c64 = AND(c13, c63)
c65 = XOR(c64, c62)
c66 = XOR(c65, c48)
S0 = XOR(c66, c44)
c68 = AND(c6, c53)
c69 = AND(c8, c52)
c70 = XOR(c59, c69)
c71 = AND(c19, c63)
c72 = XOR(c71, c70)
S1 = XNOR(c72, c68)
c74 = AND(c5, c46)
c75 = XOR(c63, c53)
c76 = AND(c2, c75)
c77 = XOR(c62, c76)
c78 = XOR(c77, c44)
S2 = XNOR(c78, c74)
c80 = AND(U1, c52)
c81 = AND(c4, c49)
c82 = XOR(c65, c81)
c83 = XOR(c82, c80)
c84 = AND(c18, c75)
c85 = XOR(c84, c83)
c86 = XOR(c68, c85)
S3 = XOR(c86, c57)
S4 = XNOR(c83, S2)
c89 = AND(c12, c51)
c90 = XOR(c81, c89)
S6 = XNOR(c90, c77)
c92 = XOR(S1, S6)
c93 = XOR(S0, c92)
S5 = XOR(c93, c61)
c95 = AND(c25, c47)
c96 = XOR(c95, S4)
c97 = XOR(c96, c70)
S7 = XNOR(c97, c56)
```

Earlier results from the same pipeline, for the record:

| Stage | Model | Gates/cells | GE | Depth | File |
|---|---|---|---|---|---|
| Generator + optimiser | XOR/AND | 111 | 216.07 | 32 | `out/tower_111.txt` |
| + walk | XOR/AND | 109 | 211.41 | 35 | `out/walk_109.txt` |
| + cells walk | cells | 100 | 203.74 | 39 | `out/cells_best_run1.txt` |
| + OR products, MUX inverter | cells | 98 | 191.10 | 29 | `out/own_best_ge.txt` |

None of the XOR/AND results is a record in that model (Jain's 106 and the
101-gate circuits are smaller).

## 5. Verification

Three simulators agree that the circuit computes the S-box on all 256 inputs:

1. `checker.py` — bit-parallel 256-bit truth tables; also reports counts,
   depth, dead gates, use-before-define and double assignment.
2. `checkeroriginal.py` — the original version of the same checker, kept
   unmodified (its comparison table still shows the 2019 figures).
3. `verify2.py` — written separately, evaluates one input at a time and takes
   the S-box from log/antilog tables.

`test_checker.py` runs negative tests on the checker: single-gate operator
flips in a known-good circuit, wrong bit order, missing outputs, a MUX with
swapped branches and others are all rejected.

To check the result yourself:

```
python checker.py out/own_best_ge.txt
python verify2.py out/own_best_ge.txt
python ge.py out/own_best_ge.txt
```

`checker.py` compares each count with a reference: the smallest circuit by
other authors known to it (101 in every model, Calistra Labs). The references
are not proven minima and may go out of date.

## 6. Results derived from other people's circuits

The walk of section 3.4 can be run on any XOR/AND circuit. On the Calistra
Labs circuits (MIT licence) it gives:

| Starting circuit | Result | GE | Depth | File |
|---|---|---|---|---|
| Calistra 105 gates, depth 24 | 97 cells | 192.76 | 26 | `out/cells_97_from_calistra.txt` |
| Calistra 101 gates, depth 35 | 98 cells | 188.44 | 39 | `out/cells_walk/98_calistra_a33_ad7_g101_gd35_xx68_15_s42.txt` |
| Jain 106 gates, depth 24 (Apache-2.0) | 100–101 cells | 196.76 (rewrite only) | 23 | `out/cells/101_jain_sbox106_d24.txt` |

These are the smallest circuits I am aware of in the cells model (97) and
under the GE table (188.44), but they are small improvements to circuits
designed by others, and the credit for the circuits belongs to their authors.
All three were verified by the three simulators.

**The same search on the two older reference circuits** (added 15 December):

| Starting circuit | Before | After |
|---|---|---|
| Boyar–Peralta 113 gates | 113 cells, 220.73 GE | 101 cells, 203.74 GE, depth 33 |
| Maximov–Ekdahl 102, constant-free form (section 2) | 102 cells, 192.44 GE | no change |

- On the Boyar–Peralta circuit the plain walk reaches 110 gates on all eight
  seeds, and the cells walk then reaches 101–102 cells. The 101-cell result
  was verified by the three simulators. It is not included as a file because
  the starting circuit is not redistributed here (section 10).
- On the Maximov–Ekdahl circuit nothing was found: 102 cells on all eight
  seeds of the plain walk (100 s each) and no change in the cells or GE walk
  (two seeds, 150 s each).
- So the search improves every XOR/AND circuit it has been given, mostly by
  introducing multiplexers, and does not improve the one circuit that
  already uses multiplexers and has exhaustively searched linear layers. It
  should not be described as better than their method.

To reproduce: `python to_and.py FILE` turns NAND/NOR gates that feed only
XORs back into AND/OR (free, re-checked) and writes `out/pub/`; then
`python walk.py out/pub/FILE --seconds 100 --seeds 8` and
`python walk_cells.py FILES [--ge]`.

## 7. Why the circuits differ: structure

`anatomy.py` assigns each gate a non-linear level and reports at which level
the norm x^17 and its inverse become linear in the available signals. Findings:

- Every circuit examined is the same tower: 9 products, a GF(16) inverter,
  then about 18 products. Nothing non-tower was found.
- Calistra's 102 is the Boyar–Peralta shape (9 + 5 + 18 ANDs) with a serial
  inverter, hence AND depth 7. Their 101 uses 9 + 7 + 17.
- XORs by position for the depth-4 circuits (before first product | after it |
  inside inverter | after inverter | after last product): this work
  18 | 14 | 1 | 5 | 27; the 97-cell circuit derived from Calistra's 105,
  18 | 14 | 0 | 5 | 25; Maximov–Ekdahl 19 | 12 | 1 | 5 | 27.
- So the gap between this work's own circuit and the 97 is two XORs in the
  output layer plus one cell around the inverter. In our builds an output
  layer of 25 occurs only together with 16 XORs after the first products.
- The inverter in the 97-cell circuit is 8 MUXes reading six signals (the four
  norm bits and two XORs of them); with four inputs it would cost 10 cells
  against 9 for Maximov–Ekdahl's.

## 8. How small can the GF(16) inverter be?

`invsat.py` encodes "is there a circuit of exactly R cells for the GF(16)
inverter?" as a SAT problem (python-sat, CaDiCaL). Two rule sets are used:

- **Generous** (default): a cell is any 2-input Boolean function, or a
  multiplexer with either data input optionally inverted; inverted inputs and
  outputs are free. This is a superset of the real cell library, so a "no"
  answer also holds for the real library.
- **Strict** (`--strict`): only AND, OR, NAND, NOR, XOR, XNOR, MUX, NMUX, and
  each of the four inputs is available in one polarity only.

Results, for the inverter in Maximov and Ekdahl's coordinates (`--fixed`):

| Cells | Rules | Answer |
|---|---|---|
| 4 | generous | no circuit exists |
| 6 | generous | no circuit exists; proof checked by drat-trim |
| 7 | generous | **no circuit exists; proof checked by drat-trim** |
| 8 | strict | exists (below) |
| 9 | strict | exists (the circuit used in this note) |

So in these coordinates the minimum is exactly 8 cells.

**What was checked.** For 7 cells the solver took about 19 minutes and wrote
a DRUP proof of 20,359,915 lines (1.67 GB). drat-trim (M. Heule, MIT)
verified it against the formula in 1,380 s: `s VERIFIED`. Before that, the
checker itself was tested on the 6-cell proof: the genuine proof was
accepted, and it was rejected both with 2,000 lines removed and with one
clause removed from the formula. The proof is too large to host here; the
`proof/` folder has the formula, the checker's output, the SHA-256 of the
proof, and the commands to regenerate and re-check it.

**What this does not show.**

- The checker confirms that the formula has no solution. That the formula
  correctly says "a 7-cell inverter exists" rests on `invsat.py`, which has
  not been reviewed by anyone else. In its favour: the same encoding finds
  circuits at 8 and 9 cells, and those are confirmed correct by direct
  evaluation.
- It is for one coordinate system. With another basis for GF(16), or a
  linear change of coordinates allowed for free, the answer may differ; that
  search (`invsat.py` without `--fixed`) did not finish.
- It is a statement about the inverter alone, not about the S-box.
- Prior work. The closest I found is Feng, Zhao, Ye and Feng, "Optimizing
  AES S-Box Implementation: A SAT-Based Approach with Tower Field
  Representations", Computers, Materials & Continua 83(1), 2025
  (doi 10.32604/cmc.2025.059882). They use SAT to minimise the *area* of the
  same inverter (normal basis, taken from Maximov and Ekdahl) in Nangate
  45 nm, with at most 9 gates and a richer cell set (3- and 4-input cells
  such as AND-OR-INVERT), and report 15.33 GE. Their procedure implies
  minimality in their model, but the text I read reports no unsatisfiability
  result and no proof certificate. So the question here is different (cell
  count, 2-input cells plus MUX, with a checked certificate), and their
  inverter is smaller in area than either one above. I read their text but
  not their tables, which are images.
- Zhang and Huang (ePrint 2023/1721) optimise S-boxes of ciphers such as
  Ascon and RECTANGLE by SAT; going by the abstract it does not treat the
  GF(16) inverter. I did not read it in full, nor Stoffelen (2016).

**The 8-cell circuit.** Inputs x0, x1, x2 plain and n3 = NOT x3; NMUX is an
inverted MUX; outputs y0..y3 equal those of Maximov and Ekdahl's `inv.a`:

```
t0 = XOR(x2, n3)
t1 = NMUX(x0, n3, t0)
t2 = XOR(x1, t1)
t5 = NMUX(n3, t1, t2)
y0 = MUX(x2, t1, t5)
y1 = MUX(t0, t2, x2)
y2 = MUX(x0, x1, t5)
y3 = MUX(t1, t2, x0)
```

It has one cell fewer than the 9-cell inverter but more area: 2 XOR and
6 MUX/NMUX cost 18.64 GE, against 15.65 GE for the 9-cell form used here
(2 NOR, 2 NAND, 1 XOR, 4 MUX). It is not used in any circuit in this note.

A known flaw: in `--fixed` mode `invsat.py` prints the polarity of each
output reversed ("y = t" means NOT t). The encoding is not affected; the
circuit above is the corrected form and was checked on all 16 inputs.

## 9. Limitations

- Size only; depth 29.
- GE is a table, not synthesis. No timing, power or layout claims.
- The search is heuristic and small: about 1,000 bases sampled out of a much
  larger space, and tens of minutes of walking. Nothing here is a lower bound
  for the S-box.
- The literature check was a web search, not a survey. A smaller circuit may
  exist that I did not find.
- All code is pure Python and unoptimised.

## 10. Credits and licences

- Tower-field approach: A. Satoh et al. (2001) and D. Canright (2005), as
  optimised by J. Boyar and R. Peralta: the 113-gate circuit, the
  5-AND GF(16) inverter, the distance heuristic for linear layers.
- A. Maximov and P. Ekdahl, "New Circuit Minimization Techniques for Smaller
  and Faster AES SBoxes", TCHES 2019(4): the multiplexer inverter, the NOR
  trick in the first multiplier, the GE table, the 102-cell reference circuit.
- S. Jain, `gf2m-circuits` (Apache-2.0) and the accompanying 2026 preprint:
  the gate-preserving walk idea and the 106-gate circuit.
- Z. Wei, S. Sun, F. Liu, L. Hu, Z. Zhang, "Technology-Dependent Synthesis
  and Optimization of Circuits for Small S-boxes", IACR Communications in
  Cryptology 1(4) (doi 10.62056/akmpdkp10): the constant-free 10-cell
  inverter cited in section 2.
- Calistra Labs, `verified-constructions` (MIT): the 101–113-gate circuits
  used in sections 2, 6 and 7.
- The "Few Shots" project, pull request 31 (CC0): the 101-gate, depth-44
  circuit from which, according to Calistra Labs' notices, their 101-gate
  circuits are derived. Their notices also credit NIST's `usnistgov/Circuits`
  for the 13-gate GF(16) inversion core in their 102–104-gate circuits.
- Third-party circuits were used as data only; none of their code was run.
- The Boyar–Peralta circuit file `SLP_AES_113.txt` is not redistributed here.
  It is available from the Circuit Minimization Team page
  (https://www.cs.yale.edu/homes/peralta/CircuitStuff/CMT.html); place it in
  `reference/boyar/` to reproduce its row in section 2 and to enable the
  tests in `test_checker.py` that use it (they are skipped otherwise).

## 11. Licence

The code and the circuits produced by it in this repository are released under
the MIT licence (see `LICENSE`). Third-party material under `reference/` keeps
its own licence; the circuits in section 6 are derived from MIT-licensed work
by Calistra Labs and carry that attribution.

## 12. Files

| File | Purpose |
|---|---|
| `out/own_best_ge.txt` | the 98-cell circuit |
| `out/` (other files named in sections 4 and 6) | earlier and derived circuits, and `out/ge/` NAND/NOR forms |
| `baseline.txt`, `make_baseline.py` | a plain 185-gate reference circuit; `test_checker.py` needs `baseline.txt` |
| `checker.py`, `checkeroriginal.py`, `verify2.py`, `test_checker.py` | verification |
| `ge.py` | GE count and NAND/NOR conversion |
| `make_tower.py`, `optimize.py`, `search.py`, `orsearch.py` | generator and search |
| `walk.py`, `walk_cells.py`, `cells_scan.py` | local search |
| `anatomy.py` | structural analysis |
| `invsat.py` | SAT search for the inverter |
| `proof/` | formula, checker output and instructions for the 7-cell impossibility proof (section 8) |
| `to_and.py` | NAND/NOR back to AND/OR, to prepare a circuit for the walk (section 6) |
| `reference/derived/me_102_noconst.txt` | Maximov–Ekdahl's circuit with a constant-free inverter (section 2) |
| `reference/` | third-party circuits converted to the checker's format, with their licences; see `reference/README.md` |
| `docs/HANDOFF.md` | full working log with every run and number (its dates after 13 December are off by one or two days) |
| `convert_ref.py`, `verify.ps1` | format converter for third-party listings; an extra XOR/AND-only simulator in PowerShell |
| `SHA256SUMS` | hashes of every circuit file |
