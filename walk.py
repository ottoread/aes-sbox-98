#!/usr/bin/env python3
"""
Gate-preserving random walk over equivalent circuits (after Jain 2026, sec 3.3).

Every move keeps the circuit correct and never adds a gate:
  resubstitution   re-express an XOR/XNOR gate g as the XOR (or XNOR) of two
                   other existing signals that are not its descendants. If an
                   old operand was used only by g it dies: a gate is saved.
  merge            a non-descendant signal already equals g (or its complement
                   and all users of g are XORs): redirect the users, g dies.
  re-association   g = (a^b)^v with the inner gate used only by g becomes
                   g = (a^v)^b. Count is unchanged but the inner gate now
                   computes a new function, which opens new resubstitutions;
                   if a^v already exists the inner gate dies.
XOR and XNOR cost the same, so polarity is always fixed up exactly.
Only XOR/XNOR/AND circuits without NOT are accepted.

Usage: python walk.py in.txt [more.txt ...] [--seconds T] [--seeds N] [--procs P]
Each (file, seed) is one walk; results below the input size are written to
out/walk/<gates>_<name>_s<seed>.txt, and the overall best to out/walk_best.txt.
"""
import argparse
import os
import random
import time
from multiprocessing import Pool

from checker import apply, check, parse

FULL = (1 << 256) - 1
NL = ("AND", "OR", "NAND", "NOR", "MUX", "NMUX")          # non-linear gates: never rewritten, only re-fed


class Net:
    def __init__(self, text):
        self.op, self.a, self.b, self.c, self.tt, self.users = [], [], [], [], [], []
        ids = {}
        for k in range(8):
            ids[f"U{k}"] = self._new(None, -1, -1, sum(((x >> (7 - k)) & 1) << x for x in range(256)))
        for _, out, op, args in parse(text):
            if op not in NL + ("XOR", "XNOR"):
                raise ValueError(f"walk does not support {op}")
            x, y = ids[args[0]], ids[args[1]]
            z = ids[args[2]] if len(args) == 3 else -1
            g = self._new(op, x, y, apply(op, [self.tt[ids[s]] for s in args]), z)
            for s in (x, y, z)[:len(args)]:
                self.users[s].add(g)
            ids[out] = g
        self.alive = set(range(8, len(self.op)))
        self.outs = [ids[f"S{k}"] for k in range(8)]
        for k, g in enumerate(self.outs):
            self.users[g].add(-1 - k)                # outputs count as users
        for g in list(self.alive):
            self.kill(g)

    def _new(self, op, a, b, tt, c=-1):
        self.op.append(op); self.a.append(a); self.b.append(b); self.c.append(c)
        self.tt.append(tt); self.users.append(set())
        return len(self.op) - 1

    def kill(self, g):
        if g >= 8 and g in self.alive and not self.users[g]:
            self.alive.discard(g)
            for x in (self.a[g], self.b[g], self.c[g]):
                if x >= 0:
                    self.users[x].discard(g)
                    self.kill(x)

    def desc(self, g):
        seen, stack = {g}, [g]
        while stack:
            for u in self.users[stack.pop()]:
                if u >= 0 and u not in seen:
                    seen.add(u)
                    stack.append(u)
        return seen

    def others(self, g):
        """canonical function -> signal, over signals that g may read."""
        d, tt = self.desc(g), self.tt
        sigs = [s for s in range(8)] + [s for s in self.alive if s not in d]
        return sigs, {(tt[s] ^ FULL if tt[s] & 1 else tt[s]): s for s in sigs}

    def rewire(self, g, x, y):
        """g := x XOR y or x XNOR y, whichever keeps g's exact value."""
        for old in (self.a[g], self.b[g]):
            self.users[old].discard(g)
        self.a[g], self.b[g] = x, y
        self.users[x].add(g)
        self.users[y].add(g)
        if self.op[g] not in NL:               # AND users only ever get an exact copy
            self.op[g] = "XOR" if self.tt[x] ^ self.tt[y] == self.tt[g] else "XNOR"

    def resub(self, g, rng):
        tt, f = self.tt, self.tt[g]
        sigs, by = self.others(g)
        dup = by.get(f ^ FULL if f & 1 else f)
        if dup is not None:
            exact = tt[dup] == f
            if exact or all(u >= 0 and self.op[u] not in NL for u in self.users[g]):
                for u in list(self.users[g]):
                    if u < 0:
                        self.outs[-1 - u] = dup
                    else:
                        if self.c[u] == g:
                            self.c[u] = dup
                        x, y = (dup if self.a[u] == g else self.a[u]), (dup if self.b[u] == g else self.b[u])
                        self.rewire(u, x, y)
                    self.users[g].discard(u)
                    self.users[dup].add(u)
                self.kill(g)
                return
        cands, cur = [], {self.a[g], self.b[g]}
        for s in sigs:
            need = f ^ tt[s]
            t = by.get(need ^ FULL if need & 1 else need)
            if t is not None and t > s and {s, t} != cur:
                cands.append((s, t))
        if cands:
            old = (self.a[g], self.b[g])
            self.rewire(g, *rng.choice(cands))
            for x in old:
                self.kill(x)

    def reassoc(self, g, rng):
        p, q = self.a[g], self.b[g]
        inner = [(x, v) for x, v in ((p, q), (q, p))
                 if x >= 8 and self.op[x] not in NL and self.users[x] == {g}]
        if not inner:
            return
        x, v = rng.choice(inner)
        keep, move = (self.a[x], self.b[x]) if rng.random() < 0.5 else (self.b[x], self.a[x])
        if v in (keep, move):
            return
        new = self.tt[keep] ^ self.tt[v]
        _, by = self.others(g)
        h = by.get(new ^ FULL if new & 1 else new)
        if h is not None and h != x:                # a^v already exists: x dies
            self.rewire(g, h, move)
            self.kill(x)
            self.kill(v)
            return
        for old in (self.a[x], self.b[x]):
            self.users[old].discard(x)
        self.a[x], self.b[x], self.op[x], self.tt[x] = keep, v, "XOR", new
        self.users[keep].add(x)
        self.users[v].add(x)
        self.rewire(g, x, move)

    def text(self):
        name = {k: f"U{k}" for k in range(8)}
        for k, g in enumerate(self.outs):
            name[g] = f"S{k}"
        lines, done = [], set(range(8))

        def emit(g):
            stack = [g]
            while stack:
                x = stack[-1]
                if x in done:
                    stack.pop()
                    continue
                ins = [y for y in (self.a[x], self.b[x], self.c[x]) if y >= 0]
                todo = [y for y in ins if y not in done]
                if todo:
                    stack.extend(todo)
                    continue
                done.add(x)
                stack.pop()
                name.setdefault(x, f"w{len(lines) + 1}")
                lines.append(f"{name[x]} = {self.op[x]}({', '.join(name[y] for y in ins)})")
        for g in self.outs:
            emit(g)
        return "\n".join(lines) + "\n"


