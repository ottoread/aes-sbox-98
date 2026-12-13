#!/usr/bin/env python3
"""
Linear-layer resynthesis for any circuit in the checker's format.

1. Flatten: every signal becomes (XOR of "leaves") + constant, where a leaf is
   an input or the output of a non-linear gate (AND/NAND/OR/NOR/MUX/NMUX).
   This removes dead gates and merges duplicate non-linear gates for free.
2. The only things that must exist are the non-linear gates and, for each of
   their operands and each output, one XOR-sum of leaves ("target").
3. Rebuild all targets with as few XORs as possible. Targets are grouped by
   AND-depth so nothing is used before it exists; each group is solved with
   Paar's greedy common-pair heuristic (cancellation-free), reusing every
   signal built in earlier groups, with random tie-breaking over many trials.

The result is re-verified with checker.check before it is written.

Usage: python optimize.py in.txt out.txt [--trials N] [--seed S]
"""
import argparse
import random
import sys
from collections import defaultdict
from itertools import combinations

from checker import check, parse

COMMUTATIVE = {"AND", "NAND", "OR", "NOR"}
TABLE_BITS = 18      # stages with more leaves than this use the capped distance


def bits(f):
    while f:
        low = f & -f
        yield low.bit_length() - 1
        f ^= low


class Flat:
    """Non-linear skeleton of a circuit: leaves, their gates, output forms."""

    def __init__(self, text):
        self.gate = [None] * 8            # leaf index -> (op, ((form, const), ...))
        self.level = [0] * 8              # AND-depth of each leaf
        sig = {f"U{k}": (1 << k, 0) for k in range(8)}
        cse = {}
        for _, out, op, args in parse(text):
            a = [sig[x] for x in args]
            if op in ("XOR", "XNOR"):
                sig[out] = (a[0][0] ^ a[1][0], a[0][1] ^ a[1][1] ^ (op == "XNOR"))
            elif op == "NOT":
                sig[out] = (a[0][0], a[0][1] ^ 1)
            else:
                if any(f == 0 for f, _ in a):
                    raise ValueError(f"{out}: constant operand, fold it first")
                key = (op, tuple(sorted(a)) if op in COMMUTATIVE else tuple(a))
                if key not in cse:
                    cse[key] = len(self.gate)
                    self.gate.append(key)
                    self.level.append(1 + max(self.form_level(f) for f, _ in key[1]))
                sig[out] = (1 << cse[key], 0)
        self.outs = [sig[f"S{k}"] for k in range(8)]
        # leaves that actually reach an output
        self.needed, stack = set(), [f for f, _ in self.outs]
        while stack:
            for i in bits(stack.pop()):
                if i not in self.needed:
                    self.needed.add(i)
                    if self.gate[i]:
                        stack.extend(f for f, _ in self.gate[i][1])
        self.targets = defaultdict(set)   # level -> forms with >= 2 leaves
        forms = [f for f, _ in self.outs]
        for i in self.needed:
            if self.gate[i]:
                forms.extend(f for f, _ in self.gate[i][1])
        for f in forms:
            if f & (f - 1):
                self.targets[self.form_level(f)].add(f)

    def form_level(self, f):
        return max(self.level[i] for i in bits(f))


