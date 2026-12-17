"""One design point: CAD -> STEP -> mesh -> deck -> ccx -> frequencies and mass."""
import time
from pathlib import Path

from . import mesh, solver


def evaluate(design, p, workdir, h=None, job="run", keep_files=False, node_file=False):
    t0 = time.time()
    design.check_params(p)
    h = h or design.mesh["h"]
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    part = design.geometry(p)
    solids = len(part.solids()) if hasattr(part, "solids") else 1
    if solids != 1:
        raise RuntimeError(f"geometry() returned {solids} solids; it must be one connected solid")
    from build123d import export_step
    step = workdir / f"{job}.step"
    export_step(part, str(step))
    coords, conn, fixed, info = mesh.mesh_step(step, h, design.fixed_boxes(p),
                                               curvature=design.mesh["curvature"], min_sj=design.mesh["min_sj"])
    patch = mesh.write_deck(workdir / f"{job}.inp", coords, conn, fixed, design.material,
                            n_modes=design.mesh["n_modes"], payloads=design.payloads_for(p), node_file=node_file)
    solver.run_ccx(job, workdir)
    freqs = solver.parse_frequencies(workdir / f"{job}.dat")
    if not keep_files:
        for ext in (".frd", ".sta", ".cvg", ".12d", ".step"):
            (workdir / f"{job}{ext}").unlink(missing_ok=True)
        (workdir / "spooles.out").unlink(missing_ok=True)
    rho = design.material["rho_t_mm3"]
    return dict(f1_hz=freqs[0], f2_hz=freqs[1] if len(freqs) > 1 else float("nan"), freqs=freqs,
                mass_g=info["volume_mm3"] * rho * 1e6, cad_mass_g=float(part.volume) * rho * 1e6,
                payload_patch_nodes=patch, seconds=time.time() - t0, h=h, **info)
