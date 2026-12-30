"""Builds the Recall House, computes its light once and packs everything for the website.

    python bake.py [look] [models] [light] [quality]

`look` draws a few pictures, `models` writes the shapes, `light` bakes. The website adds the direct sun itself, with real
shadows, because robots and capsules move through it. Baked here is what is expensive: light from the sky and light that
bounced off floors and walls.
"""

import math
import sys

import bpy
import house
import numpy as np
import robot
import scene
from pack import OUT, bake_image, bake_points, calm, filled, geometry, shaded, sheet, small, surroundings, write
from shapes import MATERIALS, Part, join

SKY, SKY_POWER = (0.80, 0.89, 1.0), 0.80
LAMP = (1, 0.83, 0.62)
SUN, SUN_COLOR = 4.2, (1, 0.86, 0.68)
FRONT_LIGHT = 1250  # watts, a large soft light far in front, as photographers use it. It fills the rooms, which are open to the viewer
GROUND = (-60, 60, -48, 48)
LEVELS = [0.95, 4.85, 8.6]  # heights at which the air is measured: downstairs, upstairs, on the roof
AIR = {"nx": 60, "nz": 24, "area": [-14.0, 14.0, -5.0, 7.0]}


def cast_away(p: Part) -> list[tuple[Part, tuple]]:
    """Robots on their places, for the pictures."""
    P, got = house.P, robot.pieces()

    def one(kind, x, y, z, turn=0.0, size=1.1):
        whole = join([got[f"{kind}/body"], got[f"{kind}/head"].at(*robot.NECK), got[f"{kind}/arm"].at(*robot.SHOULDER)])
        return whole.scale(size, size, size).turn("y", turn).at(x, y, z)

    out = []
    for side in (-1, 1):
        for kind, x in zip(robot.KINDS, P["agents"]["at"], strict=False):
            out.append(one(kind, side * x, house.FLOORS[1] + P["agents"]["up"], P["agents"]["z"]))
    out += [one("engineer", x, house.ROOF + 0.1, -1.0, size=1.0) for x in (-1.37, 1.37)]
    out += [one("cashier", 5.6, 0, -2.15), one("guide", -1.4, -0.235, 4.35, 6)]
    move = house.moving()
    y, z, a = house.FLOORS[1] + P["scale"]["beam"], P["scale"]["z"], P["scale"]["arm"]
    out += [
        move["beam"].at(0, y, z),
        move["pan"].at(-a, y - 0.012, z),
        move["pan"].at(a, y - 0.012, z),
        move["stamp"].at(-1.02, P["desk"]["high"] + 0.02, 0.1),
        move["needle"].turn("x", -12).turn("z", 0).at(4.45, house.ROOF + 1.25, 0.99),
    ]
    c = house.capsule(False)
    for name in ("archive", "recalled"):
        q = P["racks"][name]
        stand = c.turn("y", 90)
        for i in range(q["cols"]):
            for j in range(q["rows"]):
                if name == "archive" or j < 7:
                    out.append(stand.at(q["left"] + (i + 0.5) * q["col"], q["low"] + (j + 0.5) * q["row"], q["z"]))
    return out


def setting(ground=True):
    scene.fresh()
    solid, glass = house.build()
    k = scene.add(solid, "kit")
    scene.sky(SKY, SKY_POWER)
    sun = scene.sun(house.P["sun"], SUN, SUN_COLOR, 1.2)
    scene.panel((-7, 7.5, 19), (0, 3.6, -1), (26, 13), FRONT_LIGHT, (1, 0.94, 0.86))
    for x, y, z in house.LIGHTS:
        scene.panel((x, y, z), (x, 0, z + 0.001), (0.3, 0.3), 16, LAMP)
    for name, watts in (("archive", 70), ("recalled", 42)):  # a long lamp above each shelf
        q = house.P["racks"][name]
        wide, top = q["cols"] * q["col"], q["low"] + q["rows"] * q["row"]
        x = q["left"] + wide / 2
        scene.panel(
            (x, min(3.3, top + 0.5), -1.45),
            (x, q["low"] + 0.75 * (top - q["low"]) / 2, -2.8),
            (wide, 0.25),
            watts,
            LAMP,
        )
    return solid, glass, k, sun


def look() -> None:
    solid, _, _, _ = setting()
    people = join(cast_away(solid))
    scene.add(people, "people", tint="#efe3c6")
    print(f"still {len(solid.t):,} triangles, moving {len(people.t):,}", flush=True)
    ground, _ = sheet("ground", GROUND, -1.06, (8, 8), "#e9ece8")
    views = {
        "all": ([0.0, 4.6, 0], 46, -20, 13, 26, (1500, 1000)),
        "original": ([-5.2, 5.2, -0.6], 11.5, -14, 12, 30, (1200, 800)),
        "scales": ([0.0, 5.2, -0.6], 11.0, 12, 12, 30, (1200, 800)),
        "archive": ([-5.2, 1.5, -0.6], 11.5, 12, 12, 30, (1200, 800)),
        "desk": ([0.0, 1.4, -0.4], 10.5, 10, 14, 30, (1200, 800)),
        "cashier": ([5.4, 1.4, -0.6], 11.5, -14, 12, 30, (1200, 800)),
        "roof": ([0.0, 8.6, -0.6], 24.0, -16, 14, 26, (1500, 800)),
        "robots": ([-6.4, 4.85, -1.0], 5.2, 14, 6, 34, (1200, 800)),
    }
    asked = [a for a in sys.argv[1:] if a in views] or list(views)
    for name in asked:
        at, far, side, up, fov, size = views[name]
        scene.look(at, far, side, up, fov, size)
        scene.picture(OUT.resolve() / f"{name}.jpg", 40)
        print("picture", name, flush=True)


