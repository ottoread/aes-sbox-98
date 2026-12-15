#!/usr/bin/env python3
"""
Walk that optimises for the cells model (MUX counts 1).

The circuit stays in XOR/XNOR/AND form and is walked with walk.py's moves
(which never add a gate). After every move a fast estimate is taken:

    score = gates - (number of AND gates that a MUX can absorb)

An AND m = s AND y can be absorbed when every user is an XOR g = x XOR m and
the signal x XOR y (or x XOR s) already exists outside g's fan-out: then
g = MUX(s, x, x^y) and m disappears. Local search: moves are kept while the
score does not get worse; after `--patience` moves without matching the best
score the walk jumps back to the best state. Whenever the estimate improves,
the real rewrite (cells_scan.rewrite) is run and checked, and the best real
circuit is kept.

Usage: python walk_cells.py in.txt [more.txt ...] [--seconds T] [--seeds N]
Output: out/cells_walk/<cells>_<name>_s<seed>.txt, best in out/cells_best.txt
"""
import argparse
import os
import random
import time
from multiprocessing import Pool

from cells_scan import emit, live, rewrite
from checker import check
from ge import TABLES, to_nand
from walk import NL, Net


def clone(net):
    c = Net.__new__(Net)
    c.op, c.a, c.b, c.c, c.tt = net.op[:], net.a[:], net.b[:], net.c[:], net.tt[:]
    c.users = [set(u) for u in net.users]
    c.alive, c.outs = set(net.alive), net.outs[:]
    return c


def score(net, ge=False):
    tt, op, a, b, users = net.tt, net.op, net.a, net.b, net.users
    by = {tt[s]: s for s in net.alive}
    for s in range(8):
        by[tt[s]] = s
    absorbed = ands = 0
    gain = 0.0
    for m in net.alive:
        if op[m] != "AND":
            continue
        ands += 1
        ok = True
        for g in users[m]:
            if g < 0 or op[g] in NL:
                ok = False
                break
            x = b[g] if a[g] == m else a[g]
            d = None
            for other in (b[m], a[m]):
                h = by.get(tt[x] ^ tt[other])
                if h is not None:
                    d = d or net.desc(g)
                    if h not in d:
                        break
            else:
                ok = False
                break
        absorbed += ok
        if ok:                              # n45: k XORs -> k MUXes, one NAND gone
            gain += max(0.0, 1 - 0.33 * len(users[m]))
    if ge == "n45":                         # XOR 2.00, MUX 2.33, NAND/NOR 1.00
        mux = sum(1 for g in net.alive if op[g] in ("MUX", "NMUX"))
        nl = sum(1 for g in net.alive if op[g] in NL)
        return round(2.0 * (len(net.alive) - nl) + 2.33 * mux + (nl - mux) - gain, 2)
    if ge:                                  # XOR/XNOR/MUX 2.33, NAND 1.00
        return round(2.33 * (len(net.alive) - ands) + ands - absorbed, 2)
    return len(net.alive) - absorbed


def to_cells(net, n45=False):
    """Apply the absorptions for real, one AND at a time on a generic netlist,
    re-checking each against the circuit as already rewritten; then let
    cells_scan.rewrite look for anything else. Returns rewrite()'s tuple."""
    op, tt = net.op[:], net.tt
    ins = [() if o is None else (net.a[i], net.b[i]) + ((net.c[i],) if net.c[i] >= 0 else ()) for i, o in enumerate(op)]
    outs = net.outs
    for m in sorted(net.alive):
        if op[m] != "AND":
            continue
        alive = live(op, ins, outs)
        if m not in alive:
            continue
        users = {s: [] for s in list(alive) + list(range(8))}
        for g in alive:
            for x in ins[g]:
                users[x].append(g)
        by = {tt[s]: s for s in users}
        plan = []
        for g in users[m]:
            if op[g] not in ("XOR", "XNOR") or m in outs:
                plan = None
                break
            x = ins[g][1] if ins[g][0] == m else ins[g][0]
            desc, stack = {g}, [g]
            while stack:
                for u in users[stack.pop()]:
                    if u not in desc:
                        desc.add(u)
                        stack.append(u)
            for sel, other in ((ins[m][0], ins[m][1]), (ins[m][1], ins[m][0])):
                h = by.get(tt[x] ^ tt[other])
                if h is not None and h not in desc and h != m:
                    plan.append((g, "MUX" if op[g] == "XOR" else "NMUX", (sel, x, h)))
                    break
            else:
                plan = None
                break
        if plan and m not in outs and (not n45 or len(plan) <= 3):
            for g, name, args in plan:      # users are rewritten together, so no
                op[g], ins[g] = name, args  # rewrite can depend on a later one
    return rewrite(emit(op, ins, outs))


