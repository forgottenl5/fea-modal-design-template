"""STEP -> Gmsh second-order tetrahedra (C3D10) -> CalculiX *FREQUENCY deck.

Verified behaviour carried over from the accessory-bracket project:
  * Gmsh and CalculiX/Abaqus number the 10-node tet's mid-edge nodes differently (slots 8 and 9 swapped).
    The swap is applied and checked geometrically; without it ccx rejects every element.
  * Meshes with any element below min scaled Jacobian `min_sj` are rejected rather than solved.
  * Payloads (lumped masses) are tied to a patch of surface nodes with *RIGID BODY. ccx 2.21 has no
    rotary-inertia element, so a payload's inertia is reproduced by six equal point masses on the
    principal axes: Ixx = m (b^2 + c^2) / 3, etc.
"""
import math

import numpy as np

ABAQUS_EDGES = [(0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3)]
AXES = {"x": 0, "y": 1, "z": 2}


def _edge_order_match(coords, conn):
    P = np.array([[coords[t] for t in row] for row in conn])
    mids = np.stack([(P[:, a] + P[:, b]) / 2 for a, b in ABAQUS_EDGES], axis=1)
    d = np.linalg.norm(P[:, 4:10][:, :, None, :] - mids[:, None, :, :], axis=3)
    return float((d.argmin(axis=2) == np.arange(6)[None, :]).mean())


def mesh_step(step_path, h, fixed_boxes, curvature=16, min_sj=0.1, quiet=True):
    """Mesh a single-volume STEP file. Returns (coords{tag: xyz}, conn[n,10] in CalculiX order, fixed_node_set, info)."""
    import gmsh
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0 if quiet else 1)
        gmsh.model.add("part")
        gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
        gmsh.model.occ.importShapes(str(step_path))
        gmsh.model.occ.synchronize()
        vols = gmsh.model.getEntities(3)
        if len(vols) != 1:
            raise RuntimeError(f"geometry must be ONE solid; STEP import found {len(vols)} volumes")
        volume = gmsh.model.occ.getMass(3, vols[0][1])

        fixed_surfs = []
        for box in fixed_boxes:
            found = [t for d, t in gmsh.model.getEntitiesInBoundingBox(*box, 2)]
            if not found:
                raise RuntimeError(f"fixed_boxes: no surface lies entirely inside box {box}. "
                                   "A box must fully enclose each surface you want fixed.")
            fixed_surfs += found
        fixed_surfs = sorted(set(fixed_surfs))
        gmsh.model.addPhysicalGroup(2, fixed_surfs, name="FIXED_SURFACES")

        gmsh.option.setNumber("Mesh.MeshSizeMax", h)
        gmsh.option.setNumber("Mesh.MeshSizeMin", h / 10)
        if curvature:
            gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", curvature)
        gmsh.model.mesh.generate(3)
        gmsh.model.mesh.optimize("Netgen")
        gmsh.model.mesh.setOrder(2)
        gmsh.model.mesh.optimize("HighOrderElastic")

        etypes, etags, enodes = gmsh.model.mesh.getElements(3)
        if list(etypes) != [11]:
            raise RuntimeError(f"expected only 10-node tets (Gmsh type 11), got {list(etypes)}")
        conn = np.array(enodes[0], dtype=np.int64).reshape(-1, 10)
        ntags, ncoords, _ = gmsh.model.mesh.getNodes()
        coords = {int(t): tuple(ncoords[3 * i:3 * i + 3]) for i, t in enumerate(ntags)}
        fixed = set()
        for s in fixed_surfs:
            nt, _, _ = gmsh.model.mesh.getNodes(2, s, includeBoundary=True)
            fixed.update(int(x) for x in nt)
        etl = list(map(int, etags[0]))
        q_sj = float(min(gmsh.model.mesh.getElementQualities(etl, "minSJ")))
    finally:
        gmsh.finalize()

    if q_sj < min_sj:
        raise RuntimeError(f"mesh rejected: min scaled Jacobian {q_sj:.3f} < {min_sj}. Try a smaller h or "
                           "remove tiny features from the geometry.")
    conn = conn[:, [0, 1, 2, 3, 4, 5, 6, 7, 9, 8]]               # Gmsh -> CalculiX mid-edge order
    match = _edge_order_match(coords, conn)
    if match < 0.999:
        raise RuntimeError(f"node ordering check failed ({match:.1%} of mid-edge nodes in expected place)")
    used = set(conn.ravel().tolist())
    fixed &= used
    if not fixed:
        raise RuntimeError("no nodes fixed: check fixed_boxes in design.py")
    return coords, conn, fixed, dict(volume_mm3=volume, n_elems=len(conn), n_nodes=len(used),
                                     n_fixed_nodes=len(fixed), n_fixed_surfaces=len(fixed_surfs), min_sj=q_sj)