def models() -> None:
    solid, glass = house.build()
    head, arrays = geometry(solid)
    h, a = geometry(glass, "g")
    write("house.bin", {**head, **h, "materials": MATERIALS}, {**arrays, **a})
    head, arrays, names = {}, {}, []
    pieces = {**robot.pieces(), **{f"thing/{k}": p for k, p in house.moving().items()}}
    for i, (name, p) in enumerate(pieces.items()):
        h, a = geometry(p, f"{i}/")
        head |= h
        whole = name.endswith("/body")
        arrays |= a | {f"{i}/ao": shaded(p, 0.35 if whole else 0.6)}
        names.append(name)
    for key, one in (("a", house.capsule()), ("b", house.capsule(False)), ("c", house.capsule_front())):
        h, a = geometry(one, key)
        head |= h
        arrays |= a | {f"{key}ao": np.full((len(a[f"{key}pos"]), 1), 255, np.uint8)}
    write(
        "robots.bin",
        {**head, "names": names, "neck": robot.NECK, "shoulder": robot.SHOULDER, "materials": MATERIALS},
        arrays,
    )


def probes() -> Part:
    """Tiny triangles in the air that measure the light arriving from above, front, left and right."""
    x0, x1, z0, z1 = AIR["area"]
    v, t, normals = [], [], []
    for y in LEVELS:
        for d in ((0, 1, 0), (0, 0, 1), (-1, 0, 0), (1, 0, 0)):
            a = np.array((1, 0, 0) if d[0] == 0 else (0, 0, 1), float)
            b = np.cross(d, a)
            for iz in range(AIR["nz"]):
                for ix in range(AIR["nx"]):
                    c = np.array((x0 + (ix + 0.5) * (x1 - x0) / AIR["nx"], y, z0 + (iz + 0.5) * (z1 - z0) / AIR["nz"]))
                    i = len(v)
                    v += [c + 0.02 * a, c - 0.02 * a + 0.02 * b, c - 0.02 * a - 0.02 * b]
                    normals += [d] * 3
                    face = [i, i + 1, i + 2]
                    if np.dot(np.cross(v[i + 1] - v[i], v[i + 2] - v[i]), d) < 0:
                        face.reverse()
                    t.append(face)
    return Part(v, normals, t, [MATERIALS.index("plaster")] * len(v))


def light(quality: float) -> None:
    solid, _, k, sun = setting()
    ground, ground_image = sheet("ground", GROUND, -1.06, (300, 240), "#e3e6e2")
    air = scene.add(probes(), "probes")
    for side in ("diffuse", "glossy", "transmission", "volume_scatter", "shadow"):
        setattr(air, f"visible_{side}", False)
    air.visible_camera = False

    def n(samples):
        return max(16, int(samples * quality))

    def soft(bake, *what, samples):
        sun.hide_render = True
        from_sky = bake(*what, {"DIRECT"}, n(samples))
        sun.hide_render = False
        return from_sky + bake(*what, {"INDIRECT"}, n(samples))

    on_kit = filled(solid, soft(bake_points, k, samples=256))
    print("points done", flush=True)
    on_ground = calm(soft(bake_image, ground, ground_image, samples=64), 3)
    in_air = soft(bake_points, air, samples=512).reshape(len(LEVELS) * 4, AIR["nz"], AIR["nx"], 3, 3).mean(3)
    round_view = surroundings(at=(0, 5.3, 2.4))
    top = float(np.percentile(on_kit.max(1), 99.7))
    high_air, high = float(np.percentile(in_air, 99.8)), float(min(24, np.percentile(round_view, 99.9)))
    far = np.concatenate([on_ground[:4].reshape(-1, 3), on_ground[-4:].reshape(-1, 3)]).mean(0)
    print(f"brightest {top:.2f}, air {high_air:.2f}, reflections {high:.2f}, open ground {far}", flush=True)
    write(
        "morning.bin",
        {"top": top, "air": high_air, "high": high, "ground": [300, 240], "around": [256, 128], "groundArea": GROUND, "probes": {**AIR, "levels": LEVELS}},
        {"kit": small(on_kit, top), "groundLight": small((on_ground / far).reshape(-1, 3).mean(1, keepdims=True), 1.2),
         "air": small(in_air.reshape(-1, 3), high_air), "aroundLight": small(round_view.reshape(-1, 3), high)},
    )  # fmt: skip


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    asked = sys.argv[1:]
    quality = next((float(a) for a in asked if a.replace(".", "").isdigit()), 1.0)
    if "look" in asked:
        look()
    if "models" in asked:
        models()
    if "light" in asked:
        light(quality)
    print(f"{math.floor(bpy.context.scene.cycles.samples)} samples in the last step")
