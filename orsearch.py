#!/usr/bin/env python3
"""
AND/OR choice for the nine first-layer products (the Maximov-Ekdahl NOR idea).

For the K best bases in out/search_log.csv: rank all 512 AND/OR masks with
make_tower.or_masks (a cheap proxy), then fully build and optimise the best
few masks plus mask 0 as the control. Results go to out/builds_or/ as
<gates>_b<rank>_m<mask>.txt, ready for walk.py and walk_cells.py.

Usage: python orsearch.py [--bases K] [--masks M] [--trials T]
"""
import argparse
import os
import random
from multiprocessing import Pool

from checker import check
from make_tower import build, or_masks
from optimize import Flat, score, synth
from search import read_log


def job(args):
    rank, (W, w, v, core), mask, proxy, trials, seed, inv = args
    rng = random.Random(seed)
    text, _ = build(W, w, v, core, mask, inv)
    flat = Flat(text)
    best = min((synth(flat, rng) for _ in range(trials)), key=score)
    out = "\n".join(f"{o} = {op}({', '.join(a)})" for o, op, a in best) + "\n"
    r = check(out)
    assert r["ok"], "optimiser produced a wrong circuit"
    params = f"--W {W[0]},{W[1]} --w {w[0]},{w[1]} --v {v[0]},{v[1]} --core {core} --ormask {mask} --inv {inv}"
    return r["cost"]["cells"], r["depth"], rank, mask, proxy, r["counts"].get("OR", 0), params, out, core


def ranked(arg):
    rank, p, inv = arg
    return rank, p, or_masks(*p, inv)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="AND/OR mask search")
    ap.add_argument("--bases", type=int, default=30)
    ap.add_argument("--masks", type=int, default=3)
    ap.add_argument("--trials", type=int, default=30)
    ap.add_argument("--seed", type=int, default=9000)
    ap.add_argument("--ranks", help="comma list: only these basis ranks (mux)")
    ap.add_argument("--skip", type=int, default=0, help="skip this many bases first")
    ap.add_argument("--inv", choices=["bp", "mux"], default="bp")
    ap.add_argument("--cores", type=int, default=1, help="inverter input maps tried per basis")
    ap.add_argument("--procs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    a = ap.parse_args()
    outdir = "out/builds_mux" if a.inv == "mux" else "out/builds_or"
    os.makedirs(outdir, exist_ok=True)
    seen = {}
    for gates, p in sorted(read_log()):
        seen.setdefault(p, gates)
    rng = random.Random(a.seed)
    if a.inv == "mux":                         # core index means a different map here
        wwv = list(dict.fromkeys(p[:3] for p in seen))[a.skip:a.skip + a.bases]
        if a.ranks:
            allw = list(dict.fromkeys(p[:3] for p in seen))
            pick = [(int(r), allw[int(r)]) for r in a.ranks.split(",")]
        else:
            pick = [(a.skip + r, p) for r, p in enumerate(wwv)]
        bases = [(r, p + (c,), a.inv) for r, p in pick for c in rng.sample(range(60), a.cores)]
    else:
        bases = [(r, p, a.inv) for r, p in enumerate(list(seen)[:a.bases])]
    with Pool(a.procs) as pool:
        jobs = []
        for rank, p, masks in pool.imap_unordered(ranked, bases):
            zero = next(c for c, m in masks if m == 0)
            pick = [(c, m) for c, m in masks if m][:a.masks] + [(zero, 0)]
            jobs += [(rank, p, m, c, a.trials, a.seed + 1000 * rank + m + 7 * p[3], a.inv) for c, m in pick]
        rows = []
        for cells, depth, rank, mask, proxy, ors, params, out, core in pool.imap_unordered(job, jobs):
            rows.append((rank, mask, cells, proxy, ors))
            with open(f"{outdir}/{cells}_b{rank}_c{core}_m{mask}.txt", "w") as fh:
                fh.write(f"# make_tower.py {params} | orsearch.py, {a.trials} trials\n" + out)
            print(f"basis {rank:2d} core {core:2d} mask {mask:3d} ({ors} OR, proxy {proxy}): {cells} gates, depth {depth}", flush=True)
    gain = []
    for rank in sorted({b[0] for b in bases}):
        ctl = min(c for r, m, c, _, _ in rows if r == rank and m == 0)
        best = min(c for r, m, c, _, _ in rows if r == rank and m)
        gain.append(ctl - best)
    print("gates saved by the best OR mask vs all-AND, per basis:", sorted(gain, reverse=True))
