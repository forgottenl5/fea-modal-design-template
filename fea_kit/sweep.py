"""Sobol design sweep: resumable, parallel, failures logged instead of crashing."""
import csv
import os
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from scipy.stats import qmc

from . import config as cfgmod
from .evaluate import evaluate

COLS_OUT = ["f1_hz", "f2_hz", "mass_g", "n_elems", "n_nodes", "min_sj", "seconds"]


def sobol_designs(design, n_log2=None, seed=None):
    n_log2 = n_log2 if n_log2 is not None else design.sweep["n_log2"]
    seed = seed if seed is not None else design.sweep["seed"]
    names = list(design.params)
    lo = np.array([design.params[k][0] for k in names]); hi = np.array([design.params[k][1] for k in names])
    U = qmc.Sobol(d=len(names), scramble=True, seed=seed).random_base2(m=n_log2)
    X = qmc.scale(U, lo, hi)
    return names, [dict(zip(names, map(float, np.round(x, 4)))) for x in X]


def _worker(args):
    folder, i, p = args
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    d = cfgmod.load(folder)
    try:
        r = evaluate(d, p, Path(folder) / "work" / f"w{i}", job=f"d{i}")
        return i, p, r, None
    except Exception as e:                                     # logged, not raised
        return i, p, None, f"{type(e).__name__}: {e}"


def run(design, limit=None, workers=None, retry_failed=False):
    names, designs = sobol_designs(design)
    out, fail = design.data / "dataset.csv", design.data / "failures.csv"
    done = set()
    if out.exists():
        with open(out) as f:
            done |= {int(r["id"]) for r in csv.DictReader(f)}
    failed = set()
    if fail.exists() and not retry_failed:
        with open(fail) as f:
            failed |= {int(r["id"]) for r in csv.DictReader(f)}
    todo = [(str(design.folder), i, p) for i, p in enumerate(designs) if i not in done | failed][:limit]
    workers = workers or design.sweep["workers"]
    print(f"{len(designs)} designs, {len(done)} done, {len(failed)} failed earlier, {len(todo)} to run, {workers} worker(s)")
    new_out, new_fail = not out.exists(), not fail.exists()
    t0 = time.time()
    with open(out, "a", newline="") as fo, open(fail, "a", newline="") as ff, Pool(workers) as pool:
        wo, wf = csv.writer(fo), csv.writer(ff)
        if new_out:
            wo.writerow(["id"] + names + COLS_OUT)
        if new_fail:
            wf.writerow(["id"] + names + ["error"])
        for k, (i, p, r, err) in enumerate(pool.imap_unordered(_worker, todo), start=1):
            vals = [p[n] for n in names]
            if err:
                wf.writerow([i] + vals + [err]); ff.flush()
                print(f"[{k}/{len(todo)}] id={i} FAILED: {err}")
            else:
                wo.writerow([i] + vals + [round(r[c], 4) if isinstance(r[c], float) else r[c] for c in COLS_OUT]); fo.flush()
                eta = (time.time() - t0) / k * (len(todo) - k) / 60
                print(f"[{k}/{len(todo)}] id={i} " + " ".join(f"{n}={p[n]:.2f}" for n in names)
                      + f" | f1={r['f1_hz']:.1f} Hz mass={r['mass_g']:.1f} g | {r['seconds']:.0f}s | ETA {eta:.0f} min")
            sys.stdout.flush()
    print(f"dataset: {out.relative_to(design.folder)}  failures: {fail.relative_to(design.folder)}")