def synth(flat, rng, method="bp"):
    """One randomised rebuild. Returns list of (out, op, [args])."""
    name = {1 << k: f"U{k}" for k in range(8)}   # form -> signal computing it
    lines, inv, nx = [], {}, [0]

    def ref(f, c):
        s = name[f]
        if not c:
            return s
        if s not in inv:
            inv[s] = f"i{len(inv) + 1}"
            lines.append((inv[s], "NOT", [s]))
        return inv[s]

    def stage(targets):
        todo = []
        known = [f for f in name if f & (f - 1)]
        for t in targets:
            if t in name:
                continue
            rng.shuffle(known)
            known.sort(key=lambda f: -bin(f).count("1"))
            items, rem = set(), t
            for f in known:                    # reuse earlier sums, largest first
                if f & rem == f:
                    items.add(f)
                    rem ^= f
            items.update(1 << i for i in bits(rem))
            todo.append(items)
        while True:
            cnt = defaultdict(int)
            for items in todo:
                if len(items) > 1:
                    for a, b in combinations(sorted(items), 2):
                        cnt[(a, b)] += 1
            if not cnt:
                return
            free = [p for p in cnt if (p[0] | p[1]) in name]
            if free:
                a, b = rng.choice(free)
            else:
                best = max(cnt.values())
                a, b = rng.choice([p for p, n in cnt.items() if n == best])
                nx[0] += 1
                name[a | b] = f"x{nx[0]}"
                lines.append((name[a | b], "XOR", [name[a], name[b]]))
            for items in todo:
                if a in items and b in items:
                    items -= {a, b}
                    items.add(a | b)

    def stage_bp(targets):
        """Boyar-Peralta distance heuristic (cancellation allowed).
        N(u) = fewest existing signals whose XOR is u. Adding c = a^b gives
        N'(u) = min(N(u), 1 + N(u^c)). Pick the c minimising the summed
        distance of the targets, ties by largest sum of squares, then random."""
        T = [t for t in targets if t not in name]
        if not T:
            return
        mask = 0
        for t in T:
            mask |= t
        leaves = list(bits(mask))
        table = len(leaves) <= TABLE_BITS
        if table:                             # exact: full table over 2^D sums
            pos = {l: i for i, l in enumerate(leaves)}
            comp = lambda f: sum(1 << pos[i] for i in bits(f))
            size = 1 << len(leaves)
            N = bytearray(b"\x63" * size)
            N[0] = 0
            get = N.__getitem__

            def add(c):
                for u in range(size):
                    w = u ^ c
                    if u < w:
                        p, q = N[u], N[w]
                        if q + 1 < p:
                            N[u] = q + 1
                        elif p + 1 < q:
                            N[w] = p + 1
        else:                                 # exact only up to 3 signals
            comp = lambda f: f
            M = {}
            get = lambda u: M.get(u, 4)

            def add(c):
                for u, n in [(u, n) for u, n in M.items() if n < 3]:
                    if M.get(u ^ c, 9) > n + 1:
                        M[u ^ c] = n + 1
                M[c] = 1
        form = {comp(f): f for f in name if not f & ~mask}
        base = sorted(form)
        for c in base:
            add(c)
        Tc = [comp(t) for t in T]
        while True:
            rem = [t for t in Tc if get(t) > 1]
            if not rem:
                return
            pick = None
            for t in rem:                     # a target one XOR away: take it
                if get(t) == 2:
                    pick = next(((a, t ^ a) for a in base if get(t ^ a) == 1), None)
                    if pick:
                        break
            if pick is None:
                best, cands = None, []
                for i, a in enumerate(base):
                    for b in base[i + 1:]:
                        x = a ^ b
                        if get(x) == 1:
                            continue
                        s = q = 0
                        for t in rem:
                            n, m = get(t), get(t ^ x) + 1
                            if m < n:
                                n = m
                            s += n - 1
                            q += (n - 1) * (n - 1)
                        key = (s, -q)
                        if best is None or key < best:
                            best, cands = key, [(a, b)]
                        elif key == best:
                            cands.append((a, b))
                if best[0] < sum(get(t) - 1 for t in rem):
                    pick = rng.choice(cands)
                else:                         # only in capped mode: far target,
                    t = max(rem, key=get)     # merge two parts of a disjoint cover
                    cover, r = [], t
                    for f in sorted(base, key=lambda f: -bin(f).count("1")):
                        if f & r == f:
                            cover.append(f)
                            r ^= f
                    pick = (cover[0], cover[1])
            a, b = pick
            c = a ^ b
            form[c] = form[a] ^ form[b]
            nx[0] += 1
            name[form[c]] = f"x{nx[0]}"
            lines.append((name[form[c]], "XOR", [name[form[a]], name[form[b]]]))
            add(c)
            base.append(c)

    if method == "bp":
        stage = stage_bp
    top = max(flat.level[i] for i in flat.needed)
    for lv in range(top + 1):
        for i in sorted(flat.needed):
            if flat.gate[i] and flat.level[i] == lv:
                op, args = flat.gate[i]
                name[1 << i] = f"n{i}"
                lines.append((name[1 << i], op, [ref(f, c) for f, c in args]))
        stage(sorted(flat.targets[lv]))

    # inverted operands: if s is only ever read by XOR/XNOR gates, produce NOT s
    # instead (flip the producer and each XOR reader) and drop the inverter
    pflip = {"XOR": "XNOR", "XNOR": "XOR", "AND": "NAND", "NAND": "AND",
             "OR": "NOR", "NOR": "OR", "MUX": "NMUX", "NMUX": "MUX"}
    outsig = {name[f] for f, _ in flat.outs}
    for s, n in list(inv.items()):
        idx = next((j for j, l in enumerate(lines) if l[0] == s), None)
        users = [j for j, l in enumerate(lines) if s in l[2] and l[0] != n]
        sel = [j for j in users if lines[j][1] in ("MUX", "NMUX") and lines[j][2].count(s) == 1
               and lines[j][2][0] == s]                 # select: swap the data instead
        users = [j for j in users if j not in sel]
        if (idx is None or s in outsig or lines[idx][1] not in pflip or
                any(lines[j][1] not in ("XOR", "XNOR") or lines[j][2].count(s) != 1 for j in users)):
            continue
        for j in [idx] + users:
            lines[j] = (lines[j][0], pflip[lines[j][1]], lines[j][2])
        for j in sel:
            o, op, (x, p, q) = lines[j]
            lines[j] = (o, op, [x, q, p])
        lines[:] = [(o, op, [s if x == n else x for x in args]) for o, op, args in lines if o != n]

    # outputs: rename the producing gate to S_k (XOR -> XNOR if inverted)
    rename = {}
    for k, (f, c) in enumerate(flat.outs):
        s = name[f]
        idx = next((j for j, l in enumerate(lines) if l[0] == s), None)
        flip = {"XOR": "XNOR", "XNOR": "XOR"}
        users = [j for j, l in enumerate(lines) if s in l[2]]
        ok = (idx is not None and s not in rename and lines[idx][1] in flip
              and all(lines[j][1] in flip and lines[j][2].count(s) == 1 for j in users))
        if idx is not None and s not in rename and not c:
            rename[s] = f"S{k}"
        elif c and ok:
            # invert the producing gate; every XOR that consumes it flips too,
            # so all other signals keep their value (XOR and XNOR cost the same)
            rename[s] = f"S{k}"
            for j in [idx] + users:
                lines[j] = (lines[j][0], flip[lines[j][1]], lines[j][2])
        elif c:
            lines.append((f"S{k}", "NOT", [s]))
        else:
            raise ValueError(f"S{k} is a bare copy of {s}; not supported")
    r = lambda s: rename.get(s, s)
    return [(r(o), op, [r(a) for a in args]) for o, op, args in lines]


