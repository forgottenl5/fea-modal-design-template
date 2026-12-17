# FEA modal design template

**Find the lightest version of your part that stays above a vibration-frequency target.**
You describe the part in two small files. The kit draws it, meshes it, solves its natural frequencies with CalculiX, sweeps the design space, trains a fast predictor, finds the optimum, and checks that optimum with real FEA.

Free and open-source tools only: build123d · Gmsh · CalculiX · scikit-learn · XGBoost.

```mermaid
flowchart LR
    A["design.py<br/>geometry + fixed faces"] --> V
    B["design.toml<br/>material, ranges,<br/>target Hz, payload"] --> V
    V["verify<br/>mesh check +<br/>textbook answer"] --> S["sweep<br/>Sobol designs<br/>(FEA each)"]
    S --> T["train<br/>quadratic · GP · XGBoost<br/>on held-out designs"]
    T --> O["optimize<br/>lightest predicted<br/>to pass"]
    O --> C["confirm<br/>real FEA at<br/>2 mesh sizes"]
    C --> R["report<br/>summary.png + .md"]
```

## Use it

1. Click **Use this template** (top of the GitHub page) to make your own copy, then clone it.
2. Install (Ubuntu or WSL2 on Windows):
   ```bash
   sudo apt install -y calculix-ccx libglu1-mesa
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   python -m fea_kit doctor          # should end with READY
   pytest -q                         # cantilever vs textbook: proves your install gives correct numbers
   ```
3. Start your part:
   ```bash
   python -m fea_kit new my_bracket  # creates designs/my_bracket/ from a starter L-arm
   ```
4. Edit the two files (see below), then:
   ```bash
   python -m fea_kit run      designs/my_bracket width=30 thickness=5   # one design, a few seconds to a minute
   python -m fea_kit verify   designs/my_bracket
   python -m fea_kit all      designs/my_bracket                        # sweep -> train -> optimize -> confirm -> report
   ```
   Results land in `designs/my_bracket/results/` (`summary.png`, `summary.md`, `optimum.json`, `confirm.json`, metrics).

## The two files you write

**`design.py`**: the geometry and which faces are held.
```python
from build123d import Box, Cylinder, Pos, Align

def geometry(p):                      # p = {"width": 30.0, "thickness": 5.0, ...} from design.toml
    return Box(40, p["width"], p["thickness"]) + ...      # must be ONE solid, in mm

def fixed_boxes(p):                   # every surface ENTIRELY inside a box is fixed
    return [(xmin, ymin, zmin, xmax, ymax, zmax)]

def analytic_f1(p, material):         # optional: a reference answer, used by `verify`
    return ...
```

**`design.toml`**: the numbers.
```toml
[material]                 # units: E in MPa, density in tonne/mm^3
E_MPa = 68900.0
nu = 0.33
rho_t_mm3 = 2.70e-9
source = "cite your datasheet here"

[parameters]               # design variables: name = [low, high]
width     = [15.0, 40.0]
thickness = [3.0, 10.0]

[target]
f1_min_hz = 400.0          # justify from the excitation the part sees
margin = 0.02

[[payload]]                # optional lumped mass (sensor, motor, accessory), rigidly tied to a face patch
mass_kg = 0.2
cg = [-30.0, 0.0, 70.0]
inertia_t_mm2 = [0.05, 0.05, 0.05]
patch = { axis = "x", coord = 0.0, center = [0.0, 70.0], radius = 6.0 }
```
Mesh size, sweep size, seed and worker count are optional settings. See the two examples.

## Examples included

| Example | What it shows | Result |
|---|---|---|
| `examples/cantilever_beam` | Steel strip with an exact textbook answer: run this first | FEA within **0.34 %** of Euler–Bernoulli at three points. The optimum (length 150 mm, thickness 4.21 mm, 152.9 Hz by FEA) matches the hand calculation |
| `examples/accessory_bracket` | Cast-aluminium bracket carrying a 0.5 kg accessory, from the [accessory-bracket project](https://github.com/forgottenl5/accessory-bracket-modal-pipeline) | Ships with its 256-design dataset. Optimum 351.4 g, **204.46 Hz** confirmed by FEA. Regression test reproduces the original verified 204.44 Hz exactly |

```bash
python -m fea_kit verify examples/cantilever_beam
python -m fea_kit train examples/accessory_bracket && python -m fea_kit optimize examples/accessory_bracket
```

## What the kit checks for you

- **Units and inputs:** rejects density typed in kg/m³, an impossible modulus, parameters outside their ranges, or geometry that is not one solid.
- **Mesh quality:** rejects any mesh with a badly shaped or inverted element (min scaled Jacobian < 0.1). It also checks that every 10-node element's mid-side nodes are in the order CalculiX expects. Gmsh numbers them differently, and the kit fixes and verifies that.
- **Boundary conditions:** fails loudly if a fixed box catches no surface, or if a payload patch finds too few nodes.
- **Sweeps:** resume after interruption, and log failed designs to `failures.csv` instead of crashing.
- **Predictor:** compared on held-out designs, never on its own training data. The optimizer stays inside the trained ranges and flags parameters stuck at a range edge.
- **Optimum:** always re-solved with real FEA at two mesh sizes before it is reported as confirmed.

## What it is not

- Linear modal analysis only: no stress, damping, contact, preload or nonlinear behaviour.
- Fixed faces are perfectly rigid. Real bolted joints are softer, so real frequencies are lower.
- Payloads are rigid lumped masses.
- Simulation is **verified** (it solves the equations correctly) but not **validated**. Before trusting a number for a real part, compare against physical test data.
- Materials are your responsibility: cite a datasheet in `source`.

## Layout

```
fea_kit/            the engine (config, mesh, solver, evaluate, sweep, surrogate, optimize, report, CLI)
fea_kit/starter/    copied by `new`
examples/           cantilever_beam (textbook check), accessory_bracket (full worked case)
tests/              pytest: input checks, textbook check, bracket regression (-m slow)
.github/workflows/  runs the tests on every push
```

Units throughout: mm, N, tonne, s. MIT licence.
