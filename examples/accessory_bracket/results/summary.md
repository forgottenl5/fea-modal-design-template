# accessory_bracket

Material: Cast aluminium A356-T6 (E = 71000.0 MPa, nu = 0.33, rho = 2.67e-09 t/mm^3). Source: TO VERIFY against a primary source (ASM Handbook Vol. 2 or a foundry datasheet)

| parameter | range | optimum |
|---|---|---|
| rib_t | 2–12 | 2.76 |
| base_t | 4–12 | 9.33 |
| rib_h | 5–40 | 39.42 |

Surrogate best: Gaussian process (0.070 % mean error on held-out designs, vs the same FEA model).
Optimum confirmed by FEA: f1 = 204.46 Hz (finer mesh 204.23 Hz), mass 351.4 g -> meets 200 Hz.

Simulation only: verified, not validated against physical tests. Surrogate valid only inside the ranges above.

![summary](summary.png)