def _payload_block(f, pl, coords, used, next_node, next_elem, k):
    """Write one rigidly tied payload. Returns (next_node, next_elem, n_patch_nodes)."""
    patch = pl["patch"]
    ax = AXES[patch["axis"]]
    o1, o2 = [i for i in range(3) if i != ax]
    c1, c2 = patch["center"]
    r2 = patch["radius"] ** 2
    nodes = sorted(t for t in used if abs(coords[t][ax] - patch["coord"]) < 1e-6
                   and (coords[t][o1] - c1) ** 2 + (coords[t][o2] - c2) ** 2 <= r2 + 1e-9)
    if len(nodes) < patch.get("min_nodes", 20):
        raise RuntimeError(f"payload {k}: only {len(nodes)} surface nodes found on the plane "
                           f"{patch['axis']} = {patch['coord']} within radius {patch['radius']} of {patch['center']}")
    m = pl["mass_kg"] * 1e-3                                       # kg -> tonne
    cg = pl["cg"]
    inertia = pl.get("inertia_t_mm2")
    if inertia:
        Ixx, Iyy, Izz = inertia
        P, Q, R = 3 * Ixx / m, 3 * Iyy / m, 3 * Izz / m
        a2, b2, c2 = (Q + R - P) / 2, (P + R - Q) / 2, (P + Q - R) / 2
        if min(a2, b2, c2) < 0:
            raise RuntimeError(f"payload {k}: inertia {inertia} violates the triangle inequality (not physical)")
        da, db, dc = math.sqrt(a2), math.sqrt(b2), math.sqrt(c2)
        offs = [(da, 0, 0), (-da, 0, 0), (0, db, 0), (0, -db, 0), (0, 0, dc), (0, 0, -dc)]
    else:
        offs = [(0, 0, 0)]                                         # point mass at the CG
    ref, rot = next_node, next_node + 1
    sats = list(range(next_node + 2, next_node + 2 + len(offs)))
    f.write("*NODE\n")
    f.write(f"{ref}, {cg[0]}, {cg[1]}, {cg[2]}\n{rot}, {cg[0]}, {cg[1]}, {cg[2]}\n")
    for s, (dx, dy, dz) in zip(sats, offs):
        f.write(f"{s}, {cg[0] + dx:.8g}, {cg[1] + dy:.8g}, {cg[2] + dz:.8g}\n")
    rb = nodes + sats
    f.write(f"*NSET, NSET=RBN{k}\n")
    for i in range(0, len(rb), 10):
        f.write(", ".join(map(str, rb[i:i + 10])) + ",\n")
    f.write(f"*RIGID BODY, NSET=RBN{k}, REF NODE={ref}, ROT NODE={rot}\n")
    f.write(f"*ELEMENT, TYPE=MASS, ELSET=PM{k}\n")
    for j, s in enumerate(sats):
        f.write(f"{next_elem + j}, {s}\n")
    f.write(f"*MASS, ELSET=PM{k}\n{m / len(sats):.8g}\n")
    return sats[-1] + 1, next_elem + len(sats), len(nodes)


def write_deck(inp_path, coords, conn, fixed, material, n_modes=6, payloads=(), node_file=False):
    used = sorted(set(conn.ravel().tolist()))
    patch_counts = []
    with open(inp_path, "w") as f:
        f.write("** generated by fea_kit (Gmsh C3D10 -> CalculiX)\n*NODE\n")
        for t in used:
            x, y, z = coords[t]
            f.write(f"{t}, {x:.8g}, {y:.8g}, {z:.8g}\n")
        f.write("*ELEMENT, TYPE=C3D10, ELSET=EALL\n")
        for i, row in enumerate(conn, start=1):
            f.write(f"{i}, " + ", ".join(map(str, row.tolist())) + "\n")
        f.write("*NSET, NSET=FIXED\n")
        fl = sorted(fixed)
        for i in range(0, len(fl), 10):
            f.write(", ".join(map(str, fl[i:i + 10])) + ",\n")
        nn, ne = used[-1] + 1, len(conn) + 1
        for k, pl in enumerate(payloads, start=1):
            nn, ne, npatch = _payload_block(f, pl, coords, set(used), nn, ne, k)
            patch_counts.append(npatch)
        f.write(f"*MATERIAL, NAME=MAT\n*ELASTIC\n{material['E_MPa']}, {material['nu']}\n"
                f"*DENSITY\n{material['rho_t_mm3']}\n")
        f.write("*SOLID SECTION, ELSET=EALL, MATERIAL=MAT\n*BOUNDARY\nFIXED, 1, 3\n")
        f.write(f"*STEP\n*FREQUENCY\n{n_modes}\n" + ("*NODE FILE\nU\n" if node_file else "") + "*END STEP\n")
    return patch_counts
