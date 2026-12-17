"""Command line:  python -m fea_kit <command> <design folder> [options]

  doctor                      check that CalculiX, Gmsh and build123d are installed
  new NAME                    start a new design folder from the starter template
  run DESIGN k=v k=v ...      solve one design (prints frequencies and mass)
  verify DESIGN               mesh-sensitivity check, plus comparison with analytic_f1() if design.py has one
  sweep DESIGN                Sobol sweep (resumable; --limit N, --workers N, --retry-failed)
  train DESIGN                compare quadratic / Gaussian process / XGBoost on held-out designs
  optimize DESIGN             lightest design predicted to clear the target
  confirm DESIGN              re-solve the optimum with real FEA at two mesh sizes
  report DESIGN               one-page summary figure + markdown
  all DESIGN                  verify -> sweep -> train -> optimize -> confirm -> report
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

from . import config


def _design(path):
    p = Path(path)
    if not p.exists() and (Path("designs") / path).exists():
        p = Path("designs") / path
    return config.load(p)


def cmd_doctor(a):
    from .solver import ccx_available
    ok = True
    print("ccx (CalculiX) :", "found" if ccx_available() else "MISSING  -> sudo apt install calculix-ccx"); ok &= ccx_available()
    for mod, hint in (("gmsh", "pip install gmsh (Linux also: sudo apt install libglu1-mesa)"),
                      ("build123d", "pip install build123d"), ("sklearn", "pip install scikit-learn"),
                      ("xgboost", "pip install xgboost")):
        try:
            __import__(mod); print(f"{mod:14s} : found")
        except Exception as e:
            ok = False; print(f"{mod:14s} : MISSING ({type(e).__name__}: {e}) -> {hint}")
    print("\nREADY" if ok else "\nfix the items above, then run doctor again")
    return 0 if ok else 1


def cmd_new(a):
    src = Path(__file__).parent / "starter"
    dst = Path("designs") / a.name
    if dst.exists():
        sys.exit(f"{dst} already exists")
    shutil.copytree(src, dst)
    (dst / "design.toml").write_text((dst / "design.toml").read_text().replace("my_part", a.name))
    print(f"created {dst}/  -> edit design.py (geometry, fixed faces) and design.toml (material, ranges, target)")
    print(f"then:  python -m fea_kit run {dst} " + " ".join(f"{k}=..." for k in ("width", "thickness")))


def _params(d, kv):
    p = {k: (lo + hi) / 2 for k, (lo, hi) in d.params.items()}
    for s in kv:
        k, v = s.split("=")
        if k not in d.params:
            sys.exit(f"unknown parameter {k}; this design has {list(d.params)}")
        p[k] = float(v)
    return p


def cmd_run(a):
    from .evaluate import evaluate
    d = _design(a.design)
    p = _params(d, a.values)
    r = evaluate(d, p, d.folder / "work" / "single", h=a.h, keep_files=True, node_file=True)
    print(f"{d.name}: " + ", ".join(f"{k}={v:g}" for k, v in p.items()) + f" | h = {r['h']} mm")
    print(f"modes (Hz)  : " + ", ".join(f"{f:.2f}" for f in r["freqs"]))
    print(f"mass        : {r['mass_g']:.1f} g  ({r['n_elems']} tets, min scaled Jacobian {r['min_sj']:.2f}, {r['seconds']:.0f} s)")
    if r["payload_patch_nodes"]:
        print(f"payload tie : {r['payload_patch_nodes']} surface nodes per payload")
    print("files       : <design>/work/single/run.inp and run.frd (open the .frd in CalculiX GraphiX or ParaView)")


def cmd_verify(a):
    from .evaluate import evaluate
    d = _design(a.design)
    h = d.mesh["h"]
    pts = [{k: (lo + hi) / 2 for k, (lo, hi) in d.params.items()}]
    if d.analytic_f1(pts[0]) is not None:     # also test two opposite corners when a reference exists
        pts += [{k: lo for k, (lo, hi) in d.params.items()}, {k: hi for k, (lo, hi) in d.params.items()}]
    rows, worst = [], 0.0
    for i, p in enumerate(pts):
        r1 = evaluate(d, p, d.folder / "work" / "verify", h=h, job=f"v{i}a")
        r2 = evaluate(d, p, d.folder / "work" / "verify", h=h / 1.5, job=f"v{i}b")
        sens = (r1["f1_hz"] / r2["f1_hz"] - 1) * 100
        ref = d.analytic_f1(p)
        err = None if ref is None else (r1["f1_hz"] / ref - 1) * 100
        worst = max(worst, abs(err) if err is not None else 0)
        rows.append(dict(point=p, f1_h=r1["f1_hz"], f1_fine=r2["f1_hz"], mesh_change_pct=sens,
                         analytic_hz=ref, error_vs_analytic_pct=err))
        print(", ".join(f"{k}={v:g}" for k, v in p.items())
              + f" | f1 = {r1['f1_hz']:.2f} Hz at h={h}, {r2['f1_hz']:.2f} at h={h / 1.5:.2f} ({sens:+.2f} %)"
              + ("" if ref is None else f" | analytic {ref:.2f} Hz, error {err:+.2f} %"))
    tol = d.target.get("verify_tol_pct", 2.0)
    has_ref = any(r["analytic_hz"] for r in rows)
    verdict = ("PASS" if worst <= tol else "FAIL") if has_ref else "NO REFERENCE (mesh sensitivity only)"
    print(f"\nverify: {verdict}" + (f" (worst {worst:.2f} %, tolerance {tol} %)" if has_ref else
          " - add analytic_f1() to design.py, or check against a published result, before trusting numbers"))
    (d.results / "verify.json").write_text(json.dumps(dict(verdict=verdict, rows=rows), indent=2))
    return 0 if verdict != "FAIL" else 1


def cmd_sweep(a):
    from . import sweep
    sweep.run(_design(a.design), limit=a.limit, workers=a.workers, retry_failed=a.retry_failed)


def cmd_train(a):
    from . import surrogate
    surrogate.train(_design(a.design), repeats=a.repeats)


def cmd_optimize(a):
    from . import optimize
    optimize.run(_design(a.design), target=a.target, margin=a.margin)


def cmd_confirm(a):
    from .evaluate import evaluate
    d = _design(a.design)
    opt = json.loads((d.results / "optimum.json").read_text())
    p, h = opt["design"], d.mesh["h"]
    r1 = evaluate(d, p, d.folder / "work" / "confirm", h=h, job="opt", keep_files=True, node_file=True)
    r2 = evaluate(d, p, d.folder / "work" / "confirm", h=h / 1.5, job="opt_fine")
    t = opt["target_hz"]
    ok = min(r1["f1_hz"], r2["f1_hz"]) >= t
    out = dict(design=p, fea_f1_hz=r1["f1_hz"], fea_f1_fine_hz=r2["f1_hz"], fea_mass_g=r1["mass_g"],
               pred_f1_hz=opt["pred_f1_hz"], pred_error_pct=(opt["pred_f1_hz"] / r1["f1_hz"] - 1) * 100,
               target_hz=t, meets_target=ok)
    (d.results / "confirm.json").write_text(json.dumps(out, indent=2))
    print(f"optimum " + ", ".join(f"{k}={v:g}" for k, v in p.items()))
    print(f"FEA f1 = {r1['f1_hz']:.2f} Hz (h={h}), {r2['f1_hz']:.2f} Hz (h={h / 1.5:.2f}); predicted {opt['pred_f1_hz']:.2f} Hz")
    print(f"FEA mass = {r1['mass_g']:.1f} g; predicted {opt['pred_mass_g']:.1f} g")
    print("CONFIRMED: meets target" if ok else "NOT CONFIRMED: real FEA is below target. Raise the margin or add designs near the optimum.")
    return 0 if ok else 1


def cmd_report(a):
    from . import report
    report.run(_design(a.design))


def cmd_all(a):
    for f in (cmd_verify, cmd_sweep, cmd_train, cmd_optimize, cmd_confirm, cmd_report):
        rc = f(a)
        if rc:
            sys.exit(rc)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m fea_kit", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor").set_defaults(f=cmd_doctor)
    s = sub.add_parser("new"); s.add_argument("name"); s.set_defaults(f=cmd_new)
    s = sub.add_parser("run"); s.add_argument("design"); s.add_argument("values", nargs="*"); s.add_argument("--h", type=float); s.set_defaults(f=cmd_run)
    for name, f in (("verify", cmd_verify), ("train", cmd_train), ("optimize", cmd_optimize),
                    ("confirm", cmd_confirm), ("report", cmd_report), ("sweep", cmd_sweep), ("all", cmd_all)):
        s = sub.add_parser(name); s.add_argument("design"); s.set_defaults(f=f)
        if name in ("sweep", "all"):
            s.add_argument("--limit", type=int); s.add_argument("--workers", type=int); s.add_argument("--retry-failed", action="store_true")
        if name in ("train", "all"):
            s.add_argument("--repeats", type=int, default=10)
        if name in ("optimize", "all"):
            s.add_argument("--target", type=float); s.add_argument("--margin", type=float)
    a = ap.parse_args(argv)
    sys.exit(a.f(a) or 0)


if __name__ == "__main__":
    main()
