"""One-page summary: design space, surrogate accuracy, optimum vs FEA. Writes results/summary.png and summary.md."""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

BLUE, ORANGE, GREY, INK = "#2a6fdb", "#e8833a", "#9aa3ad", "#333333"


def run(design):
    res = design.results
    data = pd.read_csv(design.data / "dataset.csv")
    m = pd.read_csv(res / "metrics_f1_hz.csv")
    opt = json.loads((res / "optimum.json").read_text())
    conf = json.loads((res / "confirm.json").read_text()) if (res / "confirm.json").exists() else None
    t = opt["target_hz"]
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False})
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    a = ax[0]; ok = data.f1_hz >= t
    a.scatter(data.mass_g[~ok], data.f1_hz[~ok], s=12, color=GREY, label=f"below {t:g} Hz")
    a.scatter(data.mass_g[ok], data.f1_hz[ok], s=12, color=BLUE, label=f"meets {t:g} Hz")
    a.axhline(t, color=ORANGE, ls="--", lw=1.5)
    if conf:
        a.scatter([conf["fea_mass_g"]], [conf["fea_f1_hz"]], marker="*", s=220, color=ORANGE, edgecolor=INK, zorder=5,
                  label=f"optimum, FEA {conf['fea_f1_hz']:.1f} Hz")
    a.set_xlabel("mass (g)"); a.set_ylabel("1st natural frequency (Hz)"); a.legend(frameon=False)
    a.set_title(f"{len(data)} simulated designs", loc="left", fontweight="bold")
    a = ax[1]
    a.bar(m.model, m.MAPE_pct, color=[BLUE if v == m.MAPE_pct.min() else GREY for v in m.MAPE_pct], width=0.55)
    for i, v in enumerate(m.MAPE_pct):
        a.text(i, v * 1.12, f"{v:.2f} %", ha="center")
    a.set_yscale("log"); a.set_ylabel("mean error on unseen designs (%)")
    a.set_title("Surrogate accuracy (f1)", loc="left", fontweight="bold")
    fig.suptitle(f"{design.name}: lightest design with f1 >= {t:g} Hz", x=0.01, ha="left", fontweight="bold")
    fig.tight_layout(); fig.savefig(res / "summary.png", dpi=130, facecolor="white"); plt.close(fig)

    md = [f"# {design.name}", "",
          f"Material: {design.material.get('name', '?')} (E = {design.material['E_MPa']} MPa, "
          f"nu = {design.material['nu']}, rho = {design.material['rho_t_mm3']} t/mm^3). "
          f"Source: {design.material.get('source', 'NOT GIVEN')}", "",
          "| parameter | range | optimum |", "|---|---|---|"]
    md += [f"| {k} | {lo:g}–{hi:g} | {opt['design'][k]:g} |" for k, (lo, hi) in design.params.items()]
    md += ["", f"Surrogate best: {m.sort_values('MAPE_pct').iloc[0]['model']} "
               f"({m.MAPE_pct.min():.3f} % mean error on held-out designs, vs the same FEA model)."]
    if conf:
        md += [f"Optimum confirmed by FEA: f1 = {conf['fea_f1_hz']:.2f} Hz (finer mesh {conf['fea_f1_fine_hz']:.2f} Hz), "
               f"mass {conf['fea_mass_g']:.1f} g -> {'meets' if conf['meets_target'] else 'DOES NOT meet'} {t:g} Hz."]
    if opt["parameters_at_box_edge"]:
        md += [f"Parameters at the edge of their range: {opt['parameters_at_box_edge']} (the range limits the optimum)."]
    md += ["", "Simulation only: verified, not validated against physical tests. Surrogate valid only inside the ranges above.", "",
           "![summary](summary.png)"]
    (res / "summary.md").write_text("\n".join(md) + "\n")
    print("wrote results/summary.png and results/summary.md")
