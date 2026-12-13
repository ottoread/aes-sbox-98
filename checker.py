#!/usr/bin/env python3
"""
AES S-box circuit checker.

Reads a gate-level circuit (straight-line program), runs it on all 256 inputs
at once, checks every output against the real AES S-box, and reports the gate
count under the three cost models used in the literature, plus depth.

Circuit format (one gate per line; a line starting with '#' is a comment,
'//' starts a trailing comment; Boyar-Peralta header lines are skipped):

    t1 = U0 + U3            XOR        (also: XOR(a, b), a ^ b)
    t2 = U1 x U2            AND        (also: AND(a, b), a & b)
    t3 = XNOR(t1, t2)       XNOR       (also: a # b, Boyar-Peralta notation)
    t4 = NAND(a, b)  t5 = OR(a, b)  t6 = NOR(a, b)
    t7 = NOT(a)             (also: ~a)
    t8 = MUX(s, a, b)       s ? b : a   (select a when s = 0, b when s = 1)
    t9 = NMUX(s, a, b)      NOT of MUX

Inputs are U0..U7, outputs are S0..S7. By default U0/S0 is the MOST
significant bit (the convention of Boyar-Peralta and Maximov-Ekdahl).
Use --lsb-first if your circuit numbers bits the other way.

Cost models reported:
  cells   : every gate counts 1 except NOT (Maximov-Ekdahl "standard method").
            Reference: 101  (Calistra Labs 2026, XOR/AND circuit; peer-reviewed
            best is 102, Maximov & Ekdahl 2019 'bonus' circuit)
  2-input : like cells, but MUX/NMUX count 2 (only 2-input gates allowed).
            Reference: 101  (same Calistra Labs circuit)
  xor-and : only XOR/XNOR/AND/NAND allowed (no OR/NOR/MUX), NOT free.
            Reference: 101  (same; peer-reviewed best is 113, Boyar & Peralta)
The references are the smallest circuits by other authors known to this file
(December 2026); they are not proven minima and may be out of date.
Depth = longest input-to-output path, NOT gates not counted.

Usage:  python3 checker.py circuit.txt [--lsb-first] [--quiet]
Exit code 0 if the circuit is a correct AES S-box, 1 otherwise.
"""
import re
import sys

RECORDS = {"cells": 101, "2-input": 101, "xor-and": 101}

# ---------------------------------------------------------------- AES S-box
def _gmul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a <<= 1
        if a & 0x100:
            a ^= 0x11B
        b >>= 1
    return r

def aes_sbox():
    inv = [0] * 256
    for x in range(1, 256):
        for y in range(1, 256):
            if _gmul(x, y) == 1:
                inv[x] = y
                break
    box = []
    for x in range(256):
        b = inv[x]
        s = b
        for k in range(1, 5):
            s ^= ((b << k) | (b >> (8 - k))) & 0xFF
        box.append(s ^ 0x63)
    return box

SBOX = aes_sbox()
assert SBOX[0x00] == 0x63 and SBOX[0x53] == 0xED  # FIPS-197 spot checks
FULL = (1 << 256) - 1

# ---------------------------------------------------------------- parsing
OPS2 = {"XOR", "XNOR", "AND", "NAND", "OR", "NOR"}
INFIX = {"+": "XOR", "^": "XOR", "x": "AND", "*": "AND", "&": "AND", "|": "OR",
         "#": "XNOR"}
NAME = r"[A-Za-z_][A-Za-z0-9_\[\]]*"
# "113 gates", "8 inputs", "U0 U1 ... U7", "begin", "end"
HEADER = re.compile(rf"\d+\s+\w+|begin|end|{NAME}(\s+{NAME})*", re.I)

def parse(text):
    gates = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if line.startswith("#"):          # '#' is a comment only at line start;
            continue                      # 'a # b' is Boyar-Peralta's XNOR
        line = line.split("//")[0].strip().rstrip(";")
        if not line:
            continue
        if "=" not in line and HEADER.fullmatch(line):
            continue                      # Boyar-Peralta header/footer lines
        m = re.fullmatch(rf"({NAME})\s*=\s*(.+)", line)
        if not m:
            raise ValueError(f"line {lineno}: can't read '{raw.strip()}'")
        out, rhs = m.group(1), m.group(2).strip()
        f = re.fullmatch(rf"([A-Za-z]+)\s*\(\s*(.+)\s*\)", rhs)
        if f:
            op = f.group(1).upper()
            args = [a.strip() for a in f.group(2).split(",")]
            want = 1 if op == "NOT" else 3 if op in ("MUX", "NMUX") else 2
            if op not in OPS2 | {"NOT", "MUX", "NMUX"} or len(args) != want:
                raise ValueError(f"line {lineno}: bad gate '{rhs}'")
        elif re.fullmatch(rf"~\s*({NAME})", rhs):
            op, args = "NOT", [rhs.lstrip("~").strip()]
        else:
            i = re.fullmatch(rf"({NAME})\s*([+^x*&|#])\s*({NAME})", rhs)
            if not i:
                raise ValueError(f"line {lineno}: can't read '{rhs}'")
            op, args = INFIX[i.group(2)], [i.group(1), i.group(3)]
        gates.append((lineno, out, op, args))
    return gates

