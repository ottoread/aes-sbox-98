# Handoff: AES S-box gate-count record attempt

Give this file to Claude Code along with `checker.py`, `make_baseline.py`,
`baseline.txt` and `README.md`. Everything below is the state as of 13 Dec 2026.

## 1. The goal and why this problem

Find an open engineering problem that AI could plausibly crack, in the spirit of
recent AI-assisted math results (AlphaEvolve, LLM-guided search on Erdős problems,
kissing numbers, coding-theory tables). The key rule: **pick a problem where any
claimed answer can be checked automatically by a computer**, so no one has to
trust the AI or us.

Chosen problem: **the smallest logic circuit for the AES S-box.**
- AES encrypts most of the world's data; the S-box is the costliest part of
  compact AES hardware (RFID tags, IoT, implants). Fewer gates = smaller,
  cheaper, lower-power chips.
- The record has been pushed down for ~20 years by well-known researchers
  (Canright 2005, Boyar & Peralta, Reyhani-Masoleh 2018, Maximov & Ekdahl 2019,
  Osvik & Canright 2024).
- Checking a claim takes under a second: run all 256 inputs, count gates.

Backup problems considered: sorting-network depth bounds (e.g. 18 channels,
27–28 channels recently improved 14→13), and the CodeTables table of best
known binary linear codes (an LLM-guided search already added 7 records in 2026).

## 2. Records to beat (forward AES S-box, by size)

| Cost model | Gates that count | Record | Holder |
|---|---|---|---|
| cells   | XOR, XNOR, AND, NAND, OR, NOR, MUX (NOT free) | **102**, depth 24 | Maximov & Ekdahl, TCHES 2019(4), "bonus" circuit: 58 XOR, 6 XNOR, 27 NAND, 5 NOR, 6 MUX |
| 2-input | same, MUX counts 2 | **108** | same circuit (this is how Osvik & Canright 2024 count it) |
| xor-and | XOR, XNOR, AND, NAND only | **113**, depth 27 | Boyar & Peralta (81 XOR + 32 AND/NAND) |

Other context:
- Depth is a separate race: record depth 12 (ePrint 2026/726, previously 14). Not our target.
- Osvik & Canright, "A More Compact AES, and More" (ePrint 2024/1076): don't
  publish a standalone S-box; they merge it into the round. Full AES round
  134 bit-ops/byte (vs 139 Maximov–Ekdahl), GF(2^8) inverter 91 ops depth 20,
  whole AES-128 1338 ops/byte. Techniques: tower field GF(((2^2)^2)^2), search
  over 1008 tower bases ranked by Boyar–Peralta SLP, keep tower basis through
  the whole round, merge affine+MixColumns into one 32x32 matrix (392→140 XOR),
  CSE-based nonlinear optimiser. No lower bounds proven; all "smallest" claims
  are vs prior publications. Harder secondary target: AES round < 134 ops/byte.
- Ignore papers claiming "lowest gate count" at 120–150 gates (e.g. a 2026
  Scientific Reports 148-gate design): they only compare against weak baselines.

Sources: Maximov & Ekdahl ePrint 2019/802; Osvik & Canright ePrint 2024/1076;
Boyar's circuits at https://www.cs.yale.edu/homes/peralta/CircuitStuff/CMT.html
(SLP_AES_113.txt = 113-gate forward S-box; AESDEPTH16SIZE125 = depth 16 / 125 gates).

## 3. What has been built (all working)

- `checker.py`: parses a straight-line circuit, simulates all 256 inputs
  bit-parallel, compares to the real AES S-box (built from GF(2^8) inverse +
  affine, spot-checked against FIPS-197), reports gate counts under all three
  cost models, depth, and unused gates. Exit code 0 = correct.
  Format: `t = XOR(a,b)`, XNOR, AND, NAND, OR, NOR, `NOT(a)`, `MUX(s,a,b)`
  (= a if s=0 else b), NMUX; infix `a + b` (XOR) and `a x b` (AND) also work.
  Inputs U0..U7, outputs S0..S7, U0/S0 = MSB (`--lsb-first` to flip).
- Tested against: a single flipped gate, wrong bit order, use-before-define,
  double assignment, overwriting an input, MUX semantics + dead-gate detection.
  All caught/counted correctly.
- `make_baseline.py` → `baseline.txt`: correct tower-field circuit
  (GF((2^4)^2), naive XOR chains, ANF for the GF(16) inverse).
  **185 gates (123 XOR, 4 XNOR, 58 AND), depth 27.** Starting point only.

Not yet done: run the checker on Boyar's real 113-gate file
(the web tool couldn't copy it). **Do this first**: download SLP_AES_113.txt
and confirm the checker says CORRECT and 113. If it fails, it's probably bit
order (try `--lsb-first`) or a syntax variant the parser needs to accept.

## 4. Plan

**Step 1: Validate (an hour).** Check Boyar's 113 circuit (and the depth-16
one) with the checker. Optionally type in the Maximov–Ekdahl bonus circuit
from Appendix D of ePrint 2019/802 and confirm 102. Now the checker is proven
to count the same way the record-holders do.

**Step 2: Classical optimisers (days).** Get the baseline as low as known
methods allow, so the AI starts near the frontier, not at 185.
- Dead-gate removal and constant folding.
- Boyar–Peralta shortest-linear-program heuristic for the top and bottom
  linear layers (biggest win, ~185 → ~120s).
