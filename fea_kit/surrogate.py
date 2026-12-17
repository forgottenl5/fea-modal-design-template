"""Train and compare surrogates for f1 (and mass) on held-out designs. Plain scikit-learn objects only,
so the saved models load in any script."""
import json
import warnings

import joblib
import numpy as np
import pandas as pd
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import ConstantKernel, Matern, WhiteKernel
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import KFold, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import PolynomialFeatures, StandardScaler

SEED = 0


def quadratic():
    return make_pipeline(PolynomialFeatures(2, include_bias=False), StandardScaler(), LinearRegression())


def gp(d):
    k = ConstantKernel(1.0, (1e-2, 1e2)) * Matern(length_scale=[1.0] * d, length_scale_bounds=(1e-2, 1e2), nu=2.5) \
        + WhiteKernel(1e-4, (1e-8, 1e-1))
    return make_pipeline(StandardScaler(), GaussianProcessRegressor(kernel=k, normalize_y=True,
                                                                    n_restarts_optimizer=5, random_state=SEED))


def xgb(X, y):
    """XGBoost with depth / rate / trees tuned by 5-fold CV inside the training data only."""
    from xgboost import XGBRegressor
    best, best_err = None, np.inf
    for d in (2, 3, 4):
        for lr in (0.05, 0.1):
            for n in (300, 800):
                errs = []
                for tr, va in KFold(5, shuffle=True, random_state=SEED).split(X):
                    m = XGBRegressor(max_depth=d, learning_rate=lr, n_estimators=n, subsample=0.9, random_state=SEED)
                    m.fit(X[tr], y[tr]); errs.append(np.mean(np.abs(m.predict(X[va]) / y[va] - 1)))
                if np.mean(errs) < best_err:
                    best_err, best = np.mean(errs), dict(max_depth=d, learning_rate=lr, n_estimators=n)
    m = XGBRegressor(subsample=0.9, random_state=SEED, **best)
    return m.fit(X, y)


def fit(name, X, y):
    if name == "Quadratic":
        return quadratic().fit(X, y)
    if name == "Gaussian process":
        return gp(X.shape[1]).fit(X, y)
    return xgb(X, y)


MODELS = ["Quadratic", "Gaussian process", "XGBoost"]


def evaluate_models(X, y, repeats=10, test_size=0.2, models=MODELS):
    rows, pred_store = [], {m: [] for m in models}
    for rep in range(repeats):
        Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=test_size, random_state=rep)
        for name in models:
            pe = fit(name, Xtr, ytr).predict(Xte)
            err = np.abs(pe / yte - 1) * 100
            rows.append(dict(model=name, rep=rep, MAE=np.mean(np.abs(pe - yte)), MAPE=err.mean(), worst=err.max()))
            pred_store[name].append(np.c_[yte, pe])
    df = pd.DataFrame(rows)
    table = df.groupby("model", sort=False).agg(MAE=("MAE", "mean"), MAPE_pct=("MAPE", "mean"),
                                                worst_pct=("worst", "max")).reindex(models).reset_index()
    return table, {k: np.vstack(v) for k, v in pred_store.items()}


def train(design, repeats=10):
    warnings.filterwarnings("ignore", module="sklearn")   # GP optimiser convergence chatter
    data = pd.read_csv(design.data / "dataset.csv").dropna(subset=["f1_hz"])
    names = list(design.params)
    X = data[names].to_numpy(float)
    if len(X) < 10 * len(names):
        print(f"WARNING: {len(X)} designs for {len(names)} parameters is thin; aim for >= {10 * len(names)}")
    res = design.results
    summary = {"n_designs": int(len(X)), "parameters": {k: list(v) for k, v in design.params.items()}}
    for target in ("f1_hz", "mass_g"):
        y = data[target].to_numpy(float)
        table, preds = evaluate_models(X, y, repeats=repeats)
        best = table.sort_values("MAPE_pct").iloc[0]["model"]
        table.round(4).to_csv(res / f"metrics_{target}.csv", index=False)
        joblib.dump(fit(best, X, y), res / f"model_{target}.joblib")
        summary[target] = dict(best_model=best, table=table.round(4).to_dict("records"))
        print(f"\n{target}: held-out error over {repeats} random 80/20 splits")
        print(table.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
        print(f"-> saved {best} as results/model_{target}.joblib")
        if target == "f1_hz":
            _parity(preds, res / "parity_f1.png")
    summary["valid_only_inside_parameter_ranges"] = True
    (res / "surrogate_summary.json").write_text(json.dumps(summary, indent=2))


def _parity(preds, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, len(preds), figsize=(4 * len(preds), 3.8), sharex=True, sharey=True)
    for a, (name, P) in zip(np.atleast_1d(ax), preds.items()):
        a.scatter(P[:, 0], P[:, 1], s=6, alpha=0.5, color="#2a6fdb")
        lo, hi = P.min(), P.max(); a.plot([lo, hi], [lo, hi], color="#e8833a", lw=1)
        a.set_title(name); a.set_xlabel("FEA f1 (Hz)")
    np.atleast_1d(ax)[0].set_ylabel("predicted f1 (Hz)")
    fig.tight_layout(); fig.savefig(path, dpi=120); plt.close(fig)