def area(text, table="me"):
    c = check(to_nand(text))["counts"]
    return round(sum(TABLES[table][o] * n for o, n in c.items()), 2)


def run(job):
    path, seconds, seed, patience, ge = job
    key = (lambda r: (area(r[5], ge), r[1])) if ge else (lambda r: (r[1], r[3]))
    net, rng = Net(open(path).read()), random.Random(seed)
    start = len(net.alive)
    best, best_score, since = clone(net), score(net, ge), 0
    real = to_cells(net, ge == "n45")                 # (start, cells, two, depth, used, out)
    stop, steps = time.time() + seconds, 0
    while time.time() < stop:
        for _ in range(500):
            g = rng.choice(tuple(net.alive))
            if net.op[g] in NL:
                continue
            (net.resub if rng.random() < 0.5 else net.reassoc)(g, rng)
            s = score(net, ge)
            if s <= best_score:
                if s < best_score:
                    r = to_cells(net, ge == "n45")
                    if key(r) < key(real):
                        real = r
                best, best_score, since = clone(net), s, 0
            else:
                since += 1
                if since > patience:
                    net, since = clone(best), 0
        steps += 500
    return real[1], area(real[5], ge or "me"), real[3], start, best_score, steps, path, seed, real[5]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="cells-model walk")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--seeds", type=int, default=1)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--patience", type=int, default=40)
    ap.add_argument("--ge", action="store_true", help="optimise GE area instead of cell count")
    ap.add_argument("--n45", action="store_true", help="optimise Nangate 45nm cell area")
    ap.add_argument("--procs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    a = ap.parse_args()
    mode = "n45" if a.n45 else "me" if a.ge else None
    a.ge = bool(mode)
    wdir = {"n45": "out/n45_walk", "me": "out/ge_walk", None: "out/cells_walk"}[mode]
    os.makedirs(wdir, exist_ok=True)
    jobs = [(f, a.seconds, a.seed + s, a.patience, mode) for f in a.files for s in range(a.seeds)]
    best, hist = None, {}
    with Pool(min(a.procs, len(jobs))) as pool:
        for cells, two, depth, start, est, steps, path, seed, out in pool.imap_unordered(run, jobs):
            gearea = two
            hist[cells] = hist.get(cells, 0) + 1
            stem = os.path.splitext(os.path.basename(path))[0]
            print(f"{stem} seed {seed}: {start} gates -> cells {cells} (est {est}), "
                  f"{gearea:.2f} GE, depth {depth}, {steps} steps", flush=True)
            head = f"# walk_cells.py on {path}, seed {seed}, {a.seconds:g}s\n"
            with open(f"{wdir}/{gearea:.2f}_{stem}_s{seed}.txt" if a.ge else f"{wdir}/{cells}_{stem}_s{seed}.txt", "w") as fh:
                fh.write(head + out)
            rank = (gearea, cells, depth) if a.ge else (cells, depth)
            if best is None or rank < best:
                best = rank
                with open({"n45": "out/n45_best.txt", "me": "out/ge_best.txt", None: "out/cells_best.txt"}[mode], "w") as fh:
                    fh.write(head + out)
    print(f"best {best}; cells:", " ".join(f"{g}:{c}" for g, c in sorted(hist.items())))
