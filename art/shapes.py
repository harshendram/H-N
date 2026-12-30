"""Small modelling kit on top of Blender. Everything is in metres, y up, z towards the viewer, as in web/src/world/house.json.

A Part is plain arrays (points, normals, triangles, material per point), so a finished piece can be copied a thousand times
at no cost. Bevels come from Blender. Normals are weighted by face area: large faces stay flat and only bevels shine.
"""

import math

import bpy  # noqa: F401  has to be loaded before bmesh and mathutils

# isort: split
import bmesh
import numpy as np
from mathutils import Matrix, Vector

MATERIALS = [
    "wall", "steel", "pan", "leather", "pane", "lamp", "leaf", "paper", "body", "plaster", "outside", "parquet",
    "oak", "oakdark", "petrol", "petroldeep", "petrolpale", "brass", "shell", "ink", "cream", "same", "face",
    "eye", "lens", "clay", "grass", "path", "deck", "linen", "leafpale", "bark", "soil", "hollow", "dial",
    "light_a", "light_b", "signal", "felt", "print", "screen_a", "screen_b", "beacon_a", "beacon_b",
]  # fmt: skip


class Part:
    def __init__(self, v, n, t, m):
        self.v, self.n = np.asarray(v, float).reshape(-1, 3), np.asarray(n, float).reshape(-1, 3)
        self.t, self.m = np.asarray(t, int).reshape(-1, 3), np.asarray(m, int).reshape(-1)

    def moved(self, matrix) -> "Part":
        a = np.array(matrix)
        rot = a[:3, :3]
        n = self.n @ np.linalg.inv(rot)  # keeps normals right under uneven scaling
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        t = self.t[:, ::-1] if np.linalg.det(rot) < 0 else self.t
        return Part(self.v @ rot.T + a[:3, 3], n, t, self.m)

    def at(self, x=0.0, y=0.0, z=0.0) -> "Part":
        return Part(self.v + (x, y, z), self.n, self.t, self.m)

    def turn(self, axis: str, degrees: float) -> "Part":
        return self.moved(Matrix.Rotation(math.radians(degrees), 4, axis.upper()))

    def scale(self, x=1.0, y=1.0, z=1.0) -> "Part":
        return self.moved(Matrix.Diagonal((x, y, z, 1)))

    def mirror(self, axis: str) -> "Part":
        return self.scale(**{axis: -1})

    def paint(self, material: str) -> "Part":
        return Part(self.v, self.n, self.t, np.full(len(self.v), MATERIALS.index(material)))

    def __add__(self, other: "Part") -> "Part":
        return join([self, other])

    @property
    def size(self):
        return self.v.max(0) - self.v.min(0)


def join(parts) -> Part:
    parts = [p for p in parts if len(p.v)]
    at = np.cumsum([0] + [len(p.v) for p in parts])
    return Part(
        np.concatenate([p.v for p in parts]), np.concatenate([p.n for p in parts]),
        np.concatenate([p.t + o for p, o in zip(parts, at, strict=False)]), np.concatenate([p.m for p in parts]),
    )  # fmt: skip


def finish(bm, material: str, smooth: float = 42) -> Part:
    """From a Blender mesh to arrays, with one point for every different normal."""
    bm.normal_update()
    limit, area = math.cos(math.radians(smooth)), {f: f.calc_area() for f in bm.faces}
    seen, v, n = {}, [], []

    def corner(loop):
        mine = loop.face.normal
        total = Vector()
        for f in loop.vert.link_faces:
            if f.normal.dot(mine) > limit:
                total += f.normal * area[f]
        total = total.normalized() if total.length > 1e-12 else mine.copy()
        key = (loop.vert.index, round(total.x, 3), round(total.y, 3), round(total.z, 3))
        if key not in seen:
            seen[key] = len(v)
            v.append(loop.vert.co[:])
            n.append(total[:])
        return seen[key]

    bm.verts.index_update()
    t = [[corner(c) for c in tri] for tri in bm.calc_loop_triangles()]
    bm.free()
    return Part(v, n, t, [MATERIALS.index(material)] * len(v))


def _bevel(bm, edges, offset, segments):
    if offset > 0:
        bmesh.ops.bevel(
            bm, geom=edges, offset=offset, segments=segments, profile=0.5, affect="EDGES", clamp_overlap=True
        )


