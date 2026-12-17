"""Example: cast-aluminium accessory bracket (alternator / A/C-compressor style).

A design folder needs two things in this file:
  geometry(p)     -> one build123d solid, in mm, built from the parameter dict p
  fixed_boxes(p)  -> list of (xmin, ymin, zmin, xmax, ymax, zmax) boxes; every surface lying entirely
                     inside a box is fixed in all translations (here: the two bolt-hole bores)
Optional:
  payloads(p, payloads_from_toml) -> payload list, if a payload's position depends on p
  analytic_f1(p, material)        -> a reference first frequency (Hz) for the `verify` command
"""
from build123d import Align, Box, Cylinder, Pos

BASE_L, BASE_W = 120.0, 80.0      # base plate footprint (x, y)
FACE_T, FACE_H = 8.0, 60.0        # vertical mounting face at the -x end
HOLE_D, HOLE_X, HOLE_Y = 10.0, 40.0, 28.0
RIB_X0, RIB_X1 = -BASE_L / 2, 50.0
A = (Align.CENTER, Align.CENTER, Align.MIN)


def geometry(p):
    rib_t, base_t, rib_h = p["rib_t"], p["base_t"], p["rib_h"]
    base = Box(BASE_L, BASE_W, base_t, align=A)
    face = Pos(-BASE_L / 2 + FACE_T / 2, 0, 0) * Box(FACE_T, BASE_W, FACE_H, align=A)
    rib = Pos((RIB_X0 + RIB_X1) / 2, 0, 0) * Box(RIB_X1 - RIB_X0, rib_t, base_t + rib_h, align=A)
    part = base + face + rib
    for sy in (-1, 1):
        part = part - Pos(HOLE_X, sy * HOLE_Y, -1.0) * Cylinder(HOLE_D / 2, base_t + 2.0, align=A)
    return part


def fixed_boxes(p):
    r = HOLE_D / 2 + 0.01
    return [(HOLE_X - r, sy * HOLE_Y - r, -0.01, HOLE_X + r, sy * HOLE_Y + r, p["base_t"] + 0.01) for sy in (-1, 1)]
