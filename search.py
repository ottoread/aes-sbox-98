#!/usr/bin/env python3
"""
Search over tower bases and inverter-core variants.

Each sample: make_tower.build(...) -> optimize (some BP trials) -> checker.
Score = (gates, NOT gates, depth). The best circuit goes to out/tower_best.txt
(only if it beats what is already there) and every sample is appended to
out/search_log.csv as  gates,nots,depth,seed,trials,params.

  python search.py [--minutes M] [--trials T]        random bases
  python search.py --refine K [--trials T]           re-run the K best bases in
                                                     the log with more trials
"""
import argparse
import os
import random
import re
import time
from multiprocessing import Pool

from checker import check
from make_tower import build, random_params
from optimize import Flat, score, synth

BEST = "out/tower_best.txt"
LOG = "out/search_log.csv"
PARAMS = re.compile(r"--W (\d+),(\d+) --w (\d+),(\d+) --v (\d+),(\d+) --core (\d+)")


def sample(job):
    seed, trials, params = job
    rng = random.Random(seed)
    if params:
        W, w, v, core = params
    else:
        W, w, v = random_params(rng)
        core = rng.randrange(60)
    text, _ = build(W, w, v, core)
    flat = Flat(text)
    best = min((synth(flat, rng) for _ in range(trials)), key=score)
    out = "\n".join(f"{o} = {op}({', '.join(args)})" for o, op, args in best) + "\n"
    r = check(out)
    assert r["ok"], "optimiser produced a wrong circuit"
    assert r["cost"]["xor-and"] == score(best)[0] and r["depth"] == score(best)[2]
    ptxt = f"--W {W[0]},{W[1]} --w {w[0]},{w[1]} --v {v[0]},{v[1]} --core {core}"
    return score(best), ptxt, seed, trials, out


def read_log():
    rows = []
    if os.path.exists(LOG):
        for line in open(LOG):
            m = PARAMS.search(line)
            if m:
                g = [int(x) for x in m.groups()]
                rows.append((int(line.split(",")[0]), (tuple(g[0:2]), tuple(g[2:4]), tuple(g[4:6]), g[6])))
    return rows


def current_best():
    if not os.path.exists(BEST):
        return None
    r = check(open(BEST).read())
    return (r["cost"]["xor-and"], r["counts"].get("NOT", 0), r["depth"]) if r["ok"] else None


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="search over tower bases")
    ap.add_argument("--minutes", type=float, default=5)
    ap.add_argument("--trials", type=int, default=3)
    ap.add_argument("--refine", type=int, default=0, metavar="K")
    ap.add_argument("--keep", type=int, default=116, help="save every build with at most this many gates")
    ap.add_argument("--procs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--seed", type=int, default=int(time.time()) % 10**8)
    a = ap.parse_args()
    os.makedirs("out", exist_ok=True)
    best, n, hist = current_best(), 0, {}
    print(f"best so far: {best}; seed {a.seed}", flush=True)

    def batches():
        if a.refine:
            seen = {}
            for gates, p in sorted(read_log()):
                seen.setdefault(p, gates)
            top = list(seen)[:a.refine]
            yield [(a.seed + i, a.trials, p) for i, p in enumerate(top)]
        else:
            stop, seed = time.time() + a.minutes * 60, a.seed
            while time.time() < stop:
                yield [(seed + i, a.trials, None) for i in range(a.procs * 2)]
                seed += a.procs * 2

    with Pool(a.procs) as pool, open(LOG, "a") as log:
        for jobs in batches():
            for sc, params, s, trials, out in pool.imap_unordered(sample, jobs):
                n += 1
                hist[sc[0]] = hist.get(sc[0], 0) + 1
                log.write(f"{sc[0]},{sc[1]},{sc[2]},{s},{trials},{params}\n")
                if sc[0] <= a.keep and sc[1] == 0:      # starting points for walk.py
                    os.makedirs("out/builds", exist_ok=True)
                    with open(f"out/builds/{sc[0]}_s{s}.txt", "w") as fh:
                        fh.write(f"# make_tower.py {params} | search.py seed {s}, {trials} trials\n" + out)
                if best is None or sc < best:
                    best = sc
                    with open(BEST, "w") as fh:
                        fh.write(f"# make_tower.py {params} | search.py seed {s}, {trials} trials\n" + out)
                    print(f"sample {n}: {sc[0]} gates, {sc[1]} NOT, depth {sc[2]}  ({params})", flush=True)
            log.flush()
    print(f"{n} samples; best {best}; histogram:",
          " ".join(f"{g}:{c}" for g, c in sorted(hist.items())))
