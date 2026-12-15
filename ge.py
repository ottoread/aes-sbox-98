#!/usr/bin/env python3
"""
Area in gate equivalents, using the per-gate GE table Maximov & Ekdahl use
for their "Tech. GE" column (Samsung STD90 0.35um, NAND2 = 1):

    NAND, NOR = 1.00   AND, OR = 1.33   XOR, XNOR, MUX, NMUX = 2.33   NOT = 0.67

Their own figures reproduce exactly with this table: forward bonus
(58 XOR + 6 XNOR + 27 NAND + 5 NOR + 6 MUX) = 195.10 GE.

Before counting, every AND whose users are all XOR/XNOR gates is turned into a
NAND and each of those users is flipped (XOR <-> XNOR), which is free and
keeps the function. The converted circuit is re-checked and can be saved.

Usage: python ge.py circuit.txt [more.txt ...] [--save DIR]
"""
import argparse
import os

from checker import check, parse

GE = {"NAND": 1.0, "NOR": 1.0, "AND": 1.33, "OR": 1.33, "XOR": 2.33, "XNOR": 2.33,
      "MUX": 2.33, "NMUX": 2.33, "NOT": 0.67}
# Nangate 45nm open cell library, X1 cells, NAND2_X1 = 1 (NMUX = MUX2 + INV)
N45 = {"NAND": 1.0, "NOR": 1.0, "AND": 1.33, "OR": 1.33, "XOR": 2.0, "XNOR": 2.0,
       "MUX": 2.33, "NMUX": 3.0, "NOT": 0.67}
TABLES = {"me": GE, "n45": N45}
FLIP = {"XOR": "XNOR", "XNOR": "XOR"}
INVERT = {"AND": "NAND", "OR": "NOR", "NMUX": "MUX"}


def to_nand(text):
    gates = [[out, op, list(args)] for _, out, op, args in parse(text)]
    users = {}
    for g in gates:
        for x in g[2]:
            users.setdefault(x, []).append(g)
    outs = {f"S{k}" for k in range(8)}
    for g in gates:
        us = users.get(g[0], [])
        if g[1] in INVERT and g[0] not in outs and us and all(u[1] in FLIP for u in us):
            g[1] = INVERT[g[1]]
            for u in us:
                u[1] = FLIP[u[1]]
    return "\n".join(f"{o} = {op}({', '.join(a)})" for o, op, a in gates) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="GE area with the Maximov-Ekdahl table")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--save")
    ap.add_argument("--table", choices=sorted(TABLES), default="me")
    a = ap.parse_args()
    for path in a.files:
        out = to_nand(open(path).read())
        r = check(out)
        assert r["ok"], f"{path}: NAND conversion broke the circuit"
        c = r["counts"]
        area = sum(TABLES[a.table][op] * n for op, n in c.items())
        cells = sum(n for op, n in c.items() if op != "NOT")
        print(f"{area:7.2f} GE  cells {cells:3d}  depth {r['depth']:2d}  "
              + " ".join(f"{n}{op}" for op, n in sorted(c.items())) + f"   {path}")
        if a.save:
            os.makedirs(a.save, exist_ok=True)
            with open(os.path.join(a.save, os.path.basename(path)), "w") as fh:
                fh.write(f"# ge.py NAND conversion of {path}: {area:.2f} GE\n" + out)
