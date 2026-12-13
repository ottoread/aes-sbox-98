#!/usr/bin/env python3
"""Independent second simulator for any gate set (shares no code with
checker.py). One input at a time, plain 0/1 values; S-box built from
log/antilog tables of generator 3 instead of a multiply routine.
Usage: python verify2.py circuit.txt   (exit 0 = correct)"""
import re
import sys

exp, log, x = [0] * 255, [0] * 256, 1
for i in range(255):
    exp[i], log[x] = x, i
    x ^= (x << 1) ^ (0x11B if x & 0x80 else 0)       # multiply by 3
    x &= 0xFF


def sbox(v):
    inv = 0 if v == 0 else exp[(255 - log[v]) % 255]
    out = 0
    for i in range(8):
        bit = (inv >> i) ^ (inv >> ((i + 4) % 8)) ^ (inv >> ((i + 5) % 8)) \
            ^ (inv >> ((i + 6) % 8)) ^ (inv >> ((i + 7) % 8)) ^ (0x63 >> i)
        out |= (bit & 1) << i
    return out


assert [sbox(v) for v in (0, 1, 0x53, 0xFF)] == [0x63, 0x7C, 0xED, 0x16]

F = {
    "XOR": lambda a, b: a ^ b, "XNOR": lambda a, b: 1 - (a ^ b),
    "AND": lambda a, b: a & b, "NAND": lambda a, b: 1 - (a & b),
    "OR": lambda a, b: a | b, "NOR": lambda a, b: 1 - (a | b),
    "NOT": lambda a: 1 - a,
    "MUX": lambda s, a, b: b if s else a, "NMUX": lambda s, a, b: 1 - (b if s else a),
}
gates = []
for line in open(sys.argv[1]):
    line = line.strip()
    if not line or line.startswith("#"):
        continue
    m = re.fullmatch(r"(\w+) = ([A-Z]+)\(([\w, ]+)\)", line)
    if not m:
        sys.exit(f"cannot parse: {line}")
    gates.append((m.group(1), m.group(2), [a.strip() for a in m.group(3).split(",")]))
names = [g[0] for g in gates]
assert len(set(names)) == len(names), "signal assigned twice"
bad = 0
for v in range(256):
    val = {f"U{k}": (v >> (7 - k)) & 1 for k in range(8)}
    for out, op, args in gates:
        val[out] = F[op](*[val[a] for a in args])     # KeyError = use before define
    got = sum(val[f"S{k}"] << (7 - k) for k in range(8))
    bad += got != sbox(v)
count = {}
for _, op, _ in gates:
    count[op] = count.get(op, 0) + 1
cells = sum(n for op, n in count.items() if op != "NOT")
print(f"cells {cells} (NOT {count.get('NOT', 0)}): " + ", ".join(f"{n} {op}" for op, n in sorted(count.items())))
print("WRONG: %d/256 inputs differ" % bad if bad else "CORRECT: matches the AES S-box on all 256 inputs")
sys.exit(1 if bad else 0)
