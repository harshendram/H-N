"""The Recall House: six rooms, a control cabin on the roof and a garden. Each room is one real part of the system.

Upstairs: the original text, the scales, the corrected text. Downstairs: the archive, the desk of the person who approves, the
cashier. All measures that the website needs as well come from web/src/world/house.json.
"""

import json
import math
from itertools import pairwise

import numpy as np
from scene import SHARED
from shapes import MATERIALS, Part, ball_mesh, bar, box, join, plate, rod, rounded, sweep, tube, turned

P = json.loads((SHARED / "house.json").read_text())
SIDE, MID, BACK, FRONT = P["side"], P["mid"], P["back"], P["front"]
HIGH, SLAB, ROOF, WALL, THIN = P["high"], P["slab"], P["roof"], P["wall"], P["thin"]
FLOORS, DOOR = P["floors"], P["door"]
ROOMS = [(-SIDE, -MID - THIN / 2), (-MID + THIN / 2, MID - THIN / 2), (MID + THIN / 2, SIDE)]
RND = np.random.default_rng(5)


def panel(w, h, thick, material, holes=(), step=0.28, reveal=None, rim=None, back=None) -> Part:
    """A wall with openings, standing on (0, 0) and looking towards +z. It has many points, so that baked light can change along it."""

    def lines(length, edges):
        out = set(np.linspace(0, length, max(2, round(length / step) + 1)).round(4))
        out = (
            {v for v in out if all(abs(v - e) > step * 0.3 for e in edges)}
            | {round(e, 4) for e in edges}
            | {0.0, round(length, 4)}
        )
        return sorted(v for v in out if 0 <= v <= length + 1e-6)

    xs = lines(w, [e for a in holes for e in (a[0], a[2])])
    ys = lines(h, [e for a in holes for e in (a[1], a[3])])
    nx, ny = len(xs) - 1, len(ys) - 1

    def solid(i, j):
        if not (0 <= i < nx and 0 <= j < ny):
            return False
        x, y = (xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2
        return not any(a[0] < x < a[2] and a[1] < y < a[3] for a in holes)

    v, n, t, m = [], [], [], []

    def quad(pts, normal, mat):
        k = len(v)
        v.extend(pts)
        n.extend([normal] * 4)
        m.extend([MATERIALS.index(mat)] * 4)
        t.extend([(k, k + 1, k + 2), (k, k + 2, k + 3)])

    f, b = thick / 2, -thick / 2
    for face, sign, mat in ((f, 1, material), (b, -1, back or material)):
        base = len(v)
        for y in ys:
            for x in xs:
                v.append((x, y, face))
                n.append((0, 0, sign))
                m.append(MATERIALS.index(mat))
        for j in range(ny):
            for i in range(nx):
                if solid(i, j):
                    a = base + j * (nx + 1) + i
                    c, d, e = a + 1, a + nx + 2, a + nx + 1
                    t += [(a, c, d), (a, d, e)] if sign > 0 else [(a, d, c), (a, e, d)]
    for j in range(-1, ny + 1):
        for i in range(-1, nx + 1):
            if not solid(i, j):
                continue
            x0, x1, y0, y1 = xs[i], xs[i + 1], ys[j], ys[j + 1]
            for di, dj, pts, normal in (
                (1, 0, [(x1, y0, f), (x1, y0, b), (x1, y1, b), (x1, y1, f)], (1, 0, 0)),
                (-1, 0, [(x0, y0, b), (x0, y0, f), (x0, y1, f), (x0, y1, b)], (-1, 0, 0)),
                (0, 1, [(x0, y1, f), (x1, y1, f), (x1, y1, b), (x0, y1, b)], (0, 1, 0)),
                (0, -1, [(x0, y0, b), (x1, y0, b), (x1, y0, f), (x0, y0, f)], (0, -1, 0)),
            ):
                if not solid(i + di, j + dj):
                    outer = not (0 <= i + di < nx and 0 <= j + dj < ny)
                    quad(pts, normal, (rim if outer else reveal) or material)
    return Part(v, n, t, m)


def flat(w, d, material, x, y, z, step=0.2, down=False, holes=()) -> Part:
    """A piece of floor or ceiling, one face only."""
    p = panel(w, d, 0.0, material, holes, step)
    keep = p.n[p.t[:, 0], 2] > 0.5
    p = Part(p.v, p.n, p.t[keep], p.m)
    used = np.unique(p.t)
    new = np.zeros(len(p.v), int)
    new[used] = np.arange(len(used))
    p = Part(p.v[used], p.n[used], new[p.t], p.m[used])
    return p.turn("x", 90).at(x, y, z) if down else p.turn("x", -90).at(x, y, z + d)


# The building


def window(w, h, arched=True, bars=(1, 2), shift=0.0) -> tuple[Part, Part]:
    """Frame and glass for an opening whose lower left corner is (0, 0). The upper corners are filled, which makes the arch."""
    r = w / 2
    top = h - r if arched else h
    around = (
        [(0, 0), (w, 0), (w, top)]
        + ([(r + r * math.cos(a), top + r * math.sin(a)) for a in np.linspace(0, math.pi, 17)[1:-1]] if arched else [])
        + [(0, top)]
    )
    if not arched:
        around = [(0, 0), (w, 0), (w, h), (0, h)]
    frame = [tube([(x, y, 0) for x, y in around], 0.03, "petrol", 6, closed=True)]
    if arched:
        for s in (0, 1):
            pts = [(0, h), (0, top)] + [
                (r - r * math.cos(a), top + r * math.sin(a)) for a in np.linspace(0, math.pi / 2, 9)[1:]
            ]
            corner = plate(pts, WALL + 0.003, "plaster").at(0, 0, -shift)
            frame.append(corner if s == 0 else corner.mirror("x").at(w, 0, 0))
    nx, ny = bars
    for i in range(1, nx + 1):
        x = w * i / (nx + 1)
        frame.append(
            box(
                0.026, (h if not arched else top + math.sqrt(max(0, r * r - (x - r) ** 2))) - 0.01, 0.03, "petrol", 0
            ).at(x, (h if not arched else top + math.sqrt(max(0, r * r - (x - r) ** 2))) / 2, 0)
        )
    for j in range(1, ny + 1):
        frame.append(box(w, 0.026, 0.03, "petrol", 0).at(r, top * j / (ny + (0 if arched else 1)), 0))
    pane = plate(around, 0.012, "pane")
    return join(frame), pane


def back_wall(x0, x1, y, openings) -> tuple[Part, Part]:
    w = x1 - x0
    holes = [(a - x0 - b / 2, c - y, a - x0 + b / 2, c - y + d) for a, c, b, d, _ in openings]
    wall = panel(w, HIGH, WALL, "plaster", holes, 0.24, back="outside").at(x0, y, BACK - WALL / 2)
    frames, panes = [wall], []
    for (a, c, b, d, arched), _ in zip(openings, holes, strict=True):
        f, g = window(b, d, arched, (1, 3), 0.03)
        frames.append(f.at(a - b / 2, c, BACK - WALL / 2 + 0.03))
        frames.append(box(b + 0.16, 0.035, 0.17, "oak", 0.008).at(a, c - 0.018, BACK + 0.045))
        panes.append(g.at(a - b / 2, c, BACK - WALL / 2 + 0.03))
    return join(frames), (join(panes) if panes else None)


# (middle x, sill y, width, height, arched) for each room, downstairs and upstairs
WINDOWS = {
    (0, 0): [], (0, 1): [], (0, 2): [(3.35, 0.95, 0.8, 1.95, True)],
    (1, 0): [(-7.55, 4.72, 0.74, 2.0, True), (-3.0, 4.72, 0.66, 2.0, True)], (1, 1): [(-1.72, 4.72, 0.66, 2.0, True)],
    (1, 2): [(7.55, 4.72, 0.74, 2.0, True), (3.0, 4.72, 0.66, 2.0, True)],
}  # fmt: skip


def shell() -> tuple[Part, Part]:
    depth = FRONT - BACK
    out, glass = [], []
    lift = P["lift"]
    for f, y in enumerate(FLOORS):
        for r, (x0, x1) in enumerate(ROOMS):
            w = x1 - x0
            holes = []
            if f == 1 and r == 1:  # the lift and the tube go through the floor
                a, z = lift["x"] - x0, FRONT - lift["z"]
                holes = [(a - 0.47, z - 0.47, a + 0.47, z + 0.47)]
            out.append(flat(w, depth, "parquet", x0, y, BACK, 0.24, holes=holes))
            a, z = lift["x"] - x0, lift["z"] - BACK
            ceiling = [(a - 0.47, z - 0.47, a + 0.47, z + 0.47)] if f == 0 and r == 1 else []
            out.append(flat(w, depth, "plaster", x0, y + HIGH, BACK, 0.4, down=True, holes=ceiling))
            wall, panes = back_wall(x0, x1, y, WINDOWS[f, r])
            out.append(wall)
            if panes:
                glass.append(panes)
            # skirting and beams
            out.append(box(w, 0.13, 0.025, "cream", 0.005).at((x0 + x1) / 2, y + 0.065, BACK + 0.0125))
            n = 5 if r != 1 else 4
            for i in range(n):
                x = x0 + w * (i + 0.5) / n
                out.append(box(0.13, 0.17, depth - 0.02, "oak", 0.012, cuts=0.7).at(x, y + HIGH - 0.085, 0))
        for x in (-MID, MID):  # partitions with a door near the front
            hole = (DOOR["from"] - BACK, 0.0, DOOR["to"] - BACK, DOOR["high"])
            p = panel(depth, HIGH, THIN, "plaster", [hole], 0.24, rim="petrol")
            out.append(p.turn("y", -90).at(x, y, BACK))
            wide = DOOR["to"] - DOOR["from"]
            out.append(
                box(THIN + 0.03, 0.03, wide, "oak", 0.006).at(x, y - 0.007, (DOOR["from"] + DOOR["to"]) / 2)
            )  # threshold
            for sx in (-1, 1):  # door case
                cx = x + sx * (THIN / 2 + 0.01)
                for z in (DOOR["from"] - 0.04, DOOR["to"] + 0.04):
                    out.append(
                        box(0.022, DOOR["high"] + 0.08, 0.085, "oak", 0.006).at(cx, y + DOOR["high"] / 2 + 0.04, z)
                    )
                out.append(
                    box(0.022, 0.085, wide + 0.165, "oak", 0.006).at(
                        cx, y + DOOR["high"] + 0.04, (DOOR["from"] + DOOR["to"]) / 2
                    )
                )
        for side in (-1, 1):  # outer walls, each with two windows
            opening = (
                [(0.75, 0.92, 1.75, 2.92), (3.55, 0.92, 4.75, 2.92)]
                if not (f == 0 and side > 0)
                else [(3.55, 0.92, 4.75, 2.92)]
            )
            p = panel(
                depth,
                HIGH,
                WALL,
                "plaster" if side > 0 else "outside",
                opening,
                0.24,
                back="outside" if side > 0 else "plaster",
                rim="petrol",
            )
            out.append(p.turn("y", -90).at(side * (SIDE + WALL / 2), y, BACK))
            for a, b, c, d in opening:
                fr, g = window(c - a, d - b, True, (1, 3))
                fr, g = (q.turn("y", -90).at(side * (SIDE + WALL / 2), y + b, BACK + a) for q in (fr, g))
                out.append(fr)
                glass.append(g)
    # slabs and roof edge: the cut through the house
    wide = 2 * (SIDE + WALL)
    for y0, y1 in ((-0.3, 0.0), (HIGH, FLOORS[1]), (FLOORS[1] + HIGH, ROOF)):
        out.append(
            box(wide, y1 - y0 - 0.006, 0.05, "petrol", 0.004, cuts=0.6).at(0, (y0 + y1) / 2 - 0.003, FRONT - 0.02)
        )
        out.append(box(wide + 0.02, 0.018, 0.02, "brass", 0).at(0, y1 - 0.012, FRONT + 0.004))
        for s in (-1, 1):
            out.append(
                box(0.05, y1 - y0, depth + WALL, "outside", 0.004, cuts=0.6).at(
                    s * (SIDE + WALL - 0.02), (y0 + y1) / 2, -WALL / 2
                )
            )
    for s in (-1, 1):  # corner line of the cut
        out.append(box(0.02, ROOF + 0.3, 0.02, "brass", 0).at(s * (SIDE + 0.012), ROOF / 2 - 0.15, FRONT + 0.004))
    # low glass along the front of the upper floor
    for x0, x1 in ROOMS:
        glass.append(box(x1 - x0 - 0.1, 0.62, 0.012, "pane", 0).at((x0 + x1) / 2, FLOORS[1] + 0.35, FRONT - 0.06))
        out.append(rod(0.02, x1 - x0 - 0.06, "brass", 10).at((x0 + x1) / 2, FLOORS[1] + 0.68, FRONT - 0.06))
        for x in np.linspace(x0 + 0.05, x1 - 0.05, 4 if x1 - x0 > 5 else 3):
            out.append(rod(0.013, 0.68, "brass", 8, "y").at(x, FLOORS[1] + 0.34, FRONT - 0.06))
    return join(out), join(glass)


LIGHTS: list[tuple[float, float, float]] = []  # where a ceiling lamp hangs, for the light that is baked


def pendant(x, y, z, drop=0.85, size=0.24) -> Part:
    """`y` is the ceiling."""
    LIGHTS.append((x, y - drop - 0.24, z))
    shade = turned(
        [
            (0.045, 0.0),
            (0.06, 0.012),
            (0.09, -0.03),
            (size * 0.8, -0.13),
            (size, -0.21),
            (size - 0.012, -0.212),
            (size * 0.78, -0.135),
            (0.08, -0.045),
            (0.0, -0.03),
        ],
        "petrol",
        24,
    )
    bulb = turned([(0.0, -0.2), (0.045, -0.185), (0.062, -0.145), (0.045, -0.1), (0.0, -0.085)], "lamp", 14)
    return join(
        [
            rod(0.006, drop, "brass", 6, "y").at(0, -drop / 2, 0),
            turned([(0.0, 0.0), (0.06, 0.0), (0.055, -0.025), (0.0, -0.03)], "brass", 16),
            join([shade, bulb]).at(0, -drop, 0),
        ]
    ).at(x, y, z)


# Plants


def leaf(length, wide, bend, material, steps=4) -> Part:
    """A bent leaf that starts at the origin and grows towards +z. Both sides are drawn."""
    v, n, t = [], [], []
    for i in range(steps + 1):
        s = i / steps
        w = wide / 2 * math.sin(math.pi * min(1, 0.12 + 0.88 * s) ** 0.8) * (1 if i < steps else 0.05)
        a = bend * s
        y, z = length * (math.sin(0.5 - a) + 0.02) * s * 0.9, length * math.cos(0.5 - a) * s
        for q in (-1, 0, 1):
            v.append((q * w, y + abs(q) * w * 0.35, z))
            n.append((-q * 0.35, 0.9, 0.2 * a))
    for i in range(steps):
        for q in (0, 1):
            k = i * 3 + q
            t += [(k, k + 3, k + 4), (k, k + 4, k + 1)]
    front = Part(v, np.asarray(n) / np.linalg.norm(n, axis=1, keepdims=True), t, [MATERIALS.index(material)] * len(v))
    return join([front, Part(front.v, -front.n, front.t[:, ::-1], front.m)])


def potted(high=1.1, leaves=13, material="leaf", pot="clay", wide=0.2, seed=1) -> Part:
    r = np.random.default_rng(seed)
    p = turned(
        [
            (0.0, 0.0),
            (0.13, 0.0),
            (0.14, 0.01),
            (0.178, 0.27),
            (0.192, 0.275),
            (0.192, 0.32),
            (0.17, 0.322),
            (0.165, 0.29),
            (0.0, 0.285),
        ],
        pot,
        22,
    )
    parts = [p, turned([(0.0, 0.29), (0.162, 0.288)], "soil", 16)]
    for i in range(leaves):
        a, tall = i * 2.399 + r.uniform(-0.2, 0.2), high * r.uniform(0.35, 1.0)
        out = 0.06 + 0.24 * (1 - tall / high) + 0.08
        top = (out * math.cos(a), 0.28 + (high - 0.28) * tall / high * 0.82, out * math.sin(a))
        parts.append(
            tube(
                [
                    (0.03 * math.cos(a), 0.28, 0.03 * math.sin(a)),
                    (top[0] * 0.5, 0.28 + (top[1] - 0.28) * 0.6, top[2] * 0.5),
                    top,
                ],
                0.007,
                "leafpale",
                5,
            )
        )
        size = r.uniform(0.8, 1.15) * (0.28 + 0.18 * tall / high)
        parts.append(
            leaf(size, wide * size * 3.1, r.uniform(0.9, 1.5), material).turn("y", 90 - math.degrees(a)).at(*top)
        )
    return join(parts)


def foliage(centre, radii, count, size, material="leaf", seed=2) -> Part:
    """A cloud of small leaves on a ball, for bushes and trees."""
    r = np.random.default_rng(seed)
    v, n, t = [], [], []
    for i in range(count):
        u = 1 - 2 * (i + 0.5) / count
        a = i * 2.39996
        d = np.array((math.sqrt(1 - u * u) * math.cos(a), u, math.sqrt(1 - u * u) * math.sin(a)))
        c = np.array(centre) + d * np.array(radii) * r.uniform(0.72, 1.04)
        side = np.cross(d, r.normal(size=3))
        side /= np.linalg.norm(side)
        up = np.cross(side, d) + d * r.uniform(0.2, 0.9)
        up /= np.linalg.norm(up)
        s = size * r.uniform(0.7, 1.25)
        k = len(v)
        v += [c - up * s * 0.6, c + side * s * 0.36, c + up * s, c - side * s * 0.36]
        n += [tuple(d * 0.85 + np.array((0, 0.35, 0)))] * 4
        t += (
            [(k, k + 1, k + 2), (k, k + 2, k + 3)]
            if np.dot(np.cross(v[k + 1] - v[k], v[k + 2] - v[k]), d) > 0
            else [(k, k + 2, k + 1), (k, k + 3, k + 2)]
        )
    n = np.asarray(n) / np.linalg.norm(n, axis=1, keepdims=True)
    return Part(v, n, t, [MATERIALS.index(material)] * len(v))


def tree(high=5.2, seed=3) -> Part:
    r = np.random.default_rng(seed)
    trunk = [(0, 0, 0), (0.08, high * 0.2, 0.05), (-0.04, high * 0.4, 0.0), (0.05, high * 0.6, 0.04)]
    parts = [tube(trunk, 0.13, "bark", 9)]
    for i in range(7):
        a, h = i * 2.4, high * (0.5 + 0.05 * i)
        end = (
            1.05 * math.cos(a) * r.uniform(0.7, 1.1),
            h + r.uniform(0.5, 1.0),
            1.05 * math.sin(a) * r.uniform(0.7, 1.1),
        )
        parts.append(tube([(0.02, h - 0.55, 0.02), (end[0] * 0.45, h - 0.05, end[2] * 0.45), end], 0.05, "bark", 6))
        parts.append(foliage(end, (0.86, 0.66, 0.86), 210, 0.17, "leafpale" if i % 3 else "leaf", 10 + i))
    parts.append(foliage((0, high * 0.93, 0), (1.05, 0.8, 1.05), 260, 0.17, "leafpale", 30))
    return join(parts)


# Rooms

PASS = P["tubes"]["left"][3][1]  # height of the tube that passes the agents


def rack(q, frame="oak") -> Part:
    """Pigeonholes. Every hole belongs to one decision."""
    w, h, d = q["cols"] * q["col"], q["rows"] * q["row"], 0.25
    x0, y0, z = q["left"], q["low"], q["z"] - 0.045
    parts = [panel(w, h, 0.02, "hollow", (), 0.3).at(x0, y0, BACK + 0.02)]
    for i in range(q["cols"] + 1):
        parts.append(box(0.013, h, d, frame, 0).at(x0 + i * q["col"], y0 + h / 2, z))
    for j in range(q["rows"] + 1):
        parts.append(box(w, 0.013, d - 0.006, frame, 0).at(x0 + w / 2, y0 + j * q["row"], z - 0.003))
    for s in (-1, 1):
        parts.append(
            box(0.07, h + 0.17, d + 0.05, frame, 0.012, 2).at(x0 + w / 2 + s * (w / 2 + 0.035), y0 + h / 2, z + 0.01)
        )
    parts.append(box(w + 0.2, 0.075, d + 0.09, frame, 0.014, 2).at(x0 + w / 2, y0 + h + 0.045, z + 0.02))
    parts.append(box(w + 0.14, y0 - 0.02, d + 0.03, frame, 0.01).at(x0 + w / 2, (y0 - 0.02) / 2, z + 0.0))
    return join(parts)


def frame(board) -> Part:
    """Holds one of the texts that the website paints."""
    b = P["boards"][board]
    w, h = b["wide"], b["high"]
    parts = [box(w, h, 0.02, "paper", 0).at(0, 0, 0)]
    for s in (-1, 1):
        parts.append(box(w + 0.11, 0.055, 0.055, "oak", 0.01).at(0, s * (h / 2 + 0.0275), 0.012))
        parts.append(box(0.055, h, 0.055, "oak", 0.01).at(s * (w / 2 + 0.0275), 0, 0.012))
    return join(parts).at(b["x"], b["y"], BACK + 0.02)


def counter(side: int) -> Part:
    """The long table of the four agents. The tube with the decisions runs along it."""
    c, y = P["counter"], FLOORS[1]
    x0, x1, d = c["from"], c["to"], c["front"] - c["back"]
    x, z = (x0 + x1) / 2, (c["front"] + c["back"]) / 2
    parts = [box(x1 - x0 + 0.1, 0.05, d + 0.1, "oak", 0.014, 2, cuts=0.3).at(x, y + c["high"] - 0.025, z)]
    parts.append(
        box(x1 - x0, c["high"] - 0.12, 0.04, "petrolpale", 0.006, cuts=0.3).at(
            x, y + 0.07 + (c["high"] - 0.12) / 2, c["front"] - 0.03
        )
    )
    n = 24
    for i in range(n + 1):  # fluted front
        parts.append(
            rod(0.026, c["high"] - 0.13, "petrolpale", 8, "y", caps=False).at(
                x0 + (x1 - x0) * i / n, y + 0.07 + (c["high"] - 0.12) / 2, c["front"] - 0.012
            )
        )
    parts.append(box(x1 - x0 + 0.02, 0.07, d - 0.06, "petroldeep", 0.004).at(x, y + 0.035, z - 0.02))
    for s in (x0 + 0.02, x1 - 0.02):
        parts.append(
            box(0.04, c["high"] - 0.08, d - 0.04, "petrolpale", 0.006, cuts=0.3).at(
                s, y + 0.06 + (c["high"] - 0.08) / 2, z - 0.01
            )
        )
    for i, ax in enumerate(P["agents"]["at"]):
        # a name plate, a page under the eyes of the agent, and a cradle for the tube
        parts.append(box(0.78, 0.155, 0.02, "brass", 0.005).at(ax, y + 0.44, c["front"] + 0.02))
        parts.append(box(0.75, 0.125, 0.006, "cream", 0).at(ax, y + 0.44, c["front"] + 0.031))
        page = join(
            [
                plate(rounded(0.21, 0.28, 0.006, 2), 0.004, "paper"),
                *(
                    box(0.15 - 0.03 * (k % 3), 0.006, 0.001, "print", 0).at(-0.01 * (k % 3), 0.09 - 0.028 * k, 0.003)
                    for k in range(7)
                ),
            ]
        )
        parts.append(page.turn("x", -90).turn("y", 4 + 5 * i).at(ax - 0.14, y + c["high"] + 0.004, c["back"] + 0.17))
        parts.append(ring_stand(ax + 0.55 if i else ax + 0.3, y + c["high"], -0.15))
    parts.append(ring_stand(x0 + 0.12, y + c["high"], -0.15))
    up = P["agents"]["up"]  # the agents stand a little higher, so that their tools can be seen
    parts.append(box(x1 - x0 + 0.1, up, 1.0, "oakdark", 0.01, cuts=0.35).at(x, y + up / 2, P["agents"]["z"] - 0.02))
    lamp = desk_lamp().at(x0 + 0.36, y + c["high"], c["back"] + 0.14)
    parts += [lamp, books(5, 4).at(x1 - 0.28, y + c["high"], c["back"] + 0.13)]
    p = join(parts)
    return p if side > 0 else p.mirror("x")


def ring_stand(x, y, z) -> Part:
    r = P["tube"] + 0.012
    ring = tube(
        [(0, r * math.cos(a), r * math.sin(a)) for a in [2 * math.pi * i / 22 for i in range(22)]],
        0.014,
        "brass",
        6,
        closed=True,
    )
    h = 0.16 - r
    return join(
        [
            ring.at(0, 0.16, 0),
            box(0.05, max(0.02, h), 0.05, "brass", 0.004).at(0, h / 2, 0),
            box(0.09, 0.014, 0.15, "brass", 0.004).at(0, 0.007, 0),
        ]
    ).at(x, y, z)


def desk_lamp() -> Part:
    return join([
        turned([(0, 0), (0.085, 0), (0.085, 0.014), (0.02, 0.03), (0.0, 0.03)], "brass", 20),
        rod(0.009, 0.36, "brass", 8, "y").at(0, 0.2, 0),
        turned([(0.045, 0.40), (0.052, 0.40), (0.125, 0.30), (0.118, 0.30), (0.04, 0.392), (0.0, 0.392)], "petrol", 22),
        turned([(0, 0.30), (0.035, 0.315), (0.045, 0.345), (0.0, 0.385)], "lamp", 12),
    ])  # fmt: skip


def books(n, seed, lying=False) -> Part:
    r = np.random.default_rng(seed)
    parts, x = [], 0.0
    for i in range(n):
        t, h, d = r.uniform(0.024, 0.045), r.uniform(0.2, 0.27), r.uniform(0.15, 0.18)
        m = ("petrol", "cream", "clay", "petrolpale", "oakdark", "linen", "petroldeep")[int(r.integers(7))]
        cover = join([box(t, h, d, m, 0.004), box(t * 0.72, h - 0.014, d, "paper", 0).at(0, 0, -0.004)])
        parts.append(cover.turn("z", r.uniform(-2, 2) if i < n - 1 else -7).at(x + t / 2, h / 2, 0))
        x += t + 0.003
    p = join(parts).at(-x / 2, 0, 0)
    return p.turn("z", 90) if lying else p


def agents_room(side: int) -> Part:
    y, parts = FLOORS[1], [counter(side)]
    parts.append(frame("corrected" if side > 0 else "original"))
    # a runner on the floor in front of the counter
    parts.append(box(4.4, 0.012, 1.15, "linen", 0.004, cuts=0.35).at(side * 5.2, y + 0.006, 1.35))
    for z in (0.83, 1.87):
        parts.append(box(4.4, 0.014, 0.05, "petrol", 0.002).at(side * 5.2, y + 0.0075, z))
    parts.append(
        potted(1.5, 15, "leaf", "clay", 0.2, 4 + side).at(side * 7.7, y, -2.5)
        if side > 0
        else potted(1.35, 13, "leaf", "cream", 0.2, 9).at(side * 7.7, y, -2.5)
    )
    parts.append(potted(0.8, 10, "leafpale", "petrol", 0.22, 12 + side).at(side * 7.65, y, 2.35))
    parts.append(pendant(side * 7.62, y + HIGH, 0.6, 0.6))
    parts.append(pendant(side * 2.95, y + HIGH, 0.6, 0.6))
    # a low shelf below the text
    parts += [
        box(2.4, 0.04, 0.3, "oak", 0.01, cuts=0.4).at(side * 5.25, y + 0.72, BACK + 0.17),
        box(2.4, 0.04, 0.3, "oak", 0.01, cuts=0.4).at(side * 5.25, y + 0.36, BACK + 0.17),
    ]
    for sx in (-1.2, 0, 1.2):
        parts.append(box(0.04, 0.72, 0.3, "oak", 0.008).at(side * 5.25 + sx, y + 0.36, BACK + 0.17))
    for i, sx in enumerate((-0.8, -0.3, 0.35, 0.9)):
        parts.append(books(7, 20 + i).at(side * 5.25 + sx, y + (0.38 if i % 2 else 0.74), BACK + 0.17))
    return join(parts)


def scales_room() -> Part:
    y, z = FLOORS[1], P["scale"]["z"]
    parts = [frame("scales")]
    parts.append(
        turned([(0, 0), (0.72, 0), (0.75, 0.02), (0.75, 0.10), (0.72, 0.12), (0.0, 0.12)], "oak", 40).at(0, y, z)
    )
    parts.append(
        turned(
            [
                (0, 0.12),
                (0.36, 0.12),
                (0.37, 0.14),
                (0.35, 0.17),
                (0.2, 0.2),
                (0.12, 0.27),
                (0.075, 0.36),
                (0.06, 0.6),
                (0.085, 0.66),
                (0.085, 0.7),
                (0.055, 0.74),
                (0.045, 1.2),
                (0.07, 1.26),
                (0.07, 1.3),
                (0.04, 1.34),
                (0.036, 1.74),
                (0.06, 1.77),
                (0.06, 1.94),
                (0.036, 1.97),
                (0.02, 2.06),
                (0.045, 2.1),
                (0.045, 2.14),
                (0.0, 2.17),
            ],
            "brass",
            28,
        ).at(0, y, z)
    )
    # nozzles at the ends of the two tubes
    for s in (-1, 1):
        parts.append(collar(P["tube"] + 0.004, 0.07).at(s * 1.53, PASS, z))
        parts.append(tube([(s * 1.66, y, z), (s * 1.66, PASS - 0.12, z)], 0.02, "brass", 8))
        parts.append(
            turned([(0, 0), (0.12, 0), (0.12, 0.015), (0.03, 0.03), (0, 0.03)], "brass", 18).at(s * 1.66, y, z)
        )
    # the funnel behind the scales
    fx, fy, fz = P["funnel"]
    parts.append(
        turned(
            [
                (0.13, -0.14),
                (0.15, -0.05),
                (0.27, 0.06),
                (0.31, 0.12),
                (0.325, 0.12),
                (0.325, 0.10),
                (0.285, 0.05),
                (0.165, -0.06),
                (0.145, -0.14),
            ],
            "brass",
            32,
        ).at(fx, fy, fz)
    )
    parts.append(collar(P["tube"] + 0.02, 0.05, "y").at(fx, y + 0.02, fz))
    parts.append(box(1.7, 0.012, 1.7, "linen", 0.004, cuts=0.4).turn("y", 45).at(0, y + 0.006, z))
    parts.append(potted(1.05, 11, "leafpale", "clay", 0.2, 31).at(-1.95, y, -2.6))
    parts += [pendant(-2.0, y + HIGH, 0.9, 0.55), pendant(2.0, y + HIGH, 0.9, 0.55)]
    return join(parts)


def collar(r, length, axis="x") -> Part:
    p = turned(
        [
            (r, -length / 2),
            (r + 0.03, -length / 2),
            (r + 0.036, -length / 2 + 0.008),
            (r + 0.036, length / 2 - 0.008),
            (r + 0.03, length / 2),
            (r, length / 2),
        ],
        "brass",
        26,
    )
    return {"y": p, "x": p.turn("z", 90), "z": p.turn("x", 90)}[axis]


def archive() -> Part:
    q = P["racks"]["archive"]
    parts = [rack(q)]
    top = q["low"] + q["rows"] * q["row"]
    # ladder on a rail
    rail = top + 0.03
    parts.append(
        rod(0.016, q["cols"] * q["col"] + 0.1, "brass", 8).at(q["left"] + q["cols"] * q["col"] / 2, rail, -2.56)
    )
    for s in (-0.2, 0.2):
        parts.append(bar((-7.72 + s, 0.0, -1.93), (-7.72 + s, rail + 0.05, -2.53), 0.045, 0.06, "oakdark", 0.008))
    for i in range(1, 9):
        k = i / 9
        parts.append(rod(0.014, 0.4, "oakdark", 8).at(-7.72, (rail + 0.05) * k, -1.93 - 0.6 * k))
    # the cabinet with the stored answers: many small drawers
    _cx, _cz, w, h, d = -3.55, 1.0, 1.0, 1.12, 0.5
    cab = [
        box(w, h, d, "oak", 0.014, 2, cuts=0.35).at(0, h / 2 + 0.06, 0),
        box(w - 0.06, 0.06, d - 0.06, "oakdark", 0).at(0, 0.03, 0),
        box(w + 0.06, 0.035, d + 0.06, "oakdark", 0.01).at(0, h + 0.075, 0),
    ]
    for i in range(6):
        for j in range(7):
            x, yy = -w / 2 + w * (i + 0.5) / 6, 0.09 + (h - 0.03) * (j + 0.5) / 7
            cab.append(box(w / 6 - 0.014, h / 7 - 0.016, 0.018, "oak", 0.004).at(x, yy, d / 2 + 0.006))
            cab.append(box(0.06, 0.034, 0.004, "cream", 0).at(x, yy + 0.022, d / 2 + 0.017))
            cab.append(ball_mesh(0.011, "brass", 6, 4).at(x, yy - 0.03, d / 2 + 0.024))
    parts.append(join(cab).turn("y", 90).at(-SIDE + 0.32, 0, 1.55))
    parts += [desk_lamp().at(-SIDE + 0.32, h + 0.09, 1.25), books(5, 41, True).at(-SIDE + 0.3, h + 0.2, 1.85)]
    # intake of the tube: a brass mouth on a pedestal
    x, yy, z = P["tubes"]["draw"][0]
    parts.append(
        turned(
            [(0.128, 0.02), (0.15, -0.06), (0.24, -0.16), (0.25, -0.19), (0.236, -0.19), (0.14, -0.075), (0.115, 0.02)],
            "brass",
            30,
        ).at(x, yy, z)
    )
    parts.append(
        join(
            [
                rod(0.02, 1.0, "brass", 8, "y").at(0.24, 0.62, 0),
                turned([(0, 0), (0.2, 0), (0.2, 0.03), (0.05, 0.06), (0, 0.06)], "brass", 24).at(0.24, 0.0, 0),
                rod(0.014, 0.12, "brass", 8).at(0.19, 1.12, 0),
            ]
        ).at(x, 0, z)
    )
    # reading table
    t = [
        turned([(0, 0.72), (0.52, 0.72), (0.54, 0.735), (0.54, 0.76), (0.52, 0.775), (0, 0.775)], "oak", 40),
        turned([(0, 0), (0.25, 0), (0.26, 0.02), (0.06, 0.06), (0.045, 0.3), (0.06, 0.66), (0.14, 0.72)], "petrol", 24),
    ]
    parts.append(join(t).at(-5.0, 0, 0.9))
    parts += [
        books(4, 47, True).at(-5.18, 0.86, 0.95),
        cards(6, 50).at(-4.78, 0.777, 0.85),
        stool().at(-4.2, 0, 1.35),
        stool().at(-5.85, 0, 1.3),
    ]
    parts.append(box(2.9, 0.012, 2.0, "felt", 0.004, cuts=0.35).at(-5.0, 0.006, 1.05))
    parts.append(potted(1.2, 13, "leaf", "petrol", 0.2, 52).at(-7.7, 0, 2.5))
    parts += [pendant(-7.7, HIGH, 1.4, 1.0, 0.27)]
    return join(parts)


def cards(n, seed) -> Part:
    r = np.random.default_rng(seed)
    one = plate(rounded(0.17, 0.115, 0.008, 2), 0.003, "paper").turn("x", -90)
    return join(
        [
            one.turn("y", r.uniform(-40, 40)).at(r.uniform(-0.1, 0.1), 0.003 + 0.004 * i, r.uniform(-0.1, 0.1))
            for i in range(n)
        ]
    )


def stool() -> Part:
    legs = [
        tube(
            [(0.12 * math.cos(a), 0.44, 0.12 * math.sin(a)), (0.19 * math.cos(a), 0.0, 0.19 * math.sin(a))],
            0.014,
            "oakdark",
            7,
        )
        for a in [0.4 + 2 * math.pi * i / 4 for i in range(4)]
    ]
    return join(
        [*legs, turned([(0, 0.43), (0.18, 0.43), (0.195, 0.445), (0.195, 0.475), (0.18, 0.49), (0, 0.49)], "clay", 26)]
    )


def your_desk() -> Part:
    q = P["desk"]
    x, z, w, d, h = q["x"], q["z"], q["wide"], q["deep"], q["high"]
    parts = [rack(P["racks"]["recalled"]), frame("desk")]
    parts.append(box(w, 0.055, d, "oak", 0.018, 2, cuts=0.25).at(x, h - 0.0275, z))
    parts.append(box(1.0, 0.012, 0.62, "felt", 0.005).at(x - 0.5, h + 0.006, z + 0.08))
    for s in (-1, 1):
        px = x + s * (w / 2 - 0.36)
        parts.append(box(0.62, h - 0.1, d - 0.14, "petrol", 0.012, 2, cuts=0.3).at(px, 0.045 + (h - 0.1) / 2, z))
        for k in range(3):
            parts.append(box(0.54, 0.185, 0.016, "petrol", 0.005).at(px, 0.16 + 0.21 * k, z + d / 2 - 0.066))
            parts.append(rod(0.008, 0.16, "brass", 8).at(px, 0.17 + 0.21 * k, z + d / 2 - 0.04))
    parts.append(box(w - 1.3, h - 0.24, 0.03, "petrol", 0.004, cuts=0.3).at(x, 0.2 + (h - 0.24) / 2, z + d / 2 - 0.1))
    # the form that is approved, and a tray for what is unclear
    form = join([plate(rounded(0.42, 0.56, 0.008, 2), 0.005, "paper"), box(0.3, 0.03, 0.001, "petrol", 0).at(-0.02, 0.21, 0.004),
                 *(box(0.33 - 0.05 * (k % 3), 0.009, 0.001, "print", 0).at(-0.012 * (k % 3), 0.14 - 0.035 * k, 0.004) for k in range(6)), box(0.17, 0.09, 0.001, "linen", 0).at(0.08, -0.2, 0.004)])  # fmt: skip
    parts.append(form.turn("x", -90).at(x - 0.5, h + 0.016, z + 0.1))
    t = P["tray"]
    tw, td = t["cols"] * t["col"] + 0.06, t["rows"] * t["row"] + 0.06
    parts.append(box(tw, 0.016, td, "oakdark", 0.003).at(t["x"], h + 0.012, t["z"]))
    for s in (-1, 1):
        parts.append(box(tw, 0.07, 0.016, "oakdark", 0.004).at(t["x"], h + 0.035, t["z"] + s * td / 2))
        parts.append(box(0.016, 0.07, td, "oakdark", 0.004).at(t["x"] + s * tw / 2, h + 0.035, t["z"]))
    parts += [desk_lamp().scale(1.15, 1.15, 1.15).at(x + 0.12, h, z - 0.4), mug().at(x - 1.12, h, z + 0.36)]
    # the inbox: a queue of recalls that wait
    parts.append(box(3.6, 0.012, 2.6, "linen", 0.004, cuts=0.35).at(0, 0.006, 0.9))
    for s in (-1.22, 1.22):
        parts.append(box(3.6, 0.014, 0.06, "clay", 0.002).at(0, 0.0075, 0.9 + s))
    parts.append(chair().turn("y", 180).at(x - 0.45, 0, z + 1.12))
    # mouth of the tube to the cashier
    mx, my, mz = P["tubes"]["paid"][0]
    parts.append(
        turned(
            [(0.128, 0.0), (0.15, 0.07), (0.215, 0.13), (0.225, 0.155), (0.21, 0.155), (0.14, 0.085), (0.115, 0.0)],
            "brass",
            30,
        )
        .turn("z", 90)
        .at(mx, my, mz)
    )
    parts += [pendant(1.95, HIGH, 1.1, 0.8, 0.27), pendant(-2.0, HIGH, 1.1, 0.8, 0.27)]
    return join(parts)


def mug() -> Part:
    ring = tube(
        [(0.044 + 0.026 * math.cos(a), 0.05 + 0.028 * math.sin(a), 0) for a in np.linspace(-1.5, 1.5, 9)],
        0.006,
        "clay",
        6,
    )
    return join(
        [
            turned(
                [(0, 0), (0.038, 0), (0.044, 0.008), (0.044, 0.095), (0.038, 0.095), (0.037, 0.075), (0, 0.075)],
                "clay",
                20,
            ),
            ring,
        ]
    )


def chair() -> Part:
    legs = [
        tube([(sx * 0.2, 0.44, sz * 0.18), (sx * 0.25, 0.0, sz * 0.23)], 0.016, "oakdark", 7)
        for sx in (-1, 1)
        for sz in (-1, 1)
    ]
    back = [tube([(sx * 0.2, 0.44, -0.18), (sx * 0.22, 0.86, -0.27)], 0.016, "oakdark", 7) for sx in (-1, 1)]
    rest = plate(rounded(0.5, 0.26, 0.08, 5), 0.045, "clay", 0.012, 2).turn("x", -11).at(0, 0.79, -0.25)
    return join([*legs, *back, rest, box(0.5, 0.075, 0.47, "clay", 0.03, 3).at(0, 0.47, 0)])


def cashier() -> Part:
    x, y, z = P["slot"]
    parts = [frame("cashier")]
    w = 2.5
    parts.append(box(w, 0.055, 0.86, "oak", 0.016, 2, cuts=0.3).at(x + 0.3, 0.955, z + 0.05))
    parts.append(box(w - 0.1, 0.86, 0.66, "petrol", 0.012, cuts=0.3).at(x + 0.3, 0.5, z + 0.05))
    for i in range(7):
        parts.append(
            box(0.29, 0.6, 0.014, "petrol", 0.006).at(
                x + 0.3 - w / 2 + 0.05 + (w - 0.1) * (i + 0.5) / 7, 0.5, z + 0.05 + 0.335
            )
        )
    parts.append(box(w - 0.06, 0.07, 0.7, "brass", 0.004).at(x + 0.3, 0.036, z + 0.05))
    # the paying machine: the tube runs through it
    m = [
        box(0.62, 0.52, 0.5, "shell", 0.05, 3),
        box(0.46, 0.17, 0.02, "face", 0.004).at(0, 0.11, 0.25),
        box(0.3, 0.03, 0.02, "ink", 0.004).at(0, -0.07, 0.25),
    ]
    m += [ball_mesh(0.026, "brass").at(-0.2 + 0.1 * i, -0.17, 0.253) for i in range(5)]
    parts.append(join(m).at(x, y + 0.03, z))
    for s in (-0.35, 0.35):
        parts.append(collar(P["tube"] + 0.004, 0.07).at(x + s, y, z))
    for i, n in enumerate((9, 6, 11, 4)):
        parts.append(
            join(
                [
                    rod(0.045, 0.011, "brass", 12, "y").at(
                        0.004 * math.sin(k * 3), 0.006 + 0.0125 * k, 0.004 * math.cos(k * 2)
                    )
                    for k in range(n)
                ]
            ).at(x + 0.72 + 0.12 * i, 0.983, z + 0.24 - 0.05 * (i % 2))
        )
    parts.append(
        join(
            [
                box(0.34, 0.03, 0.24, "oakdark", 0.006).at(0, 0.015, 0),
                *(box(0.09, 0.012, 0.2, "paper", 0).at(-0.1 + 0.1 * k, 0.036, 0) for k in range(3)),
            ]
        ).at(x + 1.2, 0.983, z + 0.18)
    )
    # the safe
    s = [
        box(1.15, 1.35, 0.72, "petroldeep", 0.04, 3, cuts=0.4).at(0, 0.735, 0),
        box(1.0, 1.18, 0.05, "petrol", 0.02, 2).at(0, 0.735, 0.36),
    ]
    s += [
        turned(
            [(0, 0.0), (0.21, 0.0), (0.215, 0.012), (0.205, 0.03), (0.17, 0.034), (0.165, 0.022), (0, 0.022)],
            "brass",
            32,
        )
        .turn("x", 90)
        .at(0, 0.8, 0.385)
    ]
    for i in range(3):
        s.append(rod(0.013, 0.44, "steel", 8).turn("z", 60 * i).at(0, 0.8, 0.45))
    s += [
        ball_mesh(0.035, "brass").at(0, 0.8, 0.45),
        box(0.05, 0.22, 0.05, "brass", 0.01).at(0.36, 0.8, 0.4),
        *(box(0.05, 0.16, 0.04, "steel", 0.008).at(-0.5, 0.735 + k, 0.39) for k in (-0.42, 0.42)),
    ]
    parts.append(join(s).turn("y", -90).at(SIDE - 0.42, 0, 1.0))
    parts += [
        books(6, 61).turn("y", -90).at(SIDE - 0.4, 1.41, 0.85),
        potted(0.62, 9, "leafpale", "clay", 0.24, 62).at(SIDE - 0.42, 1.41, 1.28),
    ]
    parts.append(box(3.1, 0.012, 1.5, "petrolpale", 0.004, cuts=0.35).at(5.3, 0.006, 1.2))
    parts += [stool().at(3.2, 0, -0.1), potted(1.35, 14, "leaf", "cream", 0.2, 64).at(2.98, 0, -2.5)]
    parts.append(queue_rope([3.95, 4.95, 5.95], 1.28))
    parts += [pendant(2.95, HIGH, 0.7, 0.8, 0.27), pendant(7.7, HIGH, 0.7, 0.8, 0.27)]
    return join(parts)


def queue_rope(xs, z) -> Part:
    """Brass posts with a cord between them, as in front of a bank counter."""
    post = join(
        [
            turned(
                [(0, 0), (0.15, 0), (0.15, 0.018), (0.05, 0.05), (0.019, 0.075), (0.019, 0.84), (0, 0.84)], "brass", 18
            ),
            ball_mesh(0.036, "brass", 14, 8).at(0, 0.865, 0),
            turned([(0.019, 0.775), (0.034, 0.785), (0.034, 0.805), (0.019, 0.815)], "brass", 14),
        ]
    )
    parts = [post.at(x, 0, z) for x in xs]
    for a, b in pairwise(xs):
        w = (b - a) / 2 - 0.034
        sag = [((a + b) / 2 + w * t, 0.795 - 0.2 * (1 - t * t), z) for t in np.linspace(-1, 1, 13)]
        parts.append(tube(sag, 0.017, "signal", 8))
    return join(parts)


def fittings() -> Part:
    """Everything of brass that holds the tubes: rings where they pass through walls and floors, and a ball where they part."""
    r = P["tube"] + 0.004
    parts = []
    for s in (-1, 1):
        parts += [collar(r, THIN + 0.07).at(s * MID, 3.22, -0.15), collar(r, THIN + 0.07).at(s * MID, PASS, -0.15)]
        parts += [
            collar(r, 0.05, "y").at(s * 7.76, HIGH - 0.02, -0.15),
            collar(r, 0.05, "y").at(s * 7.76, FLOORS[1] + 0.02, -0.15),
        ]
        for x in (3.9, 5.7):  # hangers below the ceiling
            parts += [collar(r, 0.04).at(s * x, 3.22, -0.15), rod(0.009, 0.14, "brass", 6, "y").at(s * x, 3.42, -0.15)]
    parts += [
        collar(r, THIN + 0.07).at(-MID, 3.22, -1.4),
        collar(r, THIN + 0.07).at(-MID, 3.22, -2.2),
        collar(r, THIN + 0.07).at(MID, 1.2, -1.3),
        collar(r, WALL + 0.07).at(SIDE + WALL / 2, 1.2, -1.3),
    ]
    # high above the return tube, or it would hide the number on the board behind it
    parts += [collar(r + 0.012, 0.05, "y").at(0, 3.37, -2.2), collar(r, 0.05, "y").at(0, HIGH - 0.02, -2.2)]
    parts += [ball_mesh(0.02, "brass").at(0, 3.22 + 0.19, -0.15)]
    # the return tube ends in an open row of slits above the shelves
    parts += [rod(0.009, 0.16, "brass", 6, "y").at(x, 3.42, -2.2) for x in (-6.4, -5.0, -3.6)] + [
        collar(r, 0.04).at(x, 3.22, -2.2) for x in (-6.4, -5.0, -3.6)
    ]
    # outside: the tube bends down into the letter box
    parts.append(collar(r, 0.05, "y").at(9.35, 0.76, -1.3))
    return join(parts)


def lift() -> tuple[Part, Part]:
    q = P["lift"]
    x, z, r = q["x"], q["z"], q["r"]
    parts = []
    for y in (0.03, 2.35, HIGH - 0.02, FLOORS[1] + 0.03, FLOORS[1] + 2.35):
        parts.append(
            turned([(r - 0.02, -0.03), (r + 0.03, -0.03), (r + 0.03, 0.03), (r - 0.02, 0.03)], "brass", 40).at(x, y, z)
        )
    parts.append(turned([(0, 0), (r - 0.03, 0), (r - 0.03, 0.03), (0, 0.03)], "petrol", 32).at(x, 0.01, z))
    for a in (30, 150, 210, 330):
        parts.append(
            rod(0.012, FLOORS[1] + 2.35, "brass", 6, "y").at(
                x + (r + 0.02) * math.cos(math.radians(a)),
                (FLOORS[1] + 2.35) / 2,
                z - (r + 0.02) * math.sin(math.radians(a)),
            )
        )
    glass = []
    for y0, y1 in ((0.05, HIGH), (FLOORS[1], FLOORS[1] + 2.35)):  # open towards the room
        pts = [(r * math.cos(math.radians(a)), r * math.sin(math.radians(a))) for a in np.linspace(-30, 210, 25)]
        v, n, t = [], [], []
        for px, pz in pts:
            v += [(x + px, y0, z - pz), (x + px, y1, z - pz)]
            n += [(px / r, 0, -pz / r)] * 2
        for i in range(len(pts) - 1):
            k = 2 * i
            t += [(k, k + 2, k + 3), (k, k + 3, k + 1)]
        glass.append(Part(v, n, t, [MATERIALS.index("pane")] * len(v)))
    return join(parts), join(glass)


# Roof and garden


def roof() -> tuple[Part, Part]:
    parts, glass = [], []
    w, d = 2 * (SIDE + WALL), FRONT - BACK + WALL
    parts.append(flat(w, d, "deck", -w / 2, ROOF, BACK - WALL, 0.35))
    for s in (-1, 1):
        parts.append(box(0.14, 0.42, d, "outside", 0.015, cuts=0.6).at(s * (w / 2 - 0.07), ROOF + 0.21, -WALL / 2))
        parts.append(box(0.2, 0.05, d + 0.06, "cream", 0.012, cuts=0.8).at(s * (w / 2 - 0.07), ROOF + 0.44, -WALL / 2))
    parts.append(box(w, 0.42, 0.14, "outside", 0.015, cuts=0.6).at(0, ROOF + 0.21, BACK - WALL + 0.07))
    parts.append(box(w + 0.06, 0.05, 0.2, "cream", 0.012, cuts=0.8).at(0, ROOF + 0.44, BACK - WALL + 0.07))
    glass.append(box(w - 0.3, 0.55, 0.012, "pane", 0).at(0, ROOF + 0.32, FRONT - 0.07))
    parts.append(rod(0.02, w - 0.2, "brass", 10).at(0, ROOF + 0.62, FRONT - 0.07))
    for x in np.linspace(-w / 2 + 0.1, w / 2 - 0.1, 11):
        parts.append(rod(0.013, 0.62, "brass", 8, "y").at(x, ROOF + 0.31, FRONT - 0.07))
    c, g = cabin()
    parts.append(c)
    glass.append(g)
    # left: a terrace
    parts += [
        parasol().at(-6.4, ROOF, -0.6),
        lounger().turn("y", 25).at(-6.7, ROOF, 0.5),
        lounger().turn("y", 12).at(-5.2, ROOF, 0.35),
    ]
    for x, z, k in ((-7.7, -2.55, 71), (-4.0, -2.5, 72), (-3.2, -2.6, 73), (3.5, -2.6, 74)):
        parts.append(
            planter(1.2, k).at(x, ROOF, z) if x > -7 else potted(1.3, 14, "leaf", "clay", 0.2, k).at(x, ROOF, z)
        )
    # right: the way to the AI model, a dish that looks at the sky, with a gauge for the shared limit
    parts.append(dish().at(6.5, ROOF, -0.9))
    parts.append(gauge().at(4.45, ROOF, 0.9))
    return join(parts), join(glass)


def cabin() -> tuple[Part, Part]:
    q, y = P["cabin"], ROOF
    s, z0, z1, h = q["side"], q["back"], q["front"], q["high"]
    d, parts, glass = z1 - z0, [], []
    parts.append(box(2 * s + 0.1, 0.1, d + 0.1, "petrol", 0.012, cuts=0.5).at(0, y + 0.05, (z0 + z1) / 2))
    parts.append(flat(2 * s, d, "parquet", -s, y + 0.102, z0, 0.3))
    parts.append(panel(2 * s, h, 0.12, "plaster", (), 0.3, back="outside").at(-s, y + 0.1, z0 + 0.06))
    parts.append(panel(d - 0.12, h, 0.08, "plaster", (), 0.3, rim="petrol").turn("y", -90).at(0, y + 0.1, z0 + 0.12))
    for x in (-s, 0, s):  # posts and rails
        parts.append(box(0.09, h, 0.09, "petrol", 0.01).at(x, y + 0.1 + h / 2, z1))
    for x in (-s, s):
        parts.append(box(0.09, h, 0.09, "petrol", 0.01).at(x, y + 0.1 + h / 2, z0 + 0.06))
        parts.append(box(0.07, 0.07, d, "petrol", 0.008).at(x, y + 0.85, (z0 + z1) / 2))
        glass.append(box(0.012, h - 0.1, d - 0.12, "pane", 0).at(x, y + 0.1 + h / 2, (z0 + z1) / 2))
        parts.append(panel(d, 0.74, 0.05, "petrol", (), 0.35).turn("y", -90).at(x, y + 0.1, z0))
    parts.append(box(2 * s, 0.07, 0.07, "petrol", 0.008).at(0, y + 0.85, z1))
    parts.append(panel(2 * s, 0.74, 0.05, "petrol", (), 0.35).at(-s, y + 0.1, z1))
    for x in (-s / 2, s / 2):
        glass.append(box(s - 0.12, h - 0.85, 0.012, "pane", 0).at(x, y + 0.88 + (h - 0.85) / 2, z1))
        parts.append(box(1.1, 0.24, 0.02, "cream", 0.006).at(x, y + 0.48, z1 + 0.036))
    # a wide flat roof
    parts.append(
        box(2 * s + 0.7, 0.13, d + 0.75, "petrol", 0.03, 2, cuts=0.6).at(0, y + h + 0.165, (z0 + z1) / 2 + 0.06)
    )
    parts.append(box(2 * s + 0.74, 0.025, d + 0.79, "brass", 0.004).at(0, y + h + 0.11, (z0 + z1) / 2 + 0.06))
    for i, side in enumerate((-1, 1)):
        x, m = side * s / 2, "light_a" if i == 0 else "light_b"
        parts.append(box(1.9, 0.03, 0.9, m, 0.006).at(x, y + h + 0.075, (z0 + z1) / 2))
        # console with a slanted top, two screens and four lamps: the four places of the worker
        parts.append(box(1.9, 0.72, 0.5, "petrolpale", 0.02, 2, cuts=0.4).at(x, y + 0.46, z1 - 0.52))
        parts.append(box(1.96, 0.045, 0.6, "oak", 0.01).turn("x", 9).at(x, y + 0.85, z1 - 0.52))
        for k in range(2):
            sx = x - 0.45 + 0.9 * k
            parts.append(
                join(
                    [
                        box(0.62, 0.4, 0.035, "petroldeep", 0.01),
                        box(0.56, 0.34, 0.006, f"screen_{'ab'[i]}", 0).at(0, 0, 0.018),
                        box(0.05, 0.16, 0.03, "steel", 0).at(0, -0.26, 0),
                    ]
                )
                .turn("y", 180)
                .turn("x", -8)
                .at(sx, y + 1.24, z1 - 0.42)
            )
        parts.append(
            join(
                [
                    rod(0.03, 0.07, "steel", 12, "y").at(0, 0.035, 0),
                    turned(
                        [(0.055, 0.06), (0.06, 0.06), (0.06, 0.13), (0.04, 0.17), (0, 0.18)], f"beacon_{'ab'[i]}", 16
                    ),
                ]
            ).at(side * (s - 0.25), y + h + 0.23, z1 - 0.1)
        )
    return join(parts), join(glass)


def parasol() -> Part:
    n, r = 8, 1.35
    v, _t = [(0, 2.55, 0)], []
    for i in range(n * 2):
        a = math.pi * i / n
        k = 1.0 if i % 2 == 0 else 0.955
        v.append((r * k * math.cos(a), 2.12 - (0.0 if i % 2 == 0 else -0.02), r * k * math.sin(a)))
    parts = []
    for i in range(n * 2):
        a, b = v[1 + i], v[1 + (i + 1) % (n * 2)]
        nn = np.cross(np.array(b) - v[0], np.array(a) - v[0])
        nn = nn / np.linalg.norm(nn)
        nn = nn if nn[1] > 0 else -nn
        tri = [v[0], a, b]
        ok = np.dot(np.cross(np.array(a) - v[0], np.array(b) - v[0]), nn) > 0
        m = MATERIALS.index("cream" if (i // 2) % 2 else "clay")
        parts.append(Part(tri, [nn] * 3, [(0, 1, 2) if ok else (0, 2, 1)], [m] * 3))
        parts.append(Part(tri, [-nn] * 3, [(0, 2, 1) if ok else (0, 1, 2)], [m] * 3))
    return join(
        [
            *parts,
            rod(0.026, 2.55, "oakdark", 10, "y").at(0, 1.27, 0),
            turned([(0, 0), (0.28, 0), (0.28, 0.06), (0.05, 0.09), (0, 0.09)], "petroldeep", 24),
            ball_mesh(0.035, "brass").at(0, 2.58, 0),
        ]
    )


def lounger() -> Part:
    seat = [
        box(0.62, 0.05, 1.05, "linen", 0.02, 2).turn("x", 4).at(0, 0.33, 0.25),
        box(0.62, 0.05, 0.78, "linen", 0.02, 2).turn("x", 48).at(0, 0.58, -0.5),
    ]
    legs = [
        tube(
            [(s * 0.3, 0.0, 0.7), (s * 0.3, 0.3, 0.62), (s * 0.3, 0.32, -0.25), (s * 0.3, 0.88, -0.76)],
            0.017,
            "oakdark",
            7,
        )
        for s in (-1, 1)
    ]
    legs += [tube([(s * 0.3, 0.0, -0.5), (s * 0.3, 0.33, -0.2)], 0.017, "oakdark", 7) for s in (-1, 1)]
    return join([*seat, *legs])


def planter(w, seed) -> Part:
    parts = [
        box(w, 0.36, 0.38, "petrol", 0.02, 2, cuts=0.4).at(0, 0.18, 0),
        box(w - 0.05, 0.02, 0.33, "soil", 0).at(0, 0.355, 0),
    ]
    r = np.random.default_rng(seed)
    for i in range(26):
        x = -w / 2 + 0.06 + (w - 0.12) * r.random()
        h = r.uniform(0.35, 0.75)
        parts.append(
            leaf(h, 0.045, r.uniform(0.1, 0.9), "leafpale" if i % 3 else "leaf", 3)
            .turn("x", -48)
            .turn("y", float(r.uniform(0, 360)))
            .at(x, 0.34, r.uniform(-0.1, 0.1))
        )
    return join(parts)


def dish() -> Part:
    r = 0.95
    bowl = turned(
        [
            (0.0, 0.0),
            (0.25, 0.018),
            (0.5, 0.075),
            (0.75, 0.17),
            (r, 0.30),
            (r + 0.02, 0.305),
            (r + 0.02, 0.29),
            (0.76, 0.145),
            (0.5, 0.05),
            (0.25, -0.008),
            (0.0, -0.025),
        ],
        "shell",
        44,
    )
    rim = turned([(r + 0.012, 0.285), (r + 0.034, 0.287), (r + 0.034, 0.315), (r + 0.012, 0.317)], "brass", 44)
    feed = [
        tube(
            [(0.86 * math.cos(a), 0.24, 0.86 * math.sin(a)), (0.03 * math.cos(a), 0.86, 0.03 * math.sin(a))],
            0.012,
            "brass",
            6,
        )
        for a in [0.5 + 2 * math.pi * i / 3 for i in range(3)]
    ]
    top = join(
        [
            bowl,
            rim,
            *feed,
            ball_mesh(0.075, "signal").at(0, 0.88, 0),
            turned([(0.0, -0.2), (0.12, -0.2), (0.15, -0.1), (0.1, -0.02), (0.0, -0.02)], "petrol", 20),
        ]
    )
    base = [
        turned([(0, 0), (0.42, 0), (0.44, 0.02), (0.44, 0.09), (0.4, 0.11), (0.0, 0.11)], "petrol", 32),
        turned([(0.13, 0.1), (0.1, 0.16), (0.085, 0.8), (0.12, 0.9), (0.12, 0.98), (0.0, 1.0)], "petrol", 22),
    ]
    return join([*base, top.turn("x", 34).turn("y", 28).at(0.06, 1.16, 0.1)])


def gauge() -> Part:
    """The shared limit: how many questions a minute may go to the model. The needle belongs to the website."""
    face = join(
        [
            turned(
                [(0, 0), (0.33, 0), (0.345, 0.012), (0.345, 0.07), (0.32, 0.085), (0.305, 0.07), (0, 0.07)], "brass", 40
            ),
            turned([(0, 0.071), (0.303, 0.071)], "dial", 36),
        ]
    )
    ticks = [
        box(0.012 if k % 3 else 0.02, 0.05 if k % 3 else 0.075, 0.004, "petroldeep", 0)
        .at(0, 0.25, 0.074)
        .turn("z", 120 - 20 * k)
        for k in range(13)
    ]
    red = [box(0.05, 0.022, 0.003, "ink", 0).at(0, 0.283, 0.073).turn("z", -120 + 9 * k) for k in range(5)]
    return join(
        [
            join([face.turn("x", 90), *ticks, *red]).turn("x", -12).at(0, 1.25, 0),
            rod(0.035, 1.0, "petrol", 14, "y").at(0, 0.5, -0.03),
            turned([(0, 0), (0.2, 0), (0.2, 0.03), (0.05, 0.06), (0, 0.06)], "petrol", 24).at(0, 0, -0.03),
        ]
    )


GARDEN = {"left": -14.2, "right": 14.2, "back": -6.4, "front": 7.6, "r": 3.2, "y": -0.3, "deep": 0.75}


def garden() -> Part:
    g = GARDEN
    w, d = g["right"] - g["left"], g["front"] - g["back"]
    cx, cz, y = (g["left"] + g["right"]) / 2, (g["front"] + g["back"]) / 2, g["y"]
    outline = rounded(w, d, g["r"], 12)
    parts = [lawn(outline).at(cx, y, cz)]
    edge = [(x, 0, -z) for x, z in outline]
    parts.append(
        sweep(
            edge,
            [
                (-0.12, -g["deep"]),
                (0.0, -g["deep"]),
                (0.0, 0.03),
                (-0.06, 0.06),
                (-0.16, 0.05),
                (-0.16, -0.05),
                (-0.12, -0.1),
            ][::-1],
            "path",
            closed=True,
        ).at(cx, y, cz)
    )
    # terrace along the house and a path of round stones
    parts.append(box(2 * SIDE + 1.3, 0.07, 1.25, "path", 0.02, cuts=0.5).at(0, y + 0.03, FRONT + 0.72))
    for i in range(9):
        a = i / 8
        parts.append(
            turned([(0, 0), (0.33, 0), (0.35, 0.02), (0.33, 0.05), (0, 0.055)], "path", 18)
            .scale(1.1, 1, 0.85)
            .turn("y", 40 * i)
            .at(-0.6 + 2.1 * math.sin(a * 2.2), y, FRONT + 1.75 + 2.75 * a)
        )
    parts += [tree(5.4, 3).at(-11.6, y, -1.6), tree(4.3, 8).at(11.9, y, -3.6), tree(3.2, 14).at(-12.3, y, 4.2)]
    for i, (x, z, r) in enumerate(
        [
            (-9.6, 1.9, 0.62),
            (-9.8, 0.7, 0.45),
            (-9.3, 3.4, 0.5),
            (9.4, 1.9, 0.6),
            (9.7, 3.1, 0.46),
            (11.2, 0.6, 0.55),
            (12.2, 2.4, 0.7),
            (-11.0, 5.4, 0.5),
            (9.0, 5.9, 0.5),
            (-6.0, 6.3, 0.42),
            (6.2, 6.4, 0.45),
        ]
    ):
        parts.append(
            foliage((x, y + r * 0.72, z), (r, r * 0.86, r), int(300 * r), 0.13, "leaf" if i % 2 else "leafpale", 90 + i)
        )
    r = np.random.default_rng(9)
    for i in range(110):  # tufts of grass and small flowers
        x, z = (
            r.uniform(g["left"] + 0.8, g["right"] - 0.8),
            r.uniform(FRONT + 1.6, g["front"] - 0.5) if i % 3 else r.uniform(g["back"] + 0.8, g["front"] - 1),
        )
        if abs(x) < SIDE + 0.9 and z < FRONT + 1.5:
            continue
        for k in range(4):
            parts.append(
                leaf(r.uniform(0.12, 0.24), 0.03, r.uniform(0.2, 0.9), "leafpale", 2)
                .turn("x", -50)
                .turn("y", 90 * k + float(r.uniform(0, 60)))
                .at(x, y, z)
            )
        if i % 4 == 0:
            parts.append(
                turned([(0, 0.0), (0.03, 0.006), (0.034, 0.02), (0.0, 0.03)], "cream" if i % 8 else "ink", 7).at(
                    x, y + 0.2, z
                )
            )
    parts += [bench().turn("y", 24).at(-9.0, y, 5.7), letterbox().at(9.35, y, -1.3)]
    parts += [lantern().at(x, y, FRONT + 1.75) for x in (-7.6, 3.4)]
    return join(parts)


def lawn(outline) -> Part:
    """Grass with rings of points, so that shadows and light can change on it."""
    v, t = [], []
    rings = [1.0, 0.93, 0.86, 0.79, 0.72, 0.64, 0.55, 0.45, 0.33, 0.2, 0.08]
    fine = []
    for (x0, z0), (x1, z1) in zip(outline, outline[1:] + outline[:1], strict=True):
        n = max(1, round(math.hypot(x1 - x0, z1 - z0) / 0.8))
        fine += [(x0 + (x1 - x0) * i / n, z0 + (z1 - z0) * i / n) for i in range(n)]
    n = len(fine)
    for q in rings:
        v += [(x * q, 0.0, -z * q) for x, z in fine]
    for j in range(len(rings) - 1):
        for i in range(n):
            a, b = j * n + i, j * n + (i + 1) % n
            t += [(a, b, b + n), (a, b + n, a + n)]
    v.append((0.0, 0.0, 0.0))
    t += [((len(rings) - 1) * n + i, (len(rings) - 1) * n + (i + 1) % n, len(v) - 1) for i in range(n)]
    p = Part(v, [(0, 1, 0)] * len(v), t, [MATERIALS.index("grass")] * len(v))
    a, b, c = (p.v[p.t[0, k]] for k in range(3))
    return p if np.cross(b - a, c - a)[1] > 0 else Part(p.v, p.n, p.t[:, ::-1], p.m)


def bench() -> Part:
    parts = [box(1.7, 0.035, 0.09, "oak", 0.01).at(0, 0.44, -0.17 + 0.105 * k) for k in range(4)]
    parts += [
        box(1.7, 0.09, 0.03, "oak", 0.01).turn("x", -10).at(0, 0.6 + 0.12 * k, -0.27 - 0.02 * k) for k in range(3)
    ]
    for s in (-0.7, 0.7):
        parts += [
            tube([(s, 0, 0.2), (s, 0.42, 0.18), (s, 0.42, -0.22), (s, 0.9, -0.34)], 0.02, "petrol", 8),
            tube([(s, 0, -0.3), (s, 0.42, -0.2)], 0.02, "petrol", 8),
        ]
    return join(parts)


def letterbox() -> Part:
    b = [
        box(0.46, 0.5, 0.36, "ink", 0.03, 3).at(0, 0.8, 0),
        box(0.5, 0.05, 0.4, "petroldeep", 0.015, 2).at(0, 1.05, 0),
        box(0.3, 0.035, 0.01, "petroldeep", 0).at(0, 0.88, 0.182),
        box(0.22, 0.13, 0.008, "cream", 0).at(0, 0.71, 0.183),
    ]
    return join(
        [
            *b,
            rod(0.045, 0.56, "petroldeep", 14, "y").at(0, 0.28, 0),
            turned([(0, 0), (0.18, 0), (0.18, 0.03), (0.05, 0.06), (0, 0.06)], "petroldeep", 22),
        ]
    )


def lantern() -> Part:
    return join(
        [
            rod(0.02, 0.62, "petrol", 10, "y").at(0, 0.31, 0),
            box(0.16, 0.2, 0.16, "lamp", 0.02).at(0, 0.72, 0),
            box(0.2, 0.03, 0.2, "petrol", 0.01).at(0, 0.835, 0),
            box(0.19, 0.025, 0.19, "petrol", 0.006).at(0, 0.62, 0),
        ]
    )


# Glass tubes


def bent(points, r, steps=7):
    """Rounds the corners of a path."""
    p = [np.array(q, float) for q in points]
    out = [p[0]]
    for a, b, c in zip(p, p[1:], p[2:], strict=False):
        u, w = (a - b) / np.linalg.norm(a - b), (c - b) / np.linalg.norm(c - b)
        k = min(r, 0.49 * np.linalg.norm(a - b), 0.49 * np.linalg.norm(c - b))
        s, e = b + u * k, b + w * k
        for i in range(steps + 1):
            t = i / steps
            out.append((1 - t) ** 2 * s + 2 * t * (1 - t) * b + t * t * e)
    out.append(p[-1])
    return [tuple(q) for q in out]


def tubes() -> Part:
    parts = [tube(bent(path, P["bend"]), P["tube"], "pane", 18) for path in P["tubes"].values()]
    parts.append(
        turned(
            [(0.19 * math.sin(math.pi * i / 14), -0.19 * math.cos(math.pi * i / 14)) for i in range(15)], "pane", 28
        ).at(0, 3.22, -0.15)
    )
    return join(parts)


def moving() -> dict[str, Part]:
    """What the website turns or moves: the beam and the pans of the scales, the big stamp, the needle of the gauge."""
    a = P["scale"]["arm"]
    beam = [sweep([(x, 0.05 * math.cos(x / a * 1.5) - 0.02, 0) for x in np.linspace(-a, a, 25)], [(-0.02, -0.03), (0.02, -0.03), (0.02, 0.03), (-0.02, 0.03)], "brass"), ball_mesh(0.055, "brass"),
            plate([(-0.012, 0.0), (0.012, 0.0), (0.0, 0.42)], 0.01, "petrol").at(0, 0.03, 0.05).turn("z", 180)]  # fmt: skip
    beam += [ball_mesh(0.024, "brass").at(s * a, -0.012, 0) for s in (-1, 1)]
    drop = P["scale"]["beam"] - P["scale"]["pan"]
    pan = [
        turned(
            [
                (0, -0.045),
                (0.16, -0.04),
                (0.27, -0.012),
                (0.315, 0.03),
                (0.325, 0.03),
                (0.28, -0.022),
                (0.165, -0.056),
                (0.0, -0.062),
            ],
            "brass",
            36,
        ).at(0, -drop, 0)
    ]
    for k in range(3):
        c = math.radians(90 + 120 * k)
        pan.append(tube([(0, 0, 0), (0.31 * math.cos(c), -drop + 0.03, 0.31 * math.sin(c))], 0.005, "brass", 5))
    stamp = [turned([(0, 0.62), (0.075, 0.61), (0.115, 0.56), (0.118, 0.50), (0.08, 0.43), (0.05, 0.34), (0.055, 0.2), (0.1, 0.14), (0.0, 0.14)], "oakdark", 30), turned([(0.0, 0.135), (0.108, 0.135), (0.112, 0.15), (0.095, 0.165)], "brass", 30),
             box(0.42, 0.075, 0.24, "brass", 0.012, 2).at(0, 0.1, 0), box(0.4, 0.045, 0.22, "ink", 0.006).at(0, 0.04, 0)]  # fmt: skip
    needle = [
        plate([(-0.012, -0.05), (0.012, -0.05), (0.004, 0.23), (-0.004, 0.23)], 0.006, "ink"),
        rod(0.022, 0.02, "brass", 14, "z"),
    ]
    return {"beam": join(beam), "pan": join(pan), "stamp": join(stamp), "needle": join(needle)}


def capsule(fine=True) -> Part:
    """One decision: a canister of the tube post, lying along x. Body and lids take the colour of the result."""
    n = 16 if fine else 8
    side = [turned([(0.0465, -0.07), (0.0465, 0.07)], "body", n)]
    for s in (-1, 1):
        ring = turned(
            [(0.0465, 0.062), (0.0545, 0.065), (0.0545, 0.081), (0.0465, 0.085)]
            if fine
            else [(0.0465, 0.062), (0.0545, 0.072), (0.0465, 0.085)],
            "petrol",
            n,
        )
        lid = turned(
            [(0.0465, 0.083), (0.041, 0.093), (0.026, 0.099), (0.0, 0.101)]
            if fine
            else [(0.0465, 0.083), (0.036, 0.096), (0.0, 0.1)],
            "body",
            n,
        )
        side += [q if s > 0 else q.turn("z", 180) for q in (ring, lid)]
    return join(side).turn("z", 90)


def capsule_front() -> Part:
    """What can be seen of a capsule in its pigeonhole: 600 of them are drawn at once."""
    n = 10
    side = [
        turned([(0.0465, 0.062), (0.0545, 0.072), (0.0465, 0.085)], "petrol", n),
        turned([(0.0465, 0.083), (0.036, 0.096), (0.0, 0.1)], "body", n),
    ]
    return join(side).turn("z", -90)


def build() -> tuple[Part, Part]:
    """What stands still: the solid part, and the glass."""
    LIGHTS.clear()
    solid, glass = shell()
    r, rg = roof()
    lf, lg = lift()
    still = [
        solid,
        r,
        lf,
        agents_room(-1),
        agents_room(1),
        scales_room(),
        archive(),
        your_desk(),
        cashier(),
        fittings(),
        garden(),
    ]
    names = [
        "shell",
        "roof",
        "lift",
        "original",
        "corrected",
        "scales",
        "archive",
        "desk",
        "cashier",
        "fittings",
        "garden",
    ]
    print({k: len(p.t) for k, p in zip(names, still, strict=True)}, flush=True)
    return join(still), join([glass, rg, lg, tubes()])