def box(w, h, d, material, bevel=0.012, segments=1, cuts=0.0) -> Part:
    """Centred on the origin. `cuts` splits long sides, so that baked light can change along them."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Diagonal((w, h, d, 1)))
    if cuts:
        for axis, length in enumerate((w, h, d)):
            for i in range(1, math.ceil(length / cuts)):
                co = Vector()
                co[axis] = -length / 2 + i * length / math.ceil(length / cuts)
                no = Vector()
                no[axis] = 1
                bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=co, plane_no=no)
    sharp = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle() > 0.5]
    _bevel(bm, sharp, min(bevel, 0.45 * min(w, h, d)), segments)
    return finish(bm, material)


def plate(outline, depth, material, bevel=0.0, segments=1) -> Part:
    """An outline in x and y (counter-clockwise), made `depth` thick along z and centred there."""
    bm = bmesh.new()
    front = [bm.verts.new((x, y, depth / 2)) for x, y in outline]
    back = [bm.verts.new((x, y, -depth / 2)) for x, y in outline]
    f = bm.faces.new(front)
    b = bm.faces.new(back[::-1])
    for i in range(len(outline)):
        j = (i + 1) % len(outline)
        bm.faces.new((front[i], back[i], back[j], front[j]))
    if bevel:
        _bevel(bm, list({*f.edges, *b.edges}), bevel, segments)
    return finish(bm, material)


def rounded(w, h, r, steps=4):
    """Outline of a rectangle with round corners, centred."""
    out = []
    for cx, cy, start in (
        (w / 2 - r, h / 2 - r, 0),
        (-w / 2 + r, h / 2 - r, 90),
        (-w / 2 + r, -h / 2 + r, 180),
        (w / 2 - r, -h / 2 + r, 270),
    ):
        for i in range(steps + 1):
            a = math.radians(start + 90 * i / steps)
            out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return out


def rod(r, length, material, sides=10, axis="x", caps=True, bevel=0.0) -> Part:
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=caps, segments=sides, radius1=r, radius2=r, depth=length)
    if bevel and caps:
        _bevel(bm, [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-6], bevel, 1)
    p = finish(bm, material, 50)
    return {"x": p.turn("y", 90), "y": p.turn("x", 90), "z": p}[axis]


def turned(profile, material, sides=20) -> Part:
    """A profile of (radius, height) turned around the y axis."""
    bm = bmesh.new()
    rings = [
        [
            bm.verts.new(
                (max(r, 1e-4) * math.cos(2 * math.pi * i / sides), y, max(r, 1e-4) * math.sin(2 * math.pi * i / sides))
            )
            for i in range(sides)
        ]
        for r, y in profile
    ]
    for a, b in zip(rings, rings[1:], strict=False):
        for i in range(sides):
            j = (i + 1) % sides
            bm.faces.new((a[i], b[i], b[j], a[j]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=5e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return finish(bm, material, 50)


def ball_mesh(r, material, sides=12, rings=7) -> Part:
    return turned(
        [(r * math.sin(math.pi * i / rings), -r * math.cos(math.pi * i / rings)) for i in range(rings + 1)],
        material,
        sides,
    )


def tube(points, r, material, sides=8, closed=False) -> Part:
    """A round bar along a path."""
    return sweep(
        points,
        [(r * math.cos(2 * math.pi * i / sides), r * math.sin(2 * math.pi * i / sides)) for i in range(sides)],
        material,
        closed,
    )


def sweep(points, outline, material, closed=False, up=(0, 1, 0), smooth=50) -> Part:
    """An outline (sideways, up) carried along a path."""
    pts = [Vector(p) for p in points]
    bm = bmesh.new()
    rings, side = [], None
    for i, p in enumerate(pts):
        a = pts[i - 1] if i or closed else p
        b = pts[(i + 1) % len(pts)] if i + 1 < len(pts) or closed else p
        ahead = (b - a).normalized()
        guess = (
            ahead.cross(Vector(up)) if abs(ahead.dot(Vector(up))) < 0.98 else (side or ahead.cross(Vector((1, 0, 0))))
        )
        side = guess.normalized()
        top = side.cross(ahead)
        into, out = (p - a), (b - p)
        wide = 1.0
        if into.length > 1e-6 and out.length > 1e-6:
            wide = 1 / max(0.5, math.cos(into.angle(out) / 2))  # keeps the width in corners
        rings.append([bm.verts.new(p + side * x * wide + top * y) for x, y in outline])
    pairs = list(zip(rings, rings[1:], strict=False)) + ([(rings[-1], rings[0])] if closed else [])
    n = len(outline)
    for a, b in pairs:
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], b[i], b[j], a[j]))
    if not closed:
        bm.faces.new(rings[0])
        bm.faces.new(rings[-1][::-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return finish(bm, material, smooth)


def arc(cx, cy, r, start, stop, steps):
    return [
        (
            cx + r * math.cos(math.radians(start + (stop - start) * i / steps)),
            cy + r * math.sin(math.radians(start + (stop - start) * i / steps)),
        )
        for i in range(steps + 1)
    ]


def bar(a, b, w, h, material, bevel=0.0, cuts=0.0) -> Part:
    """A straight beam with a rectangular section between two points."""
    a, b = Vector(a), Vector(b)
    line = b - a
    p = box(w, h, line.length, material, bevel, cuts=cuts)
    z = line.normalized()
    x = Vector((0, 1, 0)).cross(z)
    x = x.normalized() if x.length > 1e-4 else Vector((1, 0, 0))
    y = z.cross(x)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = (a + b) / 2
    return p.moved(m)


def loft(rings, material, smooth=50) -> Part:
    """A skin over rings of equal length, closed at both ends."""
    bm = bmesh.new()
    rows = [[bm.verts.new(p) for p in ring] for ring in rings]
    n = len(rows[0])
    for a, b in zip(rows, rows[1:], strict=False):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(rows[0][::-1])
    bm.faces.new(rows[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return finish(bm, material, smooth)
