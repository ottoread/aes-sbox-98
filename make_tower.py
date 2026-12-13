#!/usr/bin/env python3
"""
Parameterised 32-AND tower-field AES S-box generator.

Structure (the Canright / Boyar-Peralta skeleton):
    x = ah*W1 + al*W0            ah, al in GF(16), {W1, W0} a basis of GF(256)/GF(16)
    d = x^17  (in GF(16))        = const*(ah*al) + linear(x)       9 ANDs (Karatsuba)
    e = d^-1                     Boyar-Peralta 5-AND GF(16) inverter 5 ANDs
    x^-1 = x^16 * e              = (e*ah)*W1^16 + (e*al)*W0^16     18 ANDs, e-side shared
    S = affine(x^-1)

Everything is done inside the AES field itself; a "basis" is just a choice of
field elements:  W = (W1, W0),  w = (w1, w0) basis of GF(16)/GF(4),
v = (v1, v0) basis of GF(4)/GF(2).  GF(16) coordinates are over
(w1v1, w1v0, w0v1, w0v0).

The generator only decides WHAT each AND gate multiplies. Every linear piece is
found by Gaussian elimination on truth tables and emitted as a naive XOR chain;
optimize.py is expected to rebuild those. The output is checked before printing.

Usage: python make_tower.py [--W a,b] [--w a,b] [--v a,b] [--core K] [--seed S] > tower.txt
"""
import argparse
import random
import sys
from itertools import product

from checker import SBOX, _gmul, apply, check

FULL = (1 << 256) - 1
KARA = [8, 4, 12, 2, 1, 3, 10, 5, 15]   # Karatsuba forms on (c3,c2 | c1,c0)


def gpow(a, e):
    r = 1
    while e:
        if e & 1:
            r = _gmul(r, a)
        a = _gmul(a, a)
        e >>= 1
    return r


GF16 = [x for x in range(256) if gpow(x, 16) == x]
GF4 = [x for x in range(256) if gpow(x, 4) == x]
par = lambda n: bin(n).count("1") & 1


def core(c, X, A):
    """Boyar-Peralta 5-AND GF(16) inverter (their t21..t40)."""
    t25 = X(c[0], c[1]); t26 = A(c[0], c[2]); t27 = X(c[3], t26)
    t28 = A(t25, t27);   t29 = X(t28, c[1]);  t30 = X(c[2], c[3])
    t31 = X(c[1], t26);  t32 = A(t31, t30);   t33 = X(t32, c[3])
    t34 = X(c[2], t33);  t35 = X(t27, t33);   t36 = A(c[3], t35)
    t37 = X(t36, t34);   t38 = X(t27, t36);   t39 = A(t29, t38)
    t40 = X(t25, t39)
    return [t29, t33, t37, t40]


def core_mux(c, full=0xFFFF):
    """Maximov-Ekdahl inv.a on truth tables: 9 cells, see mux_gates()."""
    a, b, cc, d = c
    t2 = (a & cc) ^ (~(b | d) & full)
    y0 = (cc & t2) | (~cc & d)
    y2 = (a & t2) | (~a & b)
    t3 = (~b | cc) & full
    t4 = (~d | a) & full
    y1 = (t2 & d) | (~t2 & t3)
    y3 = (t2 & b) | (~t2 & t4)
    return [y & full for y in (y0, y1, y2, y3)]


def mux_gates(g, na, b, nc, d):
    """The same inverter as 9 cells reading NOT a, b, NOT c, d:
    2 NOR, 2 NAND, 1 XOR, 4 MUX; no constant and no inverter needed."""
    t2 = g("XOR", g("NOR", na, nc), g("NOR", b, d))
    y0 = g("MUX", nc, t2, d)
    y2 = g("MUX", na, t2, b)
    y1 = g("MUX", t2, g("NAND", b, nc), d)
    y3 = g("MUX", t2, g("NAND", d, na), b)
    return [y0, y1, y2, y3]


def rank4(rows):
    span = {0}
    for r in rows:
        if r in span:
            return False
        span |= {s ^ r for s in span}
    return True