# ---------------------------------------------------------------- evaluate
def input_vectors(lsb_first):
    """U_k as a 256-bit integer: bit x is the value of U_k when the input byte is x."""
    vec = {}
    for k in range(8):
        bit = k if lsb_first else 7 - k
        v = 0
        for x in range(256):
            if (x >> bit) & 1:
                v |= 1 << x
        vec[f"U{k}"] = v
    return vec

def apply(op, a):
    if op == "XOR":  return a[0] ^ a[1]
    if op == "XNOR": return ~(a[0] ^ a[1]) & FULL
    if op == "AND":  return a[0] & a[1]
    if op == "NAND": return ~(a[0] & a[1]) & FULL
    if op == "OR":   return a[0] | a[1]
    if op == "NOR":  return ~(a[0] | a[1]) & FULL
    if op == "NOT":  return ~a[0] & FULL
    s, x, y = a
    m = (x & ~s | y & s) & FULL
    return m if op == "MUX" else ~m & FULL

def check(text, lsb_first=False):
    gates = parse(text)
    val = input_vectors(lsb_first)
    depth = {k: 0 for k in val}
    seen = set(val)
    counts = {}
    for lineno, out, op, args in gates:
        for a in args:
            if a not in val:
                raise ValueError(f"line {lineno}: '{a}' used before it is defined")
        if out in seen:
            raise ValueError(f"line {lineno}: '{out}' assigned twice")
        seen.add(out)
        val[out] = apply(op, [val[a] for a in args])
        d = max(depth[a] for a in args)
        depth[out] = d if op == "NOT" else d + 1
        counts[op] = counts.get(op, 0) + 1

    errors = []
    for k in range(8):
        name = f"S{k}"
        if name not in val:
            errors.append(f"output {name} is never computed")
            continue
        bit = k if lsb_first else 7 - k
        want = 0
        for x in range(256):
            if (SBOX[x] >> bit) & 1:
                want |= 1 << x
        bad = val[name] ^ want
        if bad:
            first = (bad & -bad).bit_length() - 1
            errors.append(f"output {name} wrong on {bin(bad).count('1')} of 256 inputs "
                          f"(first: input 0x{first:02X})")

    c = lambda *ops: sum(counts.get(o, 0) for o in ops)
    cost = {
        "cells":   c("XOR", "XNOR", "AND", "NAND", "OR", "NOR", "MUX", "NMUX"),
        "2-input": c("XOR", "XNOR", "AND", "NAND", "OR", "NOR") + 2 * c("MUX", "NMUX"),
        "xor-and": (c("XOR", "XNOR", "AND", "NAND")
                    if not c("OR", "NOR", "MUX", "NMUX") else None),
    }
    out_depth = max((depth.get(f"S{k}", 0) for k in range(8)), default=0)
    # gates whose result never reaches an output (wasted)
    used = {f"S{k}" for k in range(8)}
    for _, out, _, args in reversed(gates):
        if out in used:
            used.update(args)
    dead = [out for _, out, _, _ in gates if out not in used]
    return {"ok": not errors, "errors": errors, "counts": counts, "cost": cost,
            "depth": out_depth, "dead": dead, "n": len(gates)}

# ---------------------------------------------------------------- CLI
def report(r):
    print("CORRECT: computes the AES S-box on all 256 inputs" if r["ok"]
          else "WRONG: this is not the AES S-box")
    for e in r["errors"]:
        print("  -", e)
    print("Gates:", ", ".join(f"{v} {k}" for k, v in sorted(r["counts"].items())))
    print(f"Depth: {r['depth']}")
    if r["dead"]:
        print(f"Unused gates (delete them): {len(r['dead'])}: {' '.join(r['dead'][:12])}"
              + (" ..." if len(r["dead"]) > 12 else ""))
    print("\nCost model   yours   reference")
    for k, rec in RECORDS.items():
        v = r["cost"][k]
        if v is None:
            print(f"  {k:9}  n/a     {rec:<6}   (uses OR/NOR/MUX, not allowed here)")
            continue
        tag = ""
        if r["ok"]:
            tag = ("below the reference - verify independently" if v < rec
                   else "equals the reference" if v == rec else f"{v - rec} above the reference")
        print(f"  {k:9}  {v:<6}  {rec:<6}   {tag}")

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        print(__doc__)
        sys.exit(2)
    try:
        with open(args[0]) as fh:
            res = check(fh.read(), lsb_first="--lsb-first" in sys.argv)
    except ValueError as e:
        print("PARSE ERROR:", e)
        sys.exit(1)
    if "--quiet" not in sys.argv:
        report(res)
    sys.exit(0 if res["ok"] else 1)
