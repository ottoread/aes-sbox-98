#!/usr/bin/env python3
"""Convert third-party circuit listings to the checker's format (text only;
nothing from the source is executed).

  gf2m listing:  "T3 = U6 + T2" / "x" AND / "~" XNOR, then "S0 = T105" aliases
  NIST NCFF:     "XOR t1 U0 U6" lines between "begin SLP" and "end SLP"

Usage: python convert_ref.py in.txt out.txt
"""
import re
import sys

src = open(sys.argv[1], encoding="utf-8").read().splitlines()
gates, alias = [], {}
for line in src:
    line = line.strip()
    m = re.fullmatch(r"(XOR|XNOR|AND)\s+(\w+)\s+(\w+)\s+(\w+)", line)
    if m:
        gates.append((m.group(2), m.group(1), m.group(3), m.group(4)))
        continue
    m = re.fullmatch(r"(\w+) = (\w+) ([+x~]) (\w+)", line)
    if m:
        op = {"+": "XOR", "x": "AND", "~": "XNOR"}[m.group(3)]
        gates.append((m.group(1), op, m.group(2), m.group(4)))
        continue
    m = re.fullmatch(r"(S\d) = (\w+)", line)
    if m:
        assert m.group(2) not in alias, "two outputs share a signal"
        alias[m.group(2)] = m.group(1)
for k in range(8):                      # some NCFF files name the ports x0..x7 / y0..y7
    if not any(f"U{k}" in g for g in gates):
        alias[f"x{k}"] = f"U{k}"
    if not any(g[0] == f"S{k}" for g in gates) and f"S{k}" not in alias.values():
        alias[f"y{k}"] = f"S{k}"
r = lambda s: alias.get(s, s)
with open(sys.argv[2], "w") as fh:
    fh.write(f"# converted from {sys.argv[1]} by convert_ref.py\n")
    for o, op, a, b in gates:
        fh.write(f"{r(o)} = {op}({r(a)}, {r(b)})\n")
print(f"{len(gates)} gates, {len(alias)} output aliases")