class Tower:
    def __init__(self, W, w, v):
        self.W, self.w, self.v = W, w, v
        b16 = [_gmul(w[0], v[0]), _gmul(w[0], v[1]), _gmul(w[1], v[0]), _gmul(w[1], v[1])]
        self.el16 = []                       # coords (c3..c0) -> field element
        for c in range(16):
            e = 0
            for k in range(4):
                if (c >> (3 - k)) & 1:
                    e ^= b16[k]
            self.el16.append(e)
        self.co16 = {e: c for c, e in enumerate(self.el16)}
        if len(self.co16) != 16 or set(self.co16) != set(GF16):
            raise ValueError("w, v do not give a basis of GF(16)")
        self.split = {}                      # x -> (ah, al) coords
        for ah, al in product(range(16), repeat=2):
            x = _gmul(self.el16[ah], W[0]) ^ _gmul(self.el16[al], W[1])
            self.split[x] = (ah, al)
        if len(self.split) != 256:
            raise ValueError("W is not a basis of GF(256) over GF(16)")

    def core_inputs(self, inv="bp"):
        """All 4x4 input maps M for which core(M d) is a linear image of d^-1."""
        key = "_cores_" + inv
        if not hasattr(self, key):
            setattr(self, key, self._core_inputs(inv))
        return getattr(self, key)

    def _core_inputs(self, kind):
        inv = [self.co16[gpow(self.el16[c], 14)] for c in range(16)]
        lin_tt = {m: sum(par(m & c) << c for c in range(16)) for m in range(16)}
        inv_tt = {sum(par(m & inv[c]) << c for c in range(16)): m for m in range(16)}
        X = lambda a, b: a ^ b
        A = lambda a, b: a & b
        good = []
        for rows in product(range(1, 16), repeat=4):
            if not rank4(rows):
                continue
            c = [lin_tt[r] for r in rows]
            outs = core_mux(c) if kind == "mux" else core(c, X, A)
            if all(o in inv_tt for o in outs) and rank4([inv_tt[o] for o in outs]):
                good.append(rows)
        return good


class Builder:
    def __init__(self):
        self.lines, self.tt, self.n = [], {}, 0
        for k in range(8):
            self.tt[f"U{k}"] = sum(((x >> (7 - k)) & 1) << x for x in range(256))

    def gate(self, op, *args):
        self.n += 1
        name = f"g{self.n}"
        self.tt[name] = apply(op, [self.tt[x] for x in args])
        self.lines.append(f"{name} = {op}({', '.join(args)})")
        return name

    def solve(self, target, pool):
        """(names, const) with target = XOR of names (^ 1 if const)."""
        piv = {}
        for i, p in enumerate(pool):
            vec, mask = self.tt[p], 1 << i
            while vec and vec.bit_length() in piv:
                pv, pm = piv[vec.bit_length()]
                vec, mask = vec ^ pv, mask ^ pm
            if vec:
                piv[vec.bit_length()] = (vec, mask)
        for const in (0, 1):
            vec, mask = target ^ (FULL if const else 0), 0
            while vec and vec.bit_length() in piv:
                pv, pm = piv[vec.bit_length()]
                vec, mask = vec ^ pv, mask ^ pm
            if not vec:
                return [p for i, p in enumerate(pool) if (mask >> i) & 1], const
        raise ValueError("not in the span of the available signals")

    def lin(self, target, pool, what):
        """Signal equal to truth table `target`, as an XOR of pool signals (+1)."""
        piv = {}                              # high bit -> (vector, member mask)
        for i, p in enumerate(pool):
            vec, mask = self.tt[p], 1 << i
            while vec and vec.bit_length() in piv:
                pv, pm = piv[vec.bit_length()]
                vec, mask = vec ^ pv, mask ^ pm
            if vec:
                piv[vec.bit_length()] = (vec, mask)
        for const in (0, 1):
            vec, mask = target ^ (FULL if const else 0), 0
            while vec and vec.bit_length() in piv:
                pv, pm = piv[vec.bit_length()]
                vec, mask = vec ^ pv, mask ^ pm
            if not vec and mask:
                names = [p for i, p in enumerate(pool) if (mask >> i) & 1]
                if len(names) == 1 and const:
                    raise ValueError(f"{what}: needs a bare inverter")
                acc = names[0]
                for j, nm in enumerate(names[1:]):
                    last = j == len(names) - 2
                    acc = self.gate("XNOR" if const and last else "XOR", acc, nm)
                assert self.tt[acc] == target
                return acc
        raise ValueError(f"{what}: not in the span of the available signals")


def umask(t):
    """Linear ANF coefficients of a truth table: bit k set if U_k appears."""
    return sum(((t >> (1 << (7 - k))) & 1) << k for k in range(8))


