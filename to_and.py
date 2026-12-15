"""NAND/NOR feeding only XOR/XNOR -> AND/OR with the readers flipped (free,
the reverse of ge.to_nand), so the walk can see absorbable ANDs."""
import os
import sys
sys.path.insert(0, ".")
from checker import check, parse

FLIP = {"XOR": "XNOR", "XNOR": "XOR"}
BACK = {"NAND": "AND", "NOR": "OR"}
os.makedirs("out/pub", exist_ok=True)
for path in sys.argv[1:]:
    gates = [[o, op, list(a)] for _, o, op, a in parse(open(path).read())]
    users = {}
    for g in gates:
        for x in g[2]:
            users.setdefault(x, []).append(g)
    outs = {f"S{k}" for k in range(8)}
    for g in gates:
        us = users.get(g[0], [])
        if g[1] in BACK and g[0] not in outs and us and all(u[1] in FLIP for u in us):
            g[1] = BACK[g[1]]
            for u in us:
                u[1] = FLIP[u[1]]
    t = "\n".join(f"{o} = {op}({', '.join(a)})" for o, op, a in gates) + "\n"
    r = check(t)
    assert r["ok"], path
    dst = "out/pub/" + os.path.basename(path)
    open(dst, "w").write(f"# {path} with NAND/NOR turned back into AND/OR (free)\n" + t)
    print(dst, r["counts"])
