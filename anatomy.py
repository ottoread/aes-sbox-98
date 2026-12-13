#!/usr/bin/env python3
"""
Anatomy of an S-box circuit: where the non-linear gates sit and whether the
known tower-field quantities appear inside.

For every gate: level = number of non-linear gates on the longest path to it.
Reports, per level, the non-linear gates and the XORs that follow them, and at
which level these quantities first become linear combinations of signals:

    N16   the 4 bits of x^17           (norm to GF(16))
    I16   the 4 bits of x^-17          (its inverse)
    N4    the 2 bits of x^85           (norm to GF(4))
    I4    the 2 bits of x^-85
    OUT   the 8 output bits

"dim k/n at level L" = k of the n dimensions are in the span of all signals of
level <= L (plus the constant 1).

Usage: python anatomy.py circuit.txt [more.txt ...] [--ands]
"""
import argparse

from cells_scan import load
from checker import FULL, SBOX, _gmul

LIN = ("XOR", "XNOR")


def gpow(x, n):
    r = 1
    while n:
        if n & 1:
            r = _gmul(r, x)
        x = _gmul(x, x)
        n >>= 1
    return r


def rank(vecs):
    piv = {}
    for v in vecs:
        while v and v.bit_length() in piv:
            v ^= piv[v.bit_length()]
        if v:
            piv[v.bit_length()] = v
    return len(piv)


def bits_of(f):
    return [sum(((f(x) >> j) & 1) << x for x in range(256)) for j in range(8)]


QUANT = {
    "N16": bits_of(lambda x: gpow(x, 17)),
    "I16": bits_of(lambda x: gpow(x, 255 - 17)),
    "N4": bits_of(lambda x: gpow(x, 85)),
    "I4": bits_of(lambda x: gpow(x, 255 - 85)),
    "OUT": bits_of(lambda x: SBOX[x]),
}


def anatomy(path, show_ands=False):
    op, ins, tt, outs = load(open(path).read())
    n = len(op)
    lvl = [0] * n
    for g in range(8, n):
        lvl[g] = max(lvl[x] for x in ins[g]) + (op[g] not in LIN)
    top = max(lvl)
    print(f"== {path}")
    print(f"   {n - 8} gates, non-linear depth {top}")
    print("   level:      " + " ".join(f"{l:4d}" for l in range(top + 1)))
    nl = [sum(1 for g in range(8, n) if lvl[g] == l and op[g] not in LIN) for l in range(top + 1)]
    xr = [sum(1 for g in range(8, n) if lvl[g] == l and op[g] in LIN) for l in range(top + 1)]
    print("   non-linear: " + " ".join(f"{c:4d}" for c in nl))
    print("   XORs after: " + " ".join(f"{c:4d}" for c in xr))
    for name, q in QUANT.items():
        dq = rank(q + [FULL]) - 1
        row = []
        for l in range(top + 1):
            S = [tt[g] for g in range(n) if lvl[g] <= l] + [FULL]
            row.append(rank(S) + dq + 1 - rank(S + q + [FULL]) - 1 + 0)
        print(f"   {name:4s} dim/{dq}:  " + " ".join(f"{c:4d}" for c in row))
    # which single signals are themselves a bit of a known quantity
    for name in ("N16", "I16", "N4", "I4"):
        base = rank(QUANT[name] + [FULL])
        hits = [g for g in range(8, n) if rank(QUANT[name] + [FULL, tt[g]]) == base]
        print(f"   signals lying in span({name}): {len(hits)} at levels {sorted({lvl[g] for g in hits})}")
    if show_ands:
        nm = {}
        for g in range(8, n):
            if op[g] not in LIN:
                # operand described by its level and whether it is in a known span
                d = []
                for x in ins[g]:
                    tag = next((k for k in ("N16", "I16", "N4", "I4")
                                if x >= 8 and rank(QUANT[k] + [FULL, tt[x]]) == rank(QUANT[k] + [FULL])), "")
                    d.append(f"L{lvl[x]}{'/' + tag if tag else ''}")
                nm.setdefault((lvl[g], op[g], tuple(sorted(d))), []).append(g)
        for (l, o, d), gs in sorted(nm.items()):
            print(f"   level {l}: {len(gs):2d} x {o}({', '.join(d)})")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="circuit anatomy")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--ands", action="store_true", help="list non-linear gates by operand levels")
    a = ap.parse_args()
    for f in a.files:
        anatomy(f, a.ands)