def or_masks(W, w, v, core_idx=0, inv="bp"):
    """Rank the 512 AND/OR choices for the nine first-layer products.

    a OR b = (a AND b) ^ a ^ b, so making product i an OR adds A_i ^ B_i to
    the linear part of every inverter input that uses it. The proxy is the
    number of existing top-layer signals needed to build the four linear
    parts (0 = nothing to add). Returns [(proxy, mask), ...], best first."""
    T = Tower(W, w, v)
    cores = T.core_inputs(inv)
    rows = cores[core_idx % len(cores)]
    b = Builder()
    U = [f"U{k}" for k in range(8)]
    tt = lambda f: sum((f(x) & 1) << x for x in range(256))
    At = [tt(lambda x: par(m & T.split[x][0])) for m in KARA]
    Bt = [tt(lambda x: par(m & T.split[x][1])) for m in KARA]
    for i in range(9):
        b.tt[f"P{i}"] = At[i] & Bt[i]
    d = [T.co16[gpow(x, 17)] for x in range(256)]
    pool = [f"P{i}" for i in range(9)] + U
    N = bytearray(b"\x63" * 256)                 # fewest top signals XORing to a mask
    N[0] = 0
    for c in [1 << k for k in range(8)] + [umask(t) for t in At + Bt]:
        for u in range(256):
            if N[u ^ c] + 1 < N[u]:
                N[u] = N[u ^ c] + 1
    parts = []
    for r in rows:
        ct = tt(lambda x: par(r & d[x]))
        names, const = b.solve(ct, pool)
        S = [i for i in range(9) if f"P{i}" in names]
        L = umask(ct)
        for i in S:
            L ^= umask(At[i]) & umask(Bt[i])     # linear ANF part of A_i AND B_i
        parts.append((S, L))
    out = []
    for mask in range(512):
        cost = 0
        for S, L in parts:
            for i in S:
                if (mask >> i) & 1:
                    L ^= umask(At[i]) ^ umask(Bt[i])
            cost += N[L]
        out.append((cost, mask))
    return sorted(out)


def build(W, w, v, core_idx=0, ormask=0, inv="bp"):
    T = Tower(W, w, v)
    cores = T.core_inputs(inv)
    if not cores:
        raise ValueError("inverter core does not fit this basis")
    rows = cores[core_idx % len(cores)]
    b = Builder()
    U = [f"U{k}" for k in range(8)]
    tt = lambda f: sum((f(x) & 1) << x for x in range(256))

    A = [b.lin(tt(lambda x: par(m & T.split[x][0])), U, "ah form") for m in KARA]
    B = [b.lin(tt(lambda x: par(m & T.split[x][1])), U, "al form") for m in KARA]
    P = [b.gate("OR" if (ormask >> i) & 1 else "AND", A[i], B[i]) for i in range(9)]

    d = [T.co16[gpow(x, 17)] for x in range(256)]
    neg = (FULL, 0, FULL, 0) if inv == "mux" else (0, 0, 0, 0)
    c = [b.lin(tt(lambda x: par(r & d[x])) ^ n, P + U, "inverter input") for r, n in zip(rows, neg)]
    if inv == "mux":
        o = mux_gates(b.gate, *c)
    else:
        o = core(c, lambda p, q: b.gate("XOR", p, q), lambda p, q: b.gate("AND", p, q))

    e = [T.co16[gpow(gpow(x, 17), 14)] for x in range(256)]
    E = [b.lin(tt(lambda x: par(m & e[x])), o, "e form") for m in KARA]
    Q = [b.gate("AND", E[i], A[i]) for i in range(9)]
    R = [b.gate("AND", E[i], B[i]) for i in range(9)]

    rename = {}
    for k in range(8):
        s = b.lin(tt(lambda x: SBOX[x] >> (7 - k)), Q + R, f"S{k}")
        rename[s] = f"S{k}"
    text = "\n".join(b.lines) + "\n"
    for old, new in rename.items():       # outputs are never reused: plain rename
        text = text.replace(f"{old} =", f"{new} =")
    return text, len(cores)


def random_params(rng):
    while True:
        W = (rng.randrange(1, 256), rng.randrange(1, 256))
        w = (rng.choice(GF16[1:]), rng.choice(GF16[1:]))
        v = tuple(rng.sample(GF4[1:], 2))
        try:
            Tower(W, w, v)
            return W, w, v
        except ValueError:
            pass


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="32-AND tower-field AES S-box generator")
    pair = lambda s: tuple(int(t, 0) for t in s.split(","))
    ap.add_argument("--W", type=pair)
    ap.add_argument("--w", type=pair)
    ap.add_argument("--v", type=pair)
    ap.add_argument("--core", type=int, default=0)
    ap.add_argument("--ormask", type=int, default=0, help="bit i: first-layer product i is an OR")
    ap.add_argument("--inv", choices=["bp", "mux"], default="bp", help="GF(16) inverter")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    W, w, v = random_params(random.Random(a.seed))
    W, w, v = a.W or W, a.w or w, a.v or v
    text, ncores = build(W, w, v, a.core, a.ormask, a.inv)
    r = check(text)
    if not r["ok"]:
        sys.exit("BUG: generated circuit is wrong: " + "; ".join(r["errors"]))
    print(f"# make_tower.py --W {W[0]},{W[1]} --w {w[0]},{w[1]} --v {v[0]},{v[1]} "
          f"--core {a.core} --ormask {a.ormask} --inv {a.inv}   ({ncores} core variants; {r['n']} gates before optimize.py)")
    print(text, end="")
