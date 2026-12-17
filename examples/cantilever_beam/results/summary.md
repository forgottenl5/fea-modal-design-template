# cantilever_beam

Material: Structural steel (generic textbook values) (E = 200000.0 MPa, nu = 0.3, rho = 7.85e-09 t/mm^3). Source: generic values used for the self-check; not a specific grade

| parameter | range | optimum |
|---|---|---|
| length | 150–250 | 150.02 |
| thickness | 3–8 | 4.21 |

Surrogate best: Gaussian process (0.168 % mean error on held-out designs, vs the same FEA model).
Optimum confirmed by FEA: f1 = 152.93 Hz (finer mesh 152.91 Hz), mass 49.6 g -> meets 150 Hz.
Parameters at the edge of their range: ['length'] (the range limits the optimum).

Simulation only: verified, not validated against physical tests. Surrogate valid only inside the ranges above.

![summary](summary.png)
