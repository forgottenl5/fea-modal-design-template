"""Example: steel cantilever strip. Small, fast, and it has an exact textbook answer, so run it first
to prove your installation gives correct numbers.

Analytic first bending frequency (Euler-Bernoulli, fixed-free):
    f1 = (beta1 L)^2 / (2 pi L^2) * sqrt(E I / (rho A)),  beta1 L = 1.87510
"""
import math

from build123d import Align, Box

WIDTH = 10.0
A = (Align.MIN, Align.CENTER, Align.CENTER)


def geometry(p):
    return Box(p["length"], WIDTH, p["thickness"], align=A)


def fixed_boxes(p):
    # the end face at x = 0 (the box encloses only that face)
    return [(-0.01, -WIDTH, -p["thickness"], 0.01, WIDTH, p["thickness"])]


def analytic_f1(p, mat):
    L, t = p["length"], p["thickness"]
    I, Ar = WIDTH * t ** 3 / 12.0, WIDTH * t
    return 1.87510 ** 2 / (2 * math.pi * L ** 2) * math.sqrt(mat["E_MPa"] * I / (mat["rho_t_mm3"] * Ar))
