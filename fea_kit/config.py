"""Load a design folder: design.toml (numbers) + design.py (geometry and boundary selections)."""
import importlib.util
import sys
from dataclasses import dataclass, field
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    import tomli as tomllib


@dataclass
class Design:
    folder: Path
    name: str
    material: dict
    params: dict                    # name -> (lo, hi)
    mesh: dict
    target: dict
    sweep: dict
    payloads: list = field(default_factory=list)
    module: object = None           # the imported design.py

    # ------------------------------------------------------------ hooks from design.py
    def geometry(self, p):
        return self.module.geometry(p)

    def fixed_boxes(self, p):
        return self.module.fixed_boxes(p)

    def payloads_for(self, p):
        if hasattr(self.module, "payloads"):
            return self.module.payloads(p, self.payloads)
        return self.payloads

    def analytic_f1(self, p):
        """Optional reference answer supplied by the user (e.g. a textbook formula)."""
        f = getattr(self.module, "analytic_f1", None)
        return None if f is None else f(p, self.material)

    def check_params(self, p):
        missing = set(self.params) - set(p)
        if missing:
            raise ValueError(f"missing parameters: {sorted(missing)}")
        for k, (lo, hi) in self.params.items():
            if not (lo - 1e-9 <= p[k] <= hi + 1e-9):
                raise ValueError(f"{k}={p[k]} outside its range [{lo}, {hi}] in design.toml")

    @property
    def results(self):
        d = self.folder / "results"
        d.mkdir(exist_ok=True)
        return d

    @property
    def data(self):
        d = self.folder / "data"
        d.mkdir(exist_ok=True)
        return d


REQUIRED_MATERIAL = ("E_MPa", "nu", "rho_t_mm3")


def load(folder):
    folder = Path(folder).resolve()
    toml_path, py_path = folder / "design.toml", folder / "design.py"
    for p in (toml_path, py_path):
        if not p.exists():
            raise FileNotFoundError(f"{p.name} not found in {folder.name}/ (a design folder needs design.toml and design.py)")
    cfg = tomllib.loads(toml_path.read_text())

    mat = cfg.get("material", {})
    for k in REQUIRED_MATERIAL:
        if k not in mat:
            raise ValueError(f"[material] needs {k} (units: E in MPa, rho in tonne/mm^3)")
    if not 1e-10 < mat["rho_t_mm3"] < 1e-7:
        raise ValueError(f"rho_t_mm3 = {mat['rho_t_mm3']} looks wrong: steel is 7.85e-9, aluminium 2.7e-9 tonne/mm^3")
    if not 100 < mat["E_MPa"] < 1e6:
        raise ValueError(f"E_MPa = {mat['E_MPa']} looks wrong: steel is ~200000, aluminium ~70000 MPa")

    params = {k: tuple(map(float, v)) for k, v in cfg.get("parameters", {}).items()}
    if not params:
        raise ValueError("[parameters] is empty: list each design variable as name = [low, high]")
    for k, (lo, hi) in params.items():
        if not lo < hi:
            raise ValueError(f"parameter {k}: low {lo} must be below high {hi}")

    spec = importlib.util.spec_from_file_location(f"design_{folder.name}", py_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    for fn in ("geometry", "fixed_boxes"):
        if not hasattr(mod, fn):
            raise AttributeError(f"design.py must define {fn}(p)")

    return Design(folder=folder, name=cfg.get("name", folder.name), material=mat, params=params,
                  mesh={"h": 3.0, "curvature": 16, "n_modes": 6, "min_sj": 0.1, **cfg.get("mesh", {})},
                  target={"margin": 0.02, **cfg.get("target", {})},
                  sweep={"n_log2": 8, "seed": 12345, "workers": 2, **cfg.get("sweep", {})},
                  payloads=cfg.get("payload", []), module=mod)
