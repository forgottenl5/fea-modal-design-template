"""Lightest design whose predicted f1 clears the target with margin, searched densely inside the training box."""
import json

import joblib
import numpy as np
import pandas as pd
from scipy.stats import qmc


def run(design, n_log2=20, target=None, margin=None):
    target = target if target is not None else design.target["f1_min_hz"]
    margin = margin if margin is not None else design.target["margin"]
    need = target * (1 + margin)
    names = list(design.params)
    mf = joblib.load(design.results / "model_f1_hz.joblib")
    mm = joblib.load(design.results / "model_mass_g.joblib")
    lo = np.array([design.params[k][0] for k in names]); hi = np.array([design.params[k][1] for k in names])
    X = qmc.scale(qmc.Sobol(len(names), scramble=True, seed=1).random_base2(n_log2), lo, hi)
    f1 = np.concatenate([mf.predict(c) for c in np.array_split(X, 64)])
    mass = np.concatenate([mm.predict(c) for c in np.array_split(X, 64)])
    ok = f1 >= need
    print(f"{len(X):,} candidates inside the parameter box; {ok.sum():,} predicted >= {need:.1f} Hz "
          f"(target {target} Hz + {margin:.0%} margin)")
    if not ok.any():
        raise SystemExit("no candidate meets the target inside the box: widen ranges or relax the target")
    i = np.flatnonzero(ok)[np.argmin(mass[ok])]
    best = dict(zip(names, map(lambda v: round(float(v), 2), X[i])))
    for k, (l, h) in design.params.items():                  # rounding must not leave the box
        best[k] = min(max(best[k], l), h)
    at_edge = [k for k, (l, h) in design.params.items() if min(best[k] - l, h - best[k]) < 0.01 * (h - l)]
    data = pd.read_csv(design.data / "dataset.csv")
    feas = data[data.f1_hz >= target]
    feas_m = data[data.f1_hz >= need]
    out = dict(target_hz=target, margin=margin, design=best, pred_f1_hz=float(f1[i]), pred_mass_g=float(mass[i]),
               parameters_at_box_edge=at_edge,
               lightest_sampled_meeting_target_g=float(feas.mass_g.min()) if len(feas) else None,
               lightest_sampled_meeting_target_with_margin_g=float(feas_m.mass_g.min()) if len(feas_m) else None)
    (design.results / "optimum.json").write_text(json.dumps(out, indent=2))
    print("OPTIMUM (surrogate):", ", ".join(f"{k}={v}" for k, v in best.items()),
          f"| predicted f1 {f1[i]:.1f} Hz, mass {mass[i]:.1f} g")
    if at_edge:
        print(f"note: {at_edge} at the edge of its range: the box, not the physics, limits this optimum")
    if len(feas_m):
        print(f"lightest of the {len(data)} FEA runs meeting {need:.1f} Hz (same requirement): {feas_m.mass_g.min():.1f} g")
    if len(feas):
        print(f"lightest of the {len(data)} FEA runs meeting {target:g} Hz (no margin): {feas.mass_g.min():.1f} g")
    print("next: confirm with real FEA:  python -m fea_kit confirm <this design folder>")
    return out
