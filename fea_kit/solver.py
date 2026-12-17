"""Run CalculiX and read the eigenvalue table."""
import re
import shutil
import subprocess
from pathlib import Path


def ccx_available():
    return shutil.which("ccx") is not None


def run_ccx(job, workdir):
    workdir = Path(workdir)
    r = subprocess.run(["ccx", job], cwd=workdir, capture_output=True, text=True)
    if r.returncode != 0 or not (workdir / f"{job}.dat").exists():
        first = next((ln.strip() for ln in r.stdout.splitlines() if "*ERROR" in ln), "no *ERROR line")
        raise RuntimeError(f"ccx failed for {job} (return code {r.returncode}): {first}")


def parse_frequencies(dat_path):
    text = Path(dat_path).read_text()
    if "E I G E N V A L U E" not in text:
        raise RuntimeError(f"no eigenvalue table in {dat_path}")
    out = []
    for line in text.split("E I G E N V A L U E")[1].splitlines():
        p = line.split()
        if len(p) == 5 and re.fullmatch(r"\d+", p[0]):
            out.append(float(p[3]))
    if not out:
        raise RuntimeError(f"eigenvalue table in {dat_path} is empty")
    return out
