# Proof that the GF(16) inverter needs more than 7 cells

Claim (README section 8): in Maximov and Ekdahl's coordinates, no circuit of
7 cells computes the GF(16) inverter, where a cell is any 2-input Boolean
function or a multiplexer with either data input optionally inverted, and
inverted inputs and outputs are free. The same for 6 cells.

| File | What it is |
|---|---|
| `fixed7.cnf` | the formula for 7 cells: 756 variables, 8,913 clauses, as written by `invsat.py` |
| `fixed6.cnf` | the formula for 6 cells: 7,335 clauses |
| `fixed7.check.txt` | drat-trim's output on the 7-cell proof, ending `s VERIFIED` |
| `drat-trim-win64.c` | the checker source as compiled on Windows (see below) |
| `LICENSE-drat-trim` | drat-trim's licence (MIT; Marijn Heule and Nathan Wetzler) |

The proof itself is not here: it is 1.67 GB (20,359,915 lines, DRUP text
format). SHA-256 of the file that was checked:
`6b55b3b1f6ec935397906f052de9d8e55f9f22e698549108eed852354b38dbb4`.

## Reproducing it

```
pip install python-sat
python invsat.py 7 --fixed --proof fixed7.drup      # about 19 minutes; writes fixed7.drup and fixed7.drup.cnf
drat-trim fixed7.drup.cnf fixed7.drup -t 200000     # about 23 minutes; prints "s VERIFIED"
```

`fixed7.drup.cnf` should have the same clauses as `fixed7.cnf` here (the
copy here has Unix line endings). I have not tested whether the solver
writes a byte-identical proof on another machine, so the hash above
identifies the proof that was checked, not necessarily the one you get.
For 6 cells replace 7 by 6; that takes seconds.

drat-trim is at https://github.com/marijnheule/drat-trim. On Linux or macOS
use the original `drat-trim.c`. On 64-bit Windows the type `long` is 32 bits,
which the original relies on being 64; `drat-trim-win64.c` is a mechanical
port in which every `long` is `long long` and the matching printf/scanf
formats are widened. Nothing else was changed. It was built with

```
gcc -O2 -Dgetc_unlocked=_getc_nolock -o drat-trim.exe drat-trim-win64.c
```

(GCC 16.2, WinLibs build).

## Tests of the checker

Run on the 6-cell proof before the 7-cell one:

| Input | Result |
|---|---|
| genuine proof and formula | `s VERIFIED` |
| proof with its first 2,000 lines removed | `s NOT VERIFIED` |
| formula with one clause removed | `s NOT VERIFIED` |

## What is and is not established

drat-trim establishes that the formula is unsatisfiable. That the formula
means "a circuit of R cells exists" depends on the encoding in `invsat.py`,
which has not been independently reviewed. The claim is for one coordinate
system and for the inverter alone.