def cost(lines):
    return sum(op != "NOT" for _, op, _ in lines)


def depth(lines):
    d = {}
    for o, op, args in lines:
        d[o] = max(d.get(a, 0) for a in args) + (op != "NOT")
    return max(d.get(f"S{k}", 0) for k in range(8))


def score(lines):
    """Fewest gates, then no inverters, then shallowest."""
    return (cost(lines), sum(op == "NOT" for _, op, _ in lines), depth(lines))


def main():
    ap = argparse.ArgumentParser(description="XOR resynthesis of a checker-format circuit")
    ap.add_argument("infile")
    ap.add_argument("outfile")
    ap.add_argument("--trials", type=int, default=20)
    ap.add_argument("--method", choices=["bp", "paar"], default="bp")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()

    text = open(a.infile).read()
    before = check(text)
    if not before["ok"]:
        sys.exit("input circuit is not a correct AES S-box")
    flat = Flat(text)
    nonlin = sum(1 for i in flat.needed if flat.gate[i])
    ntargets = sum(len(v) for v in flat.targets.values())
    print(f"input: {before['n']} gates; skeleton: {nonlin} non-linear gates, "
          f"{ntargets} XOR targets in {len(flat.targets)} levels")

    rng = random.Random(a.seed)
    best = None
    for t in range(a.trials):
        lines = synth(flat, rng, a.method)
        if best is None or cost(lines) < cost(best):
            best = lines
            print(f"  trial {t}: {cost(best)} gates", flush=True)
    out = "\n".join(f"{o} = {op}({', '.join(args)})" for o, op, args in best) + "\n"
    after = check(out)
    if not after["ok"]:
        sys.exit("BUG: optimised circuit is wrong: " + "; ".join(after["errors"]))
    with open(a.outfile, "w") as fh:
        fh.write(f"# optimize.py on {a.infile} (seed {a.seed}, {a.trials} trials)\n" + out)
    c = after["cost"]
    print(f"output: cells {c['cells']}, 2-input {c['2-input']}, xor-and {c['xor-and']}, "
          f"depth {after['depth']}, dead {len(after['dead'])} -> {a.outfile}")


if __name__ == "__main__":
    main()