def walk(job):
    path, seconds, seed = job
    text = open(path).read()
    net, rng = Net(text), random.Random(seed)
    start, stop, steps = len(net.alive), time.time() + seconds, 0
    while time.time() < stop:
        for _ in range(2000):
            g = rng.choice(tuple(net.alive))
            if net.op[g] in NL:
                continue
            (net.resub if rng.random() < 0.5 else net.reassoc)(g, rng)
        steps += 2000
    out = net.text()
    r = check(out)
    assert r["ok"] and r["n"] == len(net.alive) and not r["dead"], "walk broke the circuit"
    return r["cost"]["cells"], r["depth"], start, steps, path, seed, out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="gate-preserving random walk")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--seeds", type=int, default=1)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--procs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    a = ap.parse_args()
    os.makedirs("out/walk", exist_ok=True)
    jobs = [(f, a.seconds, a.seed + s) for f in a.files for s in range(a.seeds)]
    best, hist = None, {}
    with Pool(min(a.procs, len(jobs))) as pool:
        for gates, depth, start, steps, path, seed, out in pool.imap_unordered(walk, jobs):
            hist[gates] = hist.get(gates, 0) + 1
            stem = os.path.splitext(os.path.basename(path))[0]
            print(f"{stem} seed {seed}: {start} -> {gates} gates, depth {depth}, {steps} steps", flush=True)
            head = f"# walk.py on {path}, seed {seed}, {a.seconds:g}s\n"
            if gates < start:
                with open(f"out/walk/{gates}_{stem}_s{seed}.txt", "w") as fh:
                    fh.write(head + out)
            if best is None or (gates, depth) < best:
                best = (gates, depth)
                with open("out/walk_best.txt", "w") as fh:
                    fh.write(head + out)
    print(f"best {best}; final sizes:", " ".join(f"{g}:{c}" for g, c in sorted(hist.items())))
