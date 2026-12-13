#!/usr/bin/env python3
"""
Cells-model scan: how many gates can single-cell rewrites save?

For each gate g, let cone(g) be the gates that exist only to feed g (they die
if g stops reading them). If g's function can be produced by ONE cell
(AND, NAND, OR, NOR, XOR, XNOR, MUX, NMUX; no NOT) reading signals outside
cone(g) and not downstream of g, the whole cone is replaced by that cell:
saving = |cone(g)|. Applied greedily, largest saving first, until nothing is
left. The result is re-checked with checker.check and written out.

Cost model reported: cells (every gate 1, MUX/NMUX 1) and 2-input (MUX = 2).

Usage: python cells_scan.py file.txt [more.txt ...] [--out DIR]
"""
import argparse
import os
from multiprocessing import Pool

from checker import check, parse, apply, FULL


def load(text):
    ids, op, ins, tt = {}, [], [], []
    for k in range(8):
        ids[f"U{k}"] = k
        op.append(None); ins.append(())
        tt.append(sum(((x >> (7 - k)) & 1) << x for x in range(256)))
    for _, out, o, args in parse(text):
        if o == "NOT":
            raise ValueError("NOT gates not supported")
        a = tuple(ids[x] for x in args)
        ids[out] = len(op)
        op.append(o); ins.append(a); tt.append(apply(o, [tt[x] for x in a]))
    return op, ins, tt, [ids[f"S{k}"] for k in range(8)]


def live(op, ins, outs):
    seen, stack = set(), list(outs)
    while stack:
        g = stack.pop()
        if g >= 8 and g not in seen:
            seen.add(g)
            stack.extend(ins[g])
    return seen


def best_rewrite(op, ins, tt, outs):
    alive = live(op, ins, outs)
    users = {s: set() for s in list(alive) + list(range(8))}
    for g in alive:
        for x in ins[g]:
            users[x].add(g)
    best = None
    for g in alive:
        # cone: gates that die when g stops reading its inputs
        cnt = {s: len(users[s]) + (s in outs) for s in users}
        cone, stack = set(), [g]
        while stack:
            for x in ins[stack.pop()]:
                if x >= 8:
                    cnt[x] -= 1
                    if cnt[x] == 0:
                        cone.add(x)
                        stack.append(x)
        if not cone or (best and len(cone) <= best[0]):
            continue
        desc, stack = {g}, [g]
        while stack:
            for u in users[stack.pop()]:
                if u not in desc:
                    desc.add(u)
                    stack.append(u)
        sig = [s for s in users if s not in desc and s not in cone]
        f, nf = tt[g], tt[g] ^ FULL
        found = None
        val = {tt[s]: s for s in sig}
        for i, a in enumerate(sig):                 # two-input cells
            ta = tt[a]
            for b in sig[i + 1:]:
                tb = tt[b]
                for name, t in (("AND", ta & tb), ("OR", ta | tb), ("XOR", ta ^ tb)):
                    if t == f:
                        found = (name, (a, b))
                    elif t == nf:
                        found = ({"AND": "NAND", "OR": "NOR", "XOR": "XNOR"}[name], (a, b))
                if found:
                    break
            if found:
                break
        if not found:                               # MUX(s, a, b): a where s=0, b where s=1
            for target, name in ((f, "MUX"), (nf, "NMUX")):
                for s in sig:
                    ts, ns = tt[s], tt[s] ^ FULL
                    a = next((x for x in sig if not (tt[x] ^ target) & ns), None)
                    if a is None:
                        continue
                    b = next((x for x in sig if not (tt[x] ^ target) & ts), None)
                    if b is not None:
                        found = (name, (s, a, b))
                        break
                if found:
                    break
        if found:
            best = (len(cone), g, found)
    return best


def emit(op, ins, outs):
    name = {k: f"U{k}" for k in range(8)}
    for k, g in enumerate(outs):
        name[g] = f"S{k}"
    lines, done = [], set(range(8))

    def visit(g):
        stack = [g]
        while stack:
            x = stack[-1]
            todo = [y for y in ins[x] if y not in done]
            if x in done:
                stack.pop()
            elif todo:
                stack.extend(todo)
            else:
                done.add(x)
                stack.pop()
                name.setdefault(x, f"c{len(lines) + 1}")
                lines.append(f"{name[x]} = {op[x]}({', '.join(name[y] for y in ins[x])})")
    for g in outs:
        visit(g)
    return "\n".join(lines) + "\n"


def scan(path):
    return (path,) + rewrite(open(path).read())


def rewrite(text):
    """Greedy single-cell rewriting of a circuit given as text."""
    op, ins, tt, outs = load(text)
    start = len(live(op, ins, outs))
    used = []
    while True:
        r = best_rewrite(op, ins, tt, outs)
        if not r:
            break
        saved, g, (name, args) = r
        op[g], ins[g] = name, args
        used.append(f"{name}(-{saved})")
    out = emit(op, ins, outs)
    r = check(out)
    assert r["ok"] and not r["dead"], "rewrite broke the circuit"
    return start, r["cost"]["cells"], r["cost"]["2-input"], r["depth"], used, out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="single-cell rewrite scan (cells model)")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out", default="out/cells")
    ap.add_argument("--procs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    with Pool(min(a.procs, len(a.files))) as pool:
        for path, start, cells, two, depth, used, out in pool.imap_unordered(scan, a.files):
            stem = os.path.splitext(os.path.basename(path))[0]
            print(f"{stem}: {start} -> cells {cells}, 2-input {two}, depth {depth}  {' '.join(used)}", flush=True)
            with open(os.path.join(a.out, f"{cells}_{stem}.txt"), "w") as fh:
                fh.write(f"# cells_scan.py on {path}\n" + out)
