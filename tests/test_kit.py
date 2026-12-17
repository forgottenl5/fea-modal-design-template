"""Run:  pytest -q            (fast checks, ~1 min)
         pytest -q -m slow    (bracket regression against the verified result, ~2 min)"""
import shutil
from pathlib import Path

import pytest

from fea_kit import config
from fea_kit.evaluate import evaluate

ROOT = Path(__file__).resolve().parents[1]
needs_ccx = pytest.mark.skipif(shutil.which("ccx") is None, reason="CalculiX (ccx) not installed")


def test_examples_load():
    for ex in ("cantilever_beam", "accessory_bracket"):
        d = config.load(ROOT / "examples" / ex)
        assert d.params and d.material["E_MPa"] > 0


def test_bad_density_rejected(tmp_path):
    src = ROOT / "examples" / "cantilever_beam"
    for f in ("design.py", "design.toml"):
        shutil.copy(src / f, tmp_path / f)
    t = tmp_path / "design.toml"
    t.write_text(t.read_text().replace("7.85e-9", "7850.0"))            # kg/m^3 by mistake
    with pytest.raises(ValueError, match="rho_t_mm3"):
        config.load(tmp_path)


@needs_ccx
def test_cantilever_matches_textbook(tmp_path):
    d = config.load(ROOT / "examples" / "cantilever_beam")
    p = dict(length=200.0, thickness=5.5)
    r = evaluate(d, p, tmp_path)
    err = r["f1_hz"] / d.analytic_f1(p) - 1
    assert abs(err) < 0.02, f"cantilever error {err:.2%}"


@needs_ccx
def test_starter_part_solves(tmp_path):
    d = config.load(ROOT / "fea_kit" / "starter")
    r = evaluate(d, {"width": 25.0, "thickness": 6.0}, tmp_path)
    assert r["f1_hz"] > 0 and r["mass_g"] > 0


@needs_ccx
@pytest.mark.slow
def test_bracket_regression(tmp_path):
    """The verified accessory-bracket result (0.5 kg payload): 204.44 Hz at h = 3 mm."""
    d = config.load(ROOT / "examples" / "accessory_bracket")
    r = evaluate(d, dict(rib_t=2.6, base_t=9.4, rib_h=39.5), tmp_path)
    assert r["f1_hz"] == pytest.approx(204.44, abs=0.05)
    assert r["mass_g"] == pytest.approx(351.4, abs=0.2)