- Search over all tower-field bases (as Osvik & Canright did, 1008 candidates)
  and both polynomial/normal bases at each level.
- Local window rewriting: take small sub-circuits (≤ ~6 inputs), find the
  provably smallest replacement with a SAT solver (e.g. pysat/kissat), splice in.
- Write hot loops in C (the cloud box was only 2 cores; a PC is better).

**Step 3: AI-guided search (weeks).** AlphaEvolve-style loop with the Claude API
(model `claude-fable-5-2`, or a cheaper model for bulk mutations):
- Keep a population of correct circuits (or, better, of *programs that
  generate/optimise circuits*: that's what worked for AlphaEvolve).
- Each round: show the model the best few + their scores + what failed,
  ask for a modification or new idea; run checker; keep improvements.
- Score = gate count under the chosen model, tie-break on depth.
- Log every attempt; set an API budget cap first.
- Target the **2-input (108)** or **xor-and (113)** model first; the
  xor-and model has had no confirmed improvement since Boyar's 113.

**Step 4: If something beats a record.**
1. Re-verify with a second independent simulator (fresh Python or Verilog + iverilog).
2. Make sure the cost model matches the record exactly.
3. Publish circuit + checker on GitHub, write a short ePrint-style note,
   then email the record-holders (Maximov/Ekdahl at Ericsson, Boyar/Peralta).

## 4b. State at end of 13 Dec 2026 (session 1)

Step 1 done. `checker.py` = `checkeroriginal.py` + patch (Boyar header lines
skipped, `a # b` = XNOR, `#` comment only at line start). Confirms Boyar 113
(depth 27), Boyar depth-16/125, baseline 185. `test_checker.py` = negative
tests. `verify.ps1` = independent PowerShell simulator (XOR/XNOR/AND/NOT only).
Maximov–Ekdahl 102 circuit NOT yet typed in / checked.

Step 2 in progress:
- `make_tower.py`: 32-AND generator for any tower basis (9 + BP 5-AND inverter
  + 18), linear parts by Gaussian elimination, 60 inverter fits per basis.
- `optimize.py`: flatten to AND skeleton, rebuild XORs per AND-level with the
  Boyar–Peralta distance heuristic (exact table up to 18 leaves, capped
  distance above that). Boyar's skeleton -> 114. `--method paar` = old greedy.
- `search.py`: parallel random search; log in `out/search_log.csv`.
- Best: `out/tower_113.txt`, 113 gates + **2 NOT**, depth 33
  (`--W 7,127 --w 80,92 --v 189,188 --core 6`). Not a clean tie with Boyar
  (no NOTs, depth 27) and built from their own inverter + heuristic.

Next: (1) remove the NOTs (fold into XNOR, or push inversion through XOR
consumers); (2) more trials on the best ~50 bases in the log, then a longer
search; (3) exact distance for the middle stages; (4) depth as tie-break;
(5) SAT window rewriting; (6) NAND/NOR/MUX for the 102/108 models.
Environment: Python 3.13 at %LOCALAPPDATA%\Programs\Python\Python313
(not on PATH in old shells); no C compiler, no numpy; 32 cores.

## 4c. State on 14 Dec 2026 (session 2)

- `optimize.py`: output inversions are now folded into XNORs (producer flips,
  every XOR consumer flips back), so no NOT gates. Score = (gates, NOTs, depth).
- `search.py --refine K --trials T` re-runs the K best bases in the log.
- **`out/tower_111.txt`: 111 gates (72 XOR, 7 XNOR, 32 AND), no NOT, depth 32.**
  `--W 7,127 --w 80,92 --v 189,188 --core 6`, refine seed 5000, 40 trials.
  Verified CORRECT by checker.py, checkeroriginal.py and verify.ps1.
  Two below Boyar–Peralta's 113 in the XOR/XNOR/AND model; deeper (32 vs 27).
- Quick web search found no published XOR/XNOR/AND-only forward S-box below
  113. NOT a proper literature check yet: do one before any claim (Step 4).
- Still open: longer search (one basis went 113 -> 111 just from more trials),
  exact distance in middle stages, depth, SAT rewriting, NAND/NOR/MUX models,
  Maximov–Ekdahl 102 circuit not yet checked.

## 4d. The real frontier (found 14 Dec 2026): our 111 is NOT a record

XOR/XNOR/AND model, forward S-box, all re-verified here with checker.py and
verify.ps1 (converted by `convert_ref.py` into `reference/converted/`):
- **106 gates** depth 24 (34 AND) and depth 34 (32 AND): Swapnil Jain,
  preprint Oct 2026, github.com/Swapnil-jain/gf2m-circuits (copy in
  `reference/gf2m-circuits/`; paper PDF in its `papers/`). Not peer-reviewed.
- **110 gates** depth 22: NIST circuit-complexity team, usnistgov/Circuits,
  added 2026. So the published bar was already 110, not 113.
- Inverse S-box: 109 (Jain), 112 (NIST).

Jain's method is ours plus one step: rebuild the Boyar–Peralta layout in
244,800 representations, cost linear layers with Paar/BP/RNBP (raw best 111,
same as ours), then a **gate-preserving random walk** (resubstitution: re-express
a gate as XOR of two other non-descendant signals; re-association of fan-out-1
XOR pairs; dead gates kept as reusable tombstones). Walks took raw 111–112
builds to 106; 288 builds walked, 38 hit 106, none lower. Window SAT gave only
113 -> 112. Search code not released.
What they say they did NOT try: "class A" sets of 9 product forms (15 of 25
sets; BP's is class B), an exact-synthesis GF(16) inverter, a norm with fewer
than 9 products, translating to NAND/NOR/MUX.

Next: (1) write the walk and run it on our best builds and on their 106;
(2) check which form-set class our Karatsuba forms are, and build the others;
(3) only then consider the NAND/NOR/MUX model (record 102).

## 4e. Walk built (14 Dec 2026): best is now 109

- `walk.py`: resubstitution + merge + re-association, never adds a gate,
  XOR/XNOR/AND only, ~40k steps/s per core, re-checks its output.
  Calibration (10 seeds, 60 s): Boyar 113 -> 110 every time (paper's plateau),
  Jain 106 -> 106, our 111 -> 109.
- `search.py --keep N` saves every build with <= N gates to `out/builds/`.
- 49 builds (111–117 raw) x 2 seeds x 100 s: 109 x8, 110 x14, 111 x29,
  112 x32, 113 x12, 114 x3. Raw size predicts walked size poorly
  (a 117 and a 116 reached 109). Log: `out/walk_run1.log`.
- **`out/walk_109.txt`: 109 gates (72 XOR, 5 XNOR, 32 AND), no NOT, depth 35.**
  Verified by checker.py, checkeroriginal.py, verify.ps1. Below NIST's 110,
  3 above Jain's 106.
- Gap to 106, likely causes: only 49 starting builds (Jain walked 288 picked
  from 244,800); no "tombstone" reuse of dead gates in our walk; walks are
  short (100 s). Next: longer random search keeping <= 118, walk them all;
  add tombstones; then class-A form sets / other inverters for 105.

## 4f. Cells model (NAND/NOR/MUX allowed, MUX = 1): first scan, 14 Dec 2026

Note: Jain's 106 also beats the 2-input record (108); only the cells record
(Maximov–Ekdahl 102, depth 24) was standing. checker.py's RECORDS table still
says 108 for 2-input: stale.

`cells_scan.py`: for each gate g, if ONE cell (AND/NAND/OR/NOR/XOR/XNOR/MUX/
NMUX, no NOT) over signals outside g's private cone reproduces g, the cone is
replaced. Greedy, largest saving first. Nearly all hits are
`x XOR (s AND y)` -> `MUX(s, x, x^y)` where x^y already exists.
`verify2.py`: independent per-input simulator for all gate types.

Results (all verified by checker.py, checkeroriginal.py, verify2.py; 0 NOT):
- **`out/cells/101_jain_sbox106_d24.txt`: 101 cells** (64 XOR, 3 XNOR, 29 AND,
  5 MUX), depth 23. One below Maximov–Ekdahl's 102/24. It is Jain's 106/24
  circuit (Apache-2.0, must be credited) plus five MUX substitutions.
- **`out/cells/102_walk_109.txt`: 102 cells** (65 XOR, 5 XNOR, 26 AND, 6 MUX),
  depth 32. Entirely our pipeline. Ties 102, deeper.
- Jain 106/34 -> 104; NIST 110 -> 109; our 118 walked circuits -> 102..112
  (`out/cells_run1.log`).

Before any claim: (1) type in and check Maximov–Ekdahl's 102 so the cell
counting is proven identical (they list NOT separately: keep 0 NOT);
(2) literature check for sub-102 cells-model circuits since 2019;
(3) this was one greedy pass: put the MUX/OR moves inside the walk with cells
scoring, and run it on many builds, to get below 101 from our own circuits.

## 4g. Cells walk (14 Dec 2026): 100 cells from our own pipeline

- `walk_cells.py`: walks the XOR/AND circuit with walk.py's moves, scoring
  gates minus ANDs a MUX can absorb (AND whose every user is `x XOR m` with
  `x^y` or `x^s` already present). Jumps back to the best state after
  `--patience` non-improving moves. `to_cells()` applies the absorptions
  (including ANDs with several users), then `cells_scan.rewrite`, then checks.
- 118 walked circuits x 110 s: cells 100 x1, 101 x6, 102 x24, 103 x13, ...
  (`out/cells_walk_run1.log`, circuits in `out/cells_walk/`).
- **`out/cells_best_run1.txt`: 100 cells** (62 XOR, 4 XNOR, 22 AND, 12 MUX),
  0 NOT, depth 39; 2-input cost 112. Chain: make_tower -> optimize ->
  walk (117 -> 110) -> walk_cells. No third-party circuit involved.
  Verified by checker.py, checkeroriginal.py, verify2.py.
- Our 109 (`out/walk_109.txt`) -> 101 cells directly via `to_cells`.
- Against Maximov–Ekdahl 102/24: two fewer cells, but 15 levels deeper and
  12 MUXes against their 6. Same open items as 4f: their 102 not yet checked
  here, no literature check for the cells model, single short run.

## 4h. Checks before any claim (14 Dec 2026, later)

- **Maximov–Ekdahl 102 verified.** Transcribed from TCHES 2019(4) App. D.5
  (PDF from tches.iacr.org; eprint blocks scripted download) into
  `reference/maximov-ekdahl/forward_bonus_102.txt`. CORRECT, depth 24,
  58 XOR + 6 XNOR + 27 NAND + 5 NOR + 6 MUX. Our checkers count it exactly
  as they do (file shows 103 because of one helper gate making the constant 1:
  two of their six MUXes have a constant-1 input, counted as MUX cells).
  Their MUX(s,a,b) picks a when s=1; checker's picks a when s=0.
- **XOR/XNOR/AND frontier is 101, not 106.** calistra-labs/verified-
  constructions (MIT; copy in `reference/calistra/`, converted to
  `reference/converted/calistra_*.txt`, all 11 verified here): 101 gates
  depth 35 (33 AND), 102/27 (32 AND), 104/25, 105/24, 106/21, 107/19 ...
  It cites few-shots/few-shots PR #31 (101 gates, depth 44, 29 Oct 2026), not
  fetched. So best known in the cells model before us was 101, and our own
  XOR/AND best (109) is 8 behind in that model.
- **walk_cells on public circuits** (150 s, 2 seeds): Calistra 105/24 -> **97
  cells, depth 26** (`out/cells_97_from_calistra.txt`: 58 XOR, 4 XNOR, 25 AND,
  10 MUX, 0 NOT; verified x3); Calistra 104/28 -> 97; 102/27 -> 98;
  101/35 -> 98; Jain 106 -> 100. These are derivatives: credit the source.
- Own pipeline: 100 cells stands (`out/cells_best_run1.txt`); longer walks on
  the 31 best (`out/cells_walk_run2.log`) had found only 101s when last read.
- Not done: Yosys/GE area measurement (needs installing Yosys + a cell
  library); a proper literature survey; few-shots PR #31 itself.
- Lesson: cells result tracks the quality of the XOR/AND start. Getting our
  own XOR/AND circuits from 109 toward 102–105 is the way to an own-pipeline
  97 or lower.

## 4i. Area in GE (14 Dec 2026)

Maximov–Ekdahl's "195 GE" is not a synthesis result: it is a weighted gate
count with a fixed table (Samsung STD90: NAND/NOR 1.00, AND/OR 1.33,
XOR/XNOR/MUX/NMUX 2.33, NOT 0.67). `ge.py` applies that table after turning
every AND that feeds only XORs into a NAND (users flipped, free, re-checked).
It reproduces their numbers exactly (forward bonus 195.10, Boyar 113 = 220.73).
Their separate synthesis figures use a commercial GF 22nm library.

| circuit | cells | GE | depth |
|---|---|---|---|
| Calistra 101 + our walk (`out/cells_walk/98_calistra_a33_ad7_g101..._s42.txt`) | 98 | 188.44 | 39 |
| Calistra 101/35 as published (XOR/AND only) | 101 | 191.44 | 35 |
| Calistra 105/24 + our walk (`out/cells_97_from_calistra.txt`) | 97 | 192.76 | 26 |
| Maximov–Ekdahl 102 | 102 | 195.10 | 24 |
| Calistra 102/27 as published | 102 | 195.10 | 27 |
| Jain 106/24 + our rewrite | 101 | 196.76 | 23 |
| own pipeline (`out/cells_best_run1.txt`) | 100 | 203.74 | 39 |

So: a MUX costs the same GE as an XOR, and absorbing an AND saves only 1.0 GE.
Our own 100-cell circuit is LARGER in GE than Maximov–Ekdahl's. Calistra's
published 101-gate circuit already beats 195 GE with no MUX at all.
Converted circuits are in `out/ge/`.
Yosys not installed: winget has no package; only the large OSS CAD Suite
would do it, and it would measure a different (open) library anyway.
Run 2 (31 best own circuits, 2 seeds, 250 s; `out/cells_walk_run2.log`)
finished: cells 100 x3, 101 x9, 102 x46, 103 x4. No 99. Best own-pipeline is
still 100, now also at depth 31 (`out/cells_walk/100_109_112_s7000_s12_s31.txt`).

## 4j. GE-scored walk and AND/OR generator (14 Dec 2026, evening)

- `walk_cells.py --ge` scores 2.33 x (XOR-type) + ANDs - absorbed. On
  Calistra's 101 it gives the same 188.44 GE as the cells walk: no gain.
- `make_tower.py --ormask M`: first-layer product i is OR instead of AND when
  bit i is set (a OR b = ab ^ a ^ b absorbs linear terms of the norm).
  `or_masks()` ranks all 512 masks by a cheap proxy. `orsearch.py` builds the
  best masks for the top bases in the log -> `out/builds_or/`.
  walk.py / walk_cells.py / ge.py now carry OR (-> NOR where free).
- 30 bases x (3 best masks + all-AND control), 30 trials: best OR mask saves
  0–6 gates per basis vs control (27 of 30 improve); best raw 110 vs 112.
- Walked (68 builds <= 114, 110 s): 107 x5, 108 x8, 109 x13 ... (with OR
  gates, so 2-input/cells models only). Then `walk_cells --ge` (130 s):
  cells 100 x1, 101 x6, 102 x12 ...; best GE **199.75**
  (`out/ge_best_own.txt`: 50 XOR, 19 XNOR, 18 NAND, 1 AND, 8 NOR, 5 MUX =
  101 cells, depth 38; verified x3). Logs: `out/orsearch_run1.log`,
  `out/walk_run_or.log`, `out/ge_walk_run_or.log`.
- Own-pipeline standing: cells 100, GE 199.75 (was 201.41). Still 4.65 GE
  above Maximov–Ekdahl's 195.10 and 11 above Calistra-based 188.44.
  OR products cannot be absorbed by a MUX, so the two tricks compete.
- Not tried: OR/NOR in the 18 bottom products; Maximov–Ekdahl's 9-cell MUX
  inverter (vs our 16-gate one); how Calistra/Few Shots reach 101 in XOR/AND.

## 4k. MUX inverter in the generator (14 Dec 2026, night)

- `make_tower.py --inv mux`: Maximov–Ekdahl's 9-cell GF(16) inverter (their
  inv.a), rearranged to read NOT x0, x1, NOT x2, x3 so it needs no constant:
  2 NOR, 2 NAND, 1 XOR, 4 MUX (`mux_gates`). 60 valid input maps in every
  basis tried. CREDIT: the inverter and the OR/NOR idea are theirs.
- `optimize.py`: an inverted operand is now made free by flipping the
  producing XOR (and its XOR readers; MUX selects swap data) -> 0 NOT.
- `walk.py` / `walk_cells.py` carry NAND/NOR/MUX/NMUX as fixed gates
  (third operand in `Net.c`). `orsearch.py --inv mux --cores K` -> `out/builds_mux/`.
- Search (24 bases x 3 maps x (2 OR masks + all-AND), 25 trials): raw builds
  103 x5, 104 x8, 105 x16 ... (all-AND control best 105).
- walk.py 110 s on the 88 builds <= 107: 101 x2, 102 x8, 103 x17 ...
- walk_cells --ge 130 s on the best 62: cells 99 x4, 100 x4, 101 x16 ...;
  GE 192.10 best, 12 circuits <= 195.10.
- **Own-pipeline best: `out/own_best_ge.txt` = 99 cells, 192.10 GE, depth 30,
  0 NOT** (43 XOR, 21 XNOR, 23 NAND, 6 NOR, 6 MUX after ge.py's free
  conversion; `out/ge/own_best_ge.txt`). Verified CORRECT by checker.py,
  checkeroriginal.py, verify2.py. Params: basis rank 8, core 35, ormask 180
  (see header of `out/builds_mux/104_b8_c35_m180.txt`).
- Standing: beats Maximov–Ekdahl 102 on cells (99 vs 102) and GE (192.10 vs
  195.10), loses on depth (30 vs 24). Calistra-derived circuits are still
  ahead: 97 cells / 192.76 GE and 98 cells / 188.44 GE.
- Logs: `out/muxsearch_run1.log`, `out/walk_run_mux.log`, `out/ge_walk_run_mux.log`.
- Next ideas: more bases/maps/masks and longer walks (only 24 bases tried);
  OR/NOR in the 18 bottom products; same search scored for depth.

## 4l. Wider MUX-inverter search (15 Dec 2026)

- `orsearch.py --skip N` added. Bases 24–83 built (540 more builds, 20
  trials): nothing below raw 103. walk.py on the best 93: 101 x4, 102 x13.
- Long GE walk (31 smallest walked circuits, 2 seeds, 250 s, patience 120):
  cells 98 x2, 99 x8, 100 x18; GE 191.10 x2, 192.x x4; 48 of 62 <= 195.10.
- **Own-pipeline best is now `out/own_best_ge.txt` = 98 cells, 191.10 GE,
  depth 29, 0 NOT** (42 XOR, 21 XNOR, 21 NAND, 7 NOR, 7 MUX after ge.py;
  NAND form in `out/ge/own_best_run2_1.txt`). Verified x3. From
  `out/builds_mux/104_b34_c30_m206.txt` (its header has the parameters).
  The earlier 99 / 192.10 file was overwritten by this one.
- Still behind Calistra 101 + walk on GE (188.44), level on cells with it
  (98), one cell behind Calistra 105 + walk (97).
- Widening bases added circuits at the frontier but did not move it; the
  longer walk did (99 -> 98). Logs: `out/muxsearch_run2.log`, `run3`,
  `out/walk_run_mux2.log`, `out/ge_walk_run_mux2.log`.

## 4m. Deep search on the four best bases (15 Dec 2026) — no new best

- `orsearch.py --ranks 34,8` and `--ranks 21,0` with `--cores 60` (all
  inverter maps, 2 OR masks + control, 20 trials; 720 builds). Raw floor
  unchanged (one 102, eleven+ 103).
- walk.py on the 93 unwalked builds <= 104: **100 gates x2** (new low, was
  101), 101 x41, 102 x31, 103 x19.
- Long GE walk (31 smallest, 2 seeds, 250 s): cells 99 x2, 100 x24, 101 x36;
  best GE 191.77. The 100-gate circuits allow NO MUX absorption (100 gates ->
  100 cells), so they end worse than the 101-gate start that gave 98.
- Own-pipeline best unchanged: `out/own_best_ge.txt`, 98 cells, 191.10 GE.
- Reading: fewer XORs and MUX absorption compete; the walk at this size is
  saturated. A headline needs a structural change, not more compute:
  exact/SAT linear-layer synthesis, or a different multiplier sharing.
- Logs: `out/muxsearch_run4.log`, `run5`, `out/walk_run_mux3.log`,
  `out/ge_walk_run_mux3.log`.

## 4n. Anatomy of Calistra's circuits (15 Dec 2026)

`anatomy.py file... [--ands]`: per non-linear level, counts of non-linear
gates and XORs, and at which level x^17 (N16), x^-17 (I16), x^85 (N4), the
outputs become linear in the signals.

- Every circuit examined (Calistra 101/102/105, Boyar 113, Jain 106, M–E 102,
  ours) is the same tower: 9 products of input forms -> norm x^17 complete at
  level 1 -> GF(16) inverse -> products (input form x inverse bit) -> outputs.
  Nothing non-tower anywhere.
- Calistra 102 (32 AND) = Boyar–Peralta shape exactly: 9 + 5 + 18, serial
  5-AND inverter (inverse bits appear one per level, hence AND depth 7); the
  bottom products start as soon as each inverse bit exists.
- Calistra 101 (33 AND) = 9 + 7 + 17: two extra inverter-side ANDs buy one
  fewer bottom product and fewer XORs. No GF(4) norm appears in either.
- Calistra 105/24, Jain 106 = depth-4 version: 9 + 6 (2+4, GF(4) tower
  inverter) + 18.
- XORs per level (before first AND | after level 1 | ... | after last):
  Calistra 101: 17|13|2|1|1|5|7|22 = 68;  Calistra 102: 18|13|2|3|1|3|7|23 = 70;
  Boyar 113: 23|16|2|5|3|6|26;  our walk_109: 19|18|2|3|4|6|25 = 77;
  Calistra 105: 18|16|4|9|25 = 72;  M–E: 19|12|1|5|27 = 64;
  our 100-gate mux circuit: 18|14|1|5|27 = 65.
- KEY: `out/cells_97_from_calistra.txt` has profile 18|14|0|5|25 with
  25 AND + 10 MUX: i.e. 9 + **8-cell inverter with no XOR** + 18, bottom 25.
  Our walk turned their 6-AND inverter into an 8-cell MUX inverter (ours/M–E's
  is 9 cells). Ours vs that: 18+9+14+9+5+18+27 = 100 vs 18+9+14+8+5+18+25 = 97.
  The whole gap is 1 cell in the inverter and 2 XORs in the bottom layer.
- Our own builds do reach bottom 25, but only with level-1 = 16 (profile
  19|16|1|5|25 is the most common walked one); 14 and 25 together never.
- Next: (a) extract the 8-cell inverter from the 97 and add it as
  `--inv mux8`; (b) recover Calistra 105's basis from its 18 input forms and
  see what our generator makes of it; (c) basis search with a proxy that
  scores level-1 and bottom layers together (only ~1000 bases ever sampled).

## 4o. Is the smallest GF(16) inverter known? (15 Dec 2026)

- Literature check (4 web searches, not exhaustive): found NO published
  proven minimum cell count for the GF(16) inverter in a NAND/NOR/XOR/MUX
  gate set. Known: multiplicative complexity 5 ANDs (Boyar–Peralta); B–P say
  optimal circuits are intractable in general and that NANDs save 2 gates in
  their inverter; Stoffelen 2016 / Zhang–Huang 2023 do SAT-optimal 4/5-bit
  cipher S-boxes (tables not checked for GF(16) inversion); M–E do not claim
  their 9-cell inverter is minimal. So a SAT proof would probably be new, but
  check the Stoffelen and Zhang–Huang tables before saying so.
- CORRECTION to 4n: the "8-cell inverter" in `out/cells_97_from_calistra.txt`
  is 8 MUXes reading SIX signals (4 norm bits + 2 XORs of them). With exactly
  4 inputs it is 10 cells; M–E's is 9 with 4 inputs (two inverted). GE: 8 MUX
  = 18.64 vs M–E 15.65. Which is "smaller" depends on the rules: whether
  input XORs are free/shared, and cells vs GE.
- Rules a proof must fix: gate set + cost; inverted inputs/outputs free?;
  linear input/output maps free? (60 input maps per basis all give a linear
  image of the inverse); inputs = 4 bits or any linear forms.
- No SAT solver installed. `pip install python-sat` would be the route.

## 4p. SAT exact synthesis of the GF(16) inverter (in progress)

- `pip install python-sat` done (pysat 1.9). `invsat.py R [--fixed] [--proof F]`
  asks: is there an R-cell circuit? Generous gate set (any 2-input function,
  or MUX with either data input inverted; free input/output inversion), so
  UNSAT is strong but a SAT answer may use non-library cells.
  `--fixed` = M–E inv.a function in its own coordinates; default = any
  invertible linear map on inputs and outputs free (every basis).
- Fixed coordinates: R=4 UNSAT (0 s), R=6 UNSAT (2 s), **R=7 UNSAT (1111 s)**,
  R=9 SAT (19 s). DRUP proof for R=7: `out/sat/fixed7.drup` (1.67 GB, formula
  in `fixed7.drup.cnf`); not yet checked by an independent proof checker.
- R=8 fixed: the decisive run (8 or 9 is the minimum). Was killed when the
  session ended; restarted, expect hours. Log `out/sat/fixed8.log`.
- Free coordinates: R=6 did not finish in >20 min. Needs symmetry breaking
  before 7/8 are realistic.
- Background runs die if the app session ends; for long ones use a terminal.

## 4q. SAT results on the inverter (13 Dec 2026, 21:10)

- `invsat.py --strict`: library cells only (AND/OR/NAND/NOR/XOR/XNOR/MUX/NMUX),
  each input in one polarity, free output inversion.
- Fixed (M–E) coordinates: R=7 UNSAT under the GENEROUS rules (1111 s, DRUP
  proof `out/sat/fixed7.drup`, unchecked); R=8 SAT generous (432 s);
  **R=8 SAT strict (707 s)**; R=9 SAT strict (810 s).
  => in these coordinates the inverter needs EXACTLY 8 cells.
- The strict 8-cell inverter (`out/sat/strict8.log`), reading x0, x1, x2 and
  n3 = NOT x3; NMUX(s,a,b) = NOT(a if s=0 else b):
    t0 = XOR(x2, n3)        t1 = NMUX(x0, n3, t0)   t2 = XOR(x1, t1)
    t5 = NMUX(n3, t1, t2)
    y0 = MUX(x2, t1, t5)    y1 = MUX(t0, t2, x2)
    y2 = MUX(x0, x1, t5)    y3 = MUX(t1, t2, x0)   (same y as make_tower.core_mux)
  Re-verified by direct truth-table evaluation (True). 2 XOR + 2 NMUX + 4 MUX
  = 18.64 GE, vs 15.65 GE for the 9-cell one: fewer cells, MORE area.
  BUG NOTE: in `--fixed` mode invsat.py prints output polarity reversed
  ("y = t" means NOT t and vice versa); the encoding itself is consistent,
  only the printout is wrong. The form above is the corrected one.
- Any-basis R=6 (pid 22852): no answer after 45 min; lost at the PC restart.
  Better plan if resumed: loop over input bases up to symmetry outside the
  solver, outputs free inside.
- Not done: add the 8-cell inverter to make_tower (`--inv mux8`) and rerun the
  search (would target cells, not GE); independent check of the DRUP proof;
  GE-minimal inverter search.

## 4r. Wei et al. reconciled (15 Dec 2026)

Wei, Sun, Liu, Hu, Zhang, "Technology-Dependent Synthesis and Optimization of
Circuits for Small S-boxes", IACR Communications in Cryptology 1(4),
doi 10.62056/akmpdkp10. Read from the PDF text.
- They optimise 3/4-bit S-boxes per cell library; for AES ONLY the 4-bit
  inverter of M–E's tower (LUT 0,c,8,4,3,a,7,6,2,d,5,e,1,9,b,f). No full
  AES S-box circuit or total is printed; "lightest AES S-box" is by
  substitution into M–E.
- Same GE table as ours (STD90/MDL90 350nm; NAND/NOR 1.00, MUX 2.33).
- Their inverter: 1 NOR + 4 NAND + 1 XNOR + 4 MUX = 10 cells, 16.65 GE.
  M–E's as they print it: NAND + NOR + XNOR + 6 MUX (two with constant 1)
  = 9 cells, 18.31 GE. Both re-evaluated here: both match the LUT.
- Our `make_tower.core_mux` is the same function (equal to the LUT under a
  relabelling of inputs/outputs).
- Our form (2 NOR, 2 NAND, 1 XOR, 4 MUX, two inputs read inverted) = 9 cells,
  15.65 GE: 1.00 GE below Wei's, IF inverted inputs are free. They are free
  inside our S-box (0 NOT gates, XOR->XNOR upstream). As a standalone block
  with plain inputs it needs 2 NOT (+1.34) = 16.99 GE, i.e. worse than Wei's.
- Implied full S-box for Wei: M–E 195.10 - 1.66 = 193.44 GE, 103 cells.
  Ours 191.10 GE / 98 cells; Calistra-derived 188.44 GE.
- SAT 8-cell inverter: 18.64 GE (worse than all three on area).

## 4s. Real-library area: Yosys + Nangate 45nm (15 Dec 2026)

- `pip install yowasp-yosys` (Yosys 0.71). Liberty file from
  OpenROAD-flow-scripts: `reference/nangate45/NangateOpenCellLibrary_typical.lib`
  (6.7 MB; Nangate copyright header, check its licence before redistributing).
- `synth_area.py files... [--keep DIR]`: "direct" = each gate -> its cell
  (after ge.to_nand; NMUX = MUX2+INV), "yosys" = `synth -flatten; abc -liberty`.
  Nangate45 GE (NAND2 = 0.798 um^2): INV 0.67, NOR2 1.00, AND2/OR2 1.33,
  **XOR2/XNOR2 2.00, MUX2 2.33** (so MUX is dearer than XOR here).
- `reference/derived/me_with_wei_inverter.txt`: M–E 102 with Wei's inverter;
  checker CORRECT, 103 cells, 193.44 GE on the M–E table (as predicted).

| circuit | cells | M–E table | direct N45 | yosys default | abc area script |
|---|---|---|---|---|---|
| Calistra 101 + our walk | 98 | 188.44 | 167.00 | 192.00 | 177.00 |
| Calistra 101 published | 101 | 191.44 | 169.00 | 188.67 | 174.67 |
| own pipeline | 98 | 191.10 | 170.33 | 210.67 | 184.33 |
| M–E + Wei inverter | 103 | 193.44 | 172.33 | 194.00 | 180.00 |
| Calistra 105 + our walk | 97 | 192.76 | 172.33 | 187.00 | – |
| M–E 102 | 102 | 195.10 | 174.00 | 200.33 | 181.00 |
| Jain 106 | 106 | 201.76 | 178.00 | 192.33 | – |
| Boyar 113 | 113 | 220.73 | 194.00 | 210.00 | – |

- Direct mapping: same order as the M–E table except that Calistra's
  published XOR/AND 101 now beats our own circuit (MUX costs more than XOR).
  Own still beats M–E (by 3.67 GE) and M–E+Wei (by 2.00).
- Yosys/ABC ALWAYS gives more area than direct mapping: ABC converts to an
  AND-inverter graph and loses the XOR/MUX structure. Under it our own
  circuit is the WORST of the modern ones (210.67 default, 184.33 with an
  area script vs M–E 181.00). So: we win on cell count and on direct cell
  mapping, we do NOT win under open-source resynthesis. No commercial-tool
  result exists for any of these from us.
- Logs: `out/synth_run1.log`, Verilog and Yosys logs in `out/synth/`.

## 4t. Nangate-scored walk (15 Dec 2026) — no gain

- `ge.py --table n45` and `walk_cells.py --n45` (XOR/XNOR 2.00, MUX 2.33,
  NAND/NOR 1.00, NMUX 3.00; AND absorbed only if it feeds <= 3 XORs; NMUX
  feeding only XORs becomes MUX for free). Output `out/n45_walk/`.
  ge.py n45 figures match synth_area.py direct mapping.
- Run: 62 smallest walked mux builds, 200 s, patience 120
  (`out/n45_walk_run1.log`): best 170.31 x2, 170.32 x2; 9 runs in the 170s,
  nothing below. Identical to the existing best (`out/own_best_ge.txt`,
  170.31 direct N45). Targets 169.00 / 167.00 NOT reached.
- The 100-gate, 4-MUX circuits score 170.32: two different shapes, same
  area. Re-scoring alone does not help; agreed with the user to stop here.
- Final standing (own pipeline): 98 cells; 191.10 GE (M–E table);
  170.31 GE direct Nangate45; behind Calistra 101 published (169.00) and
  Calistra 101 + our walk (167.00) on Nangate, ahead of M–E (174.00) and
  M–E + Wei inverter (172.33).

## 4u. The 7-cell proof is CHECKED (15 Dec 2026)

- Compiler: `winget install BrechtSanders.WinLibs.POSIX.UCRT` (GCC 16.2, user
  scope, no restart); gcc.exe under
  `%LOCALAPPDATA%\Microsoft\WinGet\Packages\BrechtSanders.WinLibs.POSIX.UCRT_*\mingw64\bin`.
  (So the "no C compiler" note in section 4b is out of date.)
- drat-trim source (Heule, MIT) in `reference/drat-trim/`. Windows build from
  `out/sat/tools/drat-trim-win64.c`: mechanical port, every `long` ->
  `long long` and %li/%ld/%lu formats widened (32-bit long on Windows);
  compiled with `-O2 -Dgetc_unlocked=_getc_nolock`.
- Checker tests on the 6-cell proof: genuine -> VERIFIED; proof with 2000
  lines cut -> NOT VERIFIED; formula minus one clause -> NOT VERIFIED.
- **`out/sat/fixed7.drup` against `fixed7.drup.cnf`: s VERIFIED** (1380 s;
  6419 of 8913 clauses and 5.29M of 10.26M lemmas in the core). Log
  `out/sat/fixed7.check.log`. R=6 also VERIFIED (`fixed6.drup`).
- Claim now supported: in M–E's coordinates, no circuit of 7 cells (any
  2-input function, or MUX with either data input inverted; free input and
  output inversion) computes the GF(16) inverter; an 8-cell circuit of real
  library cells exists (4q). Remaining trust: that invsat.py's encoding
  means what it says (it finds correct circuits at 8 and 9; not reviewed by
  anyone else). Still open: other bases.

## 4v. Our search on Maximov–Ekdahl's 102 and Boyar's 113 (15 Dec 2026, side session)

- `reference/derived/me_102_noconst.txt`: M–E 102 with inv.a rewritten
  without constants (X0, X2 produced inverted; 2 constant MUXes -> 2 NANDs).
  Checker CORRECT, 102 cells, **192.44 GE** (M–E table), **171.32** (N45).
  No search involved. Against THIS version our own circuit leads by only
  1.34 GE (191.10) and 1.01 GE (170.31).
- Inputs prepared in `out/pub/` (NAND/NOR feeding XORs turned back into
  AND/OR so the walk sees absorbable ANDs).
- walk.py, 8 seeds, 100 s (`out/pub_walk_run1.log`): M–E 102 -> 102,
  M–E+Wei 103 -> 103, Boyar 113 -> 110 (all seeds).
- walk_cells in cells / --ge / --n45 modes, 2 seeds, 150 s
  (`out/pub_cells_run1.log`):
  M–E 102: no change in any mode (102 cells, 192.44, 171.32).
  M–E + Wei: no change (103, 193.44, 172.32).
  Boyar 113: 113 -> **101 cells / 203.74 GE / 180.97 N45**
  (`out/n45_walk/180.97_110_SLP_AES_113_s302_s312.txt`, verified x3); also
  102 cells / 205.74 at depth 29. From 220.73 GE / 194.00 N45.
- Reading: the search improves every XOR/AND circuit it has been given
  (Boyar, Jain, Calistra, ours) and finds NOTHING on M–E's, which already
  uses MUXes and exhaustively searched linear layers.

## 5. Honest expectations

Strong groups with SAT solvers have worked on this for 20 years, so beating
102/113 is a long shot. Worthwhile intermediate wins: a fully open,
reproducible pipeline that reaches ~115 automatically; a new record for a
different cipher's S-box (SM4, Camellia, SNOW, Saturnin — less competed); or
a record for the inverse/combined AES S-box. Any of those is a real, checkable result.
