"""Starter design: an L-shaped mounting arm. Replace with your own part.

geometry(p)     must return ONE build123d solid, in mm, from the parameter dict p (names from design.toml).
fixed_boxes(p)  list of (xmin, ymin, zmin, xmax, ymax, zmax); every surface entirely inside a box is fixed.
                Tip: make each box just slightly larger than the face/bore you want to hold.
analytic_f1(p, material)  optional reference answer for `verify`; delete if you have none.
payloads go in design.toml ([[payload]]), or define payloads(p, from_toml) here if they move with p.
build123d docs: https://build123d.readthedocs.io
"""
from build123d import Align, Box, Cylinder, Pos

A = (Align.MIN, Align.CENTER, Align.MIN)
FOOT_L, ARM_H, HOLE_D = 40.0, 80.0, 8.0


def geometry(p):
    w, t = p["width"], p["thickness"]
    foot = Box(FOOT_L, w, t, align=A)
    arm = Box(t, w, ARM_H, align=A)
    part = foot + arm
    part -= Pos(FOOT_L * 0.65, 0, -1) * Cylinder(HOLE_D / 2, t + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return part


def fixed_boxes(p):
    r = HOLE_D / 2 + 0.01
    x = FOOT_L * 0.65
    return [(x - r, -r, -0.01, x + r, r, p["thickness"] + 0.01)]
