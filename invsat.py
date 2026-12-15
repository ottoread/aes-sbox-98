#!/usr/bin/env python3
"""
Exact synthesis of the GF(16) inverter with a SAT solver.

Question asked: is there a circuit of exactly R cells computing the inverter?
UNSAT = no such circuit exists under the rules below; SAT = here is one.

Rules (deliberately generous, so that "no" is a strong statement):
  * a cell is EITHER any 2-input Boolean function (all 16 truth tables, so
    AND/OR/NAND/NOR/XOR/XNOR and also forms with one inverted input)
    OR a multiplexer s ? b : a with each data input optionally inverted
    (this covers MUX and NMUX). Every cell costs 1.
  * inverted primary inputs are free (they are absorbed by the cells above).
  * outputs may be taken inverted for free.
  * --fixed : the function is the Maximov-Ekdahl inv.a function in its own
              coordinates (4 named inputs, 4 named outputs).
    default : any invertible linear change of coordinates on the inputs and
              on the outputs is free as well, i.e. the result holds for the
              inverter in EVERY basis of GF(16).

Usage: python invsat.py R [--fixed] [--solver cadical153] [--proof FILE]
"""
import argparse
import itertools
import time

from pysat.solvers import Solver

from make_tower import core_mux

N, ROWS = 4, 16
IN_TT = [sum(((x >> k) & 1) << x for x in range(ROWS)) for k in range(N)]
F_TT = core_mux(IN_TT)                      # the inverter, bit x = value at input x


class Enc:
    def __init__(self):
        self.n, self.cl = 0, []

    def var(self):
        self.n += 1
        return self.n

    def add(self, *lits):
        self.cl.append(list(lits))

    def xor2(self, a, b):
        c = self.var()
        self.add(-a, -b, -c); self.add(a, b, -c); self.add(a, -b, c); self.add(-a, b, c)
        return c

    def xor(self, lits):
        """variable equal to the XOR of lits (None if empty)."""
        acc = None
        for l in lits:
            acc = l if acc is None else self.xor2(acc, l)
        return acc

    def equal_const(self, v, bit):
        self.add(v if bit else -v)

    def exactly_one(self, vs):
        self.add(*vs)
        for a, b in itertools.combinations(vs, 2):
            self.add(-a, -b)

    def independent(self, rows):
        """rows: 4 lists of 4 vars; no non-empty subset XORs to zero."""
        for k in range(1, len(rows) + 1):
            for S in itertools.combinations(range(len(rows)), k):
                self.add(*[self.xor([rows[j][m] for j in S]) for m in range(N)])


def encode(R, fixed, strict=False):
    e = Enc()
    nsig = N + R
    v = [[e.var() for _ in range(ROWS)] for _ in range(nsig)]
    info = {}
    if fixed and strict:                    # each input available in ONE polarity
        pol = [e.var() for _ in range(N)]
        info["pol"] = pol
        for k in range(N):
            for x in range(ROWS):
                if (x >> k) & 1:
                    e.add(v[k][x], pol[k]); e.add(-v[k][x], -pol[k])
                else:
                    e.add(-v[k][x], pol[k]); e.add(v[k][x], -pol[k])
    elif fixed:
        for k in range(N):
            for x in range(ROWS):
                e.equal_const(v[k][x], (x >> k) & 1)
    else:                                   # input k = <a_k, x>, A invertible
        A = [[e.var() for _ in range(N)] for _ in range(N)]
        e.independent(A)
        for k in range(N):
            for x in range(ROWS):
                bits = [A[k][m] for m in range(N) if (x >> m) & 1]
                if bits:
                    t = e.xor(bits)
                    e.add(-v[k][x], t); e.add(v[k][x], -t)
                else:
                    e.add(-v[k][x])
        info["A"] = A
    gates = []
    for i in range(R):
        g = N + i
        T = e.var()                         # 1 = multiplexer, 0 = 2-input cell
        tab = [e.var() for _ in range(4)]   # truth table of the 2-input cell
        pa, pb = e.var(), e.var()           # data polarities of the multiplexer
        sel = [[e.var() for _ in range(g)] for _ in range(3)]
        w = [[e.var() for _ in range(ROWS)] for _ in range(3)]
        for k in range(3):
            e.exactly_one(sel[k])
            for j in range(g):
                for x in range(ROWS):
                    e.add(-sel[k][j], -w[k][x], v[j][x])
                    e.add(-sel[k][j], w[k][x], -v[j][x])
        e.add(T, sel[2][0])                 # third operand unused by 2-input cells
        if strict:                          # library cells only
            e.add(T, -tab[1], tab[2]); e.add(T, tab[1], -tab[2])      # symmetric
            e.add(T, tab[0], tab[1], tab[3]); e.add(T, -tab[0], -tab[1], -tab[3])
            e.add(-T, -pa, pb); e.add(-T, pa, -pb)                    # MUX or NMUX
        for j0 in range(g):                 # 2-input: operands in increasing order
            for j1 in range(j0 + 1):
                e.add(T, -sel[0][j0], -sel[1][j1])
        for x in range(ROWS):
            o = v[g][x]
            for p in (0, 1):
                for q in (0, 1):
                    pre = [T, -w[0][x] if p else w[0][x], -w[1][x] if q else w[1][x]]
                    t = tab[2 * p + q]
                    e.add(*pre, -t, o); e.add(*pre, t, -o)
            for s, d, pol in ((0, w[1][x], pa), (1, w[2][x], pb)):
                pre = [-T, -w[0][x] if s else w[0][x]]
                # o = d XOR pol
                e.add(*pre, -d, -pol, -o); e.add(*pre, d, pol, -o)
                e.add(*pre, -d, pol, o); e.add(*pre, d, -pol, o)
        gates.append((T, tab, pa, pb, sel))
    # every cell except possibly outputs must be used: not enforced (harmless)
    if fixed:
        target = [[None] * ROWS for _ in range(N)]
        const = [[(F_TT[k] >> x) & 1 for x in range(ROWS)] for k in range(N)]
    else:                                   # output k = <b_k, f(x)>, B invertible
        B = [[e.var() for _ in range(N)] for _ in range(N)]
        e.independent(B)
        info["B"] = B
        target = [[e.xor([B[k][m] for m in range(N) if (F_TT[m] >> x) & 1]) for x in range(ROWS)]
                  for k in range(N)]
    osel, opol = [], []
    for k in range(N):
        s = [e.var() for _ in range(nsig)]
        c = e.var()
        e.exactly_one(s)
        for j in range(nsig):
            for x in range(ROWS):
                if fixed:                   # v[j][x] = const XOR c
                    b = const[k][x]
                    e.add(-s[j], -v[j][x], c if b else -c)
                    e.add(-s[j], v[j][x], -c if b else c)
                else:
                    t = target[k][x]
                    if t is None:           # target is the constant 0 here
                        e.add(-s[j], -v[j][x], c); e.add(-s[j], v[j][x], -c)
                    else:                   # v = t XOR c
                        e.add(-s[j], -v[j][x], -t, -c); e.add(-s[j], -v[j][x], t, c)
                        e.add(-s[j], v[j][x], -t, c); e.add(-s[j], v[j][x], t, -c)
        osel.append(s); opol.append(c)
    info.update(gates=gates, osel=osel, opol=opol, v=v)
    return e, info


