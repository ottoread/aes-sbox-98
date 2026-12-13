#!/usr/bin/env python3
"""
Build a correct (but unoptimised) AES S-box circuit using the tower-field
method, and write it in the checker's format.

    x in GF(2^8)  --linear map-->  GF((2^4)^2)  --invert-->  --linear map + 0x63-->  S(x)

Inversion in GF((2^4)^2) with Y^2 + Y + lam = 0, element a = ah*Y + al:
    d     = lam*ah^2 + ah*al + al^2          (in GF(16))
    out_h = ah * d^-1,   out_l = (ah + al) * d^-1
All linear pieces are merged into matrices over GF(2) and built as XOR chains.
This is the starting point for search: it is correct, and far from the record.

Usage: python3 make_baseline.py > baseline.txt
"""
import itertools
from checker import SBOX, _gmul

# ---------------- GF(16) with x^4 + x + 1
def m16(a, b):
    r = 0
    for i in range(4):
        if (b >> i) & 1:
            r ^= a << i
    for i in (6, 5, 4):
        if (r >> i) & 1:
            r ^= 0b10011 << (i - 4)
    return r

INV16 = [0] + [next(y for y in range(1, 16) if m16(x, y) == 1) for x in range(1, 16)]

# pick lam so Y^2 + Y + lam has no root in GF(16) (irreducible)
LAM = next(l for l in range(1, 16) if all(m16(y, y) ^ y ^ l for y in range(16)))

# ---------------- GF((2^4)^2): byte = (ah << 4) | al
def m256t(a, b):
    ah, al, bh, bl = a >> 4, a & 15, b >> 4, b & 15
    hh = m16(ah, bh)
    hi = hh ^ m16(ah, bl) ^ m16(al, bh)          # Y^2 = Y + lam
    lo = m16(al, bl) ^ m16(hh, LAM)
    return (hi << 4) | lo

def powt(a, e):
    r = 1
    for _ in range(e):
        r = m256t(r, a)
    return r

# find r in tower field with r^8 + r^4 + r^3 + r + 1 = 0 (root of AES polynomial)
ROOT = next(r for r in range(2, 256)
            if powt(r, 8) ^ powt(r, 4) ^ powt(r, 3) ^ r ^ 1 == 0)
TO_T = [powt(ROOT, i) for i in range(8)]       # image of AES basis bit i

def to_tower(x):
    y = 0
    for i in range(8):
        if (x >> i) & 1:
            y ^= TO_T[i]
    return y

FROM_T = {to_tower(x): x for x in range(256)}
assert len(FROM_T) == 256
for a, b in [(3, 7), (0x53, 0xCA), (200, 91)]:  # it is a field isomorphism
    assert to_tower(_gmul(a, b)) == m256t(to_tower(a), to_tower(b))

def affine(b):
    s = b
    for k in range(1, 5):
        s ^= ((b << k) | (b >> (8 - k))) & 0xFF
    return s

def matrix_of(f, nin, nout):
    """rows[j] = bitmask of input bits that XOR into output bit j (f linear)."""
    return [sum(((f(1 << i) >> j) & 1) << i for i in range(nin)) for j in range(nout)]

# ---------------- circuit builder (bit numbering: bit 0 = least significant)
class C:
    def __init__(self):
        self.lines, self.n = [], 0
    def g(self, op, *a):
        self.n += 1
        name = f"t{self.n}"
        self.lines.append(f"{name} = {op}({', '.join(a)})")
        return name
    def xor_list(self, sigs, invert=False, name=None):
        if not sigs:
            raise ValueError("empty XOR")
        if len(sigs) == 1:
            out = self.g("NOT", sigs[0]) if invert else sigs[0]
        else:
            acc = sigs[0]
            for i, s in enumerate(sigs[1:]):
                last = i == len(sigs) - 2
                acc = self.g("XNOR" if (last and invert) else "XOR", acc, s)
            out = acc
        if name:
            self.lines.append(f"{name} = XOR({out}, ZERO)")  # replaced below
        return out
    def linear(self, rows, ins, const=0):
        return [self.xor_list([ins[i] for i in range(len(ins)) if (r >> i) & 1],
                              invert=bool((const >> j) & 1))
                for j, r in enumerate(rows)]
    def mul16(self, a, b):
        p = [[] for _ in range(7)]
        for i in range(4):
            for j in range(4):
                p[i + j].append(self.g("AND", a[i], b[j]))
        c = [self.xor_list(t) for t in p]
        for i in (6, 5, 4):        # x^4 = x + 1
            c[i - 4] = self.g("XOR", c[i - 4], c[i])
            c[i - 3] = self.g("XOR", c[i - 3], c[i])
        return c[:4]
    def inv16(self, a):
        # algebraic normal form of each output bit, shared monomials
        mono = {}
        def monomial(mask):
            if mask not in mono:
                bits = [i for i in range(4) if (mask >> i) & 1]
                if len(bits) == 1:
                    mono[mask] = a[bits[0]]
                else:
                    mono[mask] = self.g("AND", monomial(mask ^ (1 << bits[-1])), a[bits[-1]])
            return mono[mask]
        outs = []
        for j in range(4):
            tt = [(INV16[x] >> j) & 1 for x in range(16)]
            anf = tt[:]                     # Moebius transform
            for i in range(4):
                for x in range(16):
                    if (x >> i) & 1:
                        anf[x] ^= anf[x ^ (1 << i)]
            assert anf[0] == 0
            outs.append(self.xor_list([monomial(m) for m in range(1, 16) if anf[m]]))
        return outs

def build():
    c = C()
    U = [f"U{7 - i}" for i in range(8)]                 # U0 is the MSB
    t = c.linear(matrix_of(to_tower, 8, 8), U)         # tower bits, 0 = lsb
    al, ah = t[:4], t[4:]
    lin = c.linear(matrix_of(lambda v: (m16(m16(v >> 4, v >> 4), LAM) ^ m16(v & 15, v & 15)), 8, 4),
                   al + ah)                            # lam*ah^2 + al^2
    prod = c.mul16(ah, al)
    d = [c.g("XOR", lin[i], prod[i]) for i in range(4)]
    di = c.inv16(d)
    oh = c.mul16(ah, di)
    s = [c.g("XOR", ah[i], al[i]) for i in range(4)]
    ol = c.mul16(s, di)
    out_map = matrix_of(lambda v: affine(FROM_T[v]), 8, 8)
    S = c.linear(out_map, ol + oh, const=0x63)
    lines = [l for l in c.lines]
    for k in range(8):                                  # S0 is the MSB
        lines.append(f"S{k} = XOR({S[7 - k]}, ZERO)")
    return lines

if __name__ == "__main__":
    lines = build()
    # turn "S = XOR(sig, ZERO)" aliases into renames (no extra gates)
    alias = {}
    body = []
    for l in lines:
        if l.endswith(", ZERO)"):
            name, sig = l.split(" = XOR(")[0], l.split("XOR(")[1].split(",")[0]
            alias[sig] = name
        else:
            body.append(l)
    import re
    out = []
    for l in body:
        out.append(re.sub(r"\b(t\d+)\b", lambda m: alias.get(m.group(1), m.group(1)), l))
    print("# AES S-box, unoptimised tower-field baseline (generated by make_baseline.py)")
    print("# Inputs U0..U7, outputs S0..S7, U0/S0 = most significant bit")
    print("\n".join(out))