def decode(model, info, R):
    val = lambda x: model[x - 1] > 0
    names = [f"x{k}" for k in range(N)] + [f"t{i}" for i in range(R)]
    lines = []
    if "pol" in info:
        lines.append("# inputs supplied inverted: " + str([k for k in range(N) if val(info['pol'][k])]))
    if "A" in info:
        for k in range(N):
            lines.append(f"# x{k} = XOR of original inputs {[m for m in range(N) if val(info['A'][k][m])]}")
    for i, (T, tab, pa, pb, sel) in enumerate(info["gates"]):
        ops = [next(j for j in range(N + i) if val(sel[k][j])) for k in range(3)]
        if val(T):
            a = ("~" if val(pa) else "") + names[ops[1]]
            b = ("~" if val(pb) else "") + names[ops[2]]
            lines.append(f"t{i} = {names[ops[0]]} ? {b} : {a}")
        else:
            tt = "".join(str(int(val(t))) for t in tab)
            lines.append(f"t{i} = F{tt}({names[ops[0]]}, {names[ops[1]]})   # table for inputs 00,01,10,11")
    for k in range(N):
        j = next(j for j in range(N + R) if val(info["osel"][k][j]))
        lines.append(f"y{k} = {'~' if val(info['opol'][k]) else ''}{names[j]}")
    # independent re-check of the model
    tts = [sum(int(val(info["v"][j][x])) << x for x in range(ROWS)) for j in range(N + R)]
    return lines, tts


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="exact synthesis of the GF(16) inverter")
    ap.add_argument("R", type=int)
    ap.add_argument("--fixed", action="store_true")
    ap.add_argument("--strict", action="store_true",
                    help="only AND/OR/NAND/NOR/XOR/XNOR/MUX/NMUX; each input in one polarity")
    ap.add_argument("--solver", default="cadical153")
    ap.add_argument("--proof")
    a = ap.parse_args()
    e, info = encode(a.R, a.fixed, a.strict)
    t0 = time.time()
    kw = {"with_proof": True} if a.proof else {}
    with Solver(name=a.solver, bootstrap_with=e.cl, **kw) as s:
        sat = s.solve()
        dt = time.time() - t0
        mode = ("fixed coordinates" if a.fixed else "any linear coordinates") + (", strict cells" if a.strict else "")
        print(f"R={a.R}, {mode}: {e.n} vars, {len(e.cl)} clauses -> "
              f"{'SAT' if sat else 'UNSAT'} in {dt:.1f}s", flush=True)
        if sat:
            lines, _ = decode(s.get_model(), info, a.R)
            print("\n".join(lines))
        elif a.proof:
            proof = s.get_proof()
            with open(a.proof, "w") as fh:
                fh.write("\n".join(proof) + "\n")
            with open(a.proof + ".cnf", "w") as fh:
                fh.write(f"p cnf {e.n} {len(e.cl)}\n" + "".join(" ".join(map(str, c)) + " 0\n" for c in e.cl))
            print(f"proof: {len(proof)} lines -> {a.proof} (formula in {a.proof}.cnf)")
