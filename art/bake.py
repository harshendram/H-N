"""Computes the light once and packs everything for the website.

    python bake.py [day] [night] [models] [quality]

The website adds the direct sun (or moon) itself, with real shadows, because suitcases move through it. Baked here is what is
expensive: light from the sky and light that bounced off floor and walls. At night, the lamps are baked as well.
"""

import gzip
import json
import math
import struct
import sys
from pathlib import Path

import bags
import bpy
import hall
import numpy as np
import scene
from mathutils import Vector
from shapes import MATERIALS, Part, box

OUT = Path("out")
P = scene.PLAN
H = P["hall"]
FLOOR = (H["left"] - 0.45, H["right"] + 0.45, H["back"] - 0.45, H["front"])
GROUND = (-95, 95, -75, 75)
PROBES = {"nx": 72, "nz": 44, "area": FLOOR}
FLOOR_SIZE = (1024, 652)


# Packing


def shuffled(a: np.ndarray) -> bytes:
    """Differences between neighbours, high and low bytes apart: the same data, but gzip makes it far smaller."""
    d = np.diff(a.astype(np.int64), axis=0, prepend=0).astype(
        {1: np.uint8, 2: np.uint16, 4: np.uint32}[a.dtype.itemsize]
    )
    raw = np.frombuffer(d.T.copy().tobytes(), np.uint8).reshape(-1, a.dtype.itemsize)
    return raw.T.tobytes()


def write(name: str, head: dict, arrays: dict) -> None:
    body, parts = b"", {}
    for key, a in arrays.items():
        a = a if a.ndim == 2 else a[:, None]
        parts[key] = {"at": len(body), "n": a.shape[0], "k": a.shape[1], "bytes": a.dtype.itemsize}
        body += shuffled(a)
    text = json.dumps({**head, "arrays": parts}, separators=(",", ":")).encode()
    data = gzip.compress(struct.pack("<I", len(text)) + text + body, 9, mtime=0)
    (OUT / name).write_bytes(data)
    print(f"{name}: {len(data) / 1e3:.0f} KB", flush=True)


def geometry(p: Part, prefix="") -> tuple[dict, dict]:
    low, high = p.v.min(0), p.v.max(0)
    step = (high - low).max() / 65535
    pos = np.round((p.v - low) / step).astype(np.uint16)
    return (
        {f"{prefix}low": low.round(5).tolist(), f"{prefix}step": step},
        {f"{prefix}pos": np.column_stack([pos, p.m.astype(np.uint16)]),
         f"{prefix}nor": np.round(np.clip(p.n, -1, 1) * 127).astype(np.int8).view(np.uint8),
         f"{prefix}idx": p.t.reshape(-1).astype(np.uint32)},
    )  # fmt: skip


def small(v: np.ndarray, top: float) -> np.ndarray:
    return np.round(np.sqrt(np.clip(v / top, 0, 1)) * 255).astype(np.uint8)


def filled(p: Part, light: np.ndarray) -> np.ndarray:
    """Points inside another part get no light at all and would show as black stains. They take the light of their neighbours."""
    key = np.round(np.column_stack([p.v, p.n * 0.4]) * 200).astype(np.int64)
    _, same = np.unique(key, axis=0, return_inverse=True)
    same = same.reshape(-1)
    n = same.max() + 1
    total, count = np.zeros((n, 3)), np.bincount(same, minlength=n)
    np.add.at(total, same, light)
    value = total / count[:, None]
    edges = np.unique(np.sort(same[np.concatenate([p.t[:, [0, 1]], p.t[:, [1, 2]], p.t[:, [2, 0]]])], axis=1), axis=0)
    good = value.max(1) > 0.06 * np.median(value.max(1))
    print(f"{(~good).sum():,} of {n:,} points are hidden", flush=True)
    for _ in range(40):
        a, b = np.concatenate([edges, edges[:, ::-1]]).T
        use = good[a] & ~good[b]
        if not use.any():
            break
        around, weight = np.zeros((n, 3)), np.bincount(b[use], minlength=n)
        np.add.at(around, b[use], value[a[use]])
        new = weight > 0
        value[new] = around[new] / weight[new, None]
        good |= new
    value[~good] = 0.35 * np.median(value.max(1))  # a face whose points are all hidden: dim, but never black
    return value[same].astype(np.float32)


def height_of_air(z: float) -> float:
    """Light for the suitcases is measured where they stand: the lanes rise towards the back."""
    lanes = P["lanes"]
    deep = min(max(lanes["front"] - z, 0) / (lanes["rows"] * lanes["row"]), 1)
    return 1.3 if deep == 0 else max(1.3, lanes["low"] + lanes["rise"] * deep + 0.72)


# Baking


def bake_points(obj, passes, samples, kind="DIFFUSE") -> np.ndarray:
    mesh = obj.data
    if "light" not in mesh.color_attributes:
        mesh.color_attributes.new("light", "FLOAT_COLOR", "POINT")
    mesh.color_attributes.active_color = mesh.color_attributes["light"]
    _alone(obj)
    bpy.context.scene.cycles.samples = samples
    extra = {"pass_filter": passes} if passes else {}
    bpy.ops.object.bake(type=kind, target="VERTEX_COLORS", **extra)
    out = np.zeros(len(mesh.vertices) * 4, np.float32)
    mesh.color_attributes["light"].data.foreach_get("color", out)
    return out.reshape(-1, 4)[:, :3].copy()


def _alone(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def sheet(name, area, y, size, tone):
    """A flat piece of ground with its own light map."""
    x0, x1, z0, z1 = area
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(
        [tuple(p) for p in scene.flip([(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)])], [], [(3, 2, 1, 0)]
    )
    uv = mesh.uv_layers.new(name="light")
    for loop in mesh.loops:
        v = mesh.vertices[loop.vertex_index].co
        uv.data[loop.index].uv = ((v.x - x0) / (x1 - x0), 1 - (-v.y - z0) / (z1 - z0))
    m = scene.material("wall", tone).copy()
    m.name = name
    mesh.materials.append(m)
    image = bpy.data.images.new(name, *size, float_buffer=True, alpha=False)
    node = m.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = image
    m.node_tree.nodes.active = node
    o = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(o)
    return o, image


def bake_image(obj, image, passes, samples) -> np.ndarray:
    _alone(obj)
    bpy.context.scene.cycles.samples = samples
    bpy.ops.object.bake(type="DIFFUSE", pass_filter=passes, margin=4)
    out = np.zeros(image.size[0] * image.size[1] * 4, np.float32)
    image.pixels.foreach_get(out)
    return out.reshape(image.size[1], image.size[0], 4)[::-1, :, :3].copy()  # first row: back of the hall


def calm(a: np.ndarray, rounds=2) -> np.ndarray:
    """Takes the grain out of a light map. Only soft light is stored, so nothing sharp is lost."""
    for _ in range(rounds):
        p = np.pad(a, ((2, 2), (2, 2), (0, 0)), mode="edge")
        k = (1, 4, 6, 4, 1)
        a = sum(w * p[i : i + a.shape[0], :] for i, w in enumerate(k)) / 16
        a = sum(w * a[:, i : i + a.shape[1] - 4] for i, w in enumerate(k)) / 16
    return a


def probe_part() -> Part:
    """Tiny triangles in the air that measure the light arriving from above, front, left and right."""
    n = PROBES
    x0, x1, z0, z1 = n["area"]
    v, t, normals = [], [], []
    for d in ((0, 1, 0), (0, 0, 1), (-1, 0, 0), (1, 0, 0)):
        a = np.array((1, 0, 0) if d[0] == 0 else (0, 0, 1), float)
        b = np.cross(d, a)
        for iz in range(n["nz"]):
            for ix in range(n["nx"]):
                z = z0 + (iz + 0.5) * (z1 - z0) / n["nz"]
                c = np.array((x0 + (ix + 0.5) * (x1 - x0) / n["nx"], height_of_air(z), z))
                i = len(v)
                v += [c + 0.02 * a, c - 0.02 * a + 0.02 * b, c - 0.02 * a - 0.02 * b]
                normals += [d] * 3
                face = [i, i + 1, i + 2]
                if np.dot(np.cross(v[i + 1] - v[i], v[i + 2] - v[i]), d) < 0:
                    face.reverse()
                t.append(face)
    return Part(v, normals, t, [MATERIALS.index("wall")] * len(v))


def surroundings(size=(256, 128), samples=64) -> np.ndarray:
    """What shiny surfaces reflect: the whole view from the middle of the hall."""
    cam = bpy.data.objects.new("round", bpy.data.cameras.new("round"))
    bpy.context.collection.objects.link(cam)
    cam.location = scene.flip([(0, 2.6, 5.0)])[0]
    cam.rotation_euler = Vector((1, 0, 0)).to_track_quat("-Z", "Z").to_euler()
    cam.data.type = "PANO"
    (cam.data if hasattr(cam.data, "panorama_type") else cam.data.cycles).panorama_type = "EQUIRECTANGULAR"
    s = bpy.context.scene
    s.camera, s.render.resolution_x, s.render.resolution_y, s.cycles.samples = cam, *size, samples
    s.render.image_settings.file_format = "OPEN_EXR"
    s.render.filepath = str(OUT / "round.exr")
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(s.render.filepath)
    out = np.zeros(size[0] * size[1] * 4, np.float32)
    image.pixels.foreach_get(out)
    (OUT / "round.exr").unlink()
    return out.reshape(size[1], size[0], 4)[:, :, :3].copy()  # first row: straight down, as in three.js data textures


def setting(time: str):
    """The empty hall in the light of one time of day."""
    scene.fresh()
    kit = hall.build()
    glow = {"lamp": 12, "scan_a": 2.5, "scan_b": 2.5} if time == "night" else {}
    k = scene.add(kit, "kit", glow=glow)
    scene.add(hall.floor(), "slab")
    ground, ground_image = sheet("ground", GROUND, -0.505, (380, 300), "#d5dad9" if time == "day" else "#3a4247")
    floor, floor_image = sheet("floor", FLOOR, 0.0, FLOOR_SIZE, "#b9b6ae")
    probes = scene.add(probe_part(), "probes")
    for side in ("diffuse", "glossy", "transmission", "volume_scatter", "shadow"):
        setattr(probes, f"visible_{side}", False)
    probes.visible_camera = False
    sun = None
    if time == "day":
        scene.sky((0.80, 0.89, 1.0), 0.62)
        sun = scene.sun(P["sun"], 3.3, (1, 0.84, 0.64))
    else:
        scene.sky((0.32, 0.42, 0.68), 0.03)
        # Lamps under the part of the roof that is cut away for the viewer
        for x, y, z, strength in [
            *hall.LAMPS,
            *((x, 6.4, z, 1.5) for x in (-15.5, -5.2, 2.6, 10.4, 18.2) for z in (7.4, 11.4)),
            *((x, 7.0, z, 1.35) for x in (-17, -8.5, 0, 8.5, 17) for z in (-6, -11.5)),
        ]:
            light = bpy.data.lights.new("lamp", "SPOT")
            light.energy, light.color, light.spot_size, light.spot_blend, light.shadow_soft_size = (
                420 * strength,
                (1, 0.78, 0.5),
                math.radians(148),
                0.75,
                0.16,
            )
            o = bpy.data.objects.new("lamp", light)
            o.location = scene.flip([(x, y - 0.02, z)])[0]
            bpy.context.collection.objects.link(o)
        for i in (0, 1):  # warm light from the control rooms falls on the floor
            c = P["cabins"][i]
            light = bpy.data.lights.new("room", "AREA")
            light.energy, light.color, light.size, light.size_y, light.shape = (
                14,
                (1, 0.85, 0.62),
                2.6,
                0.9,
                "RECTANGLE",
            )
            o = bpy.data.objects.new("room", light)
            o.location = scene.flip([(c["x"], 1.6, c["z"] + 1.2)])[0]
            o.rotation_euler = Vector((0, -1, -0.35)).to_track_quat("-Z", "Y").to_euler()
            bpy.context.collection.objects.link(o)
    return kit, k, floor, floor_image, ground, ground_image, probes, sun


def light(time: str, quality: float) -> None:
    kit, k, floor, floor_image, ground, ground_image, probes, sun = setting(time)

    def n(samples):
        return max(16, int(samples * quality))

    def soft(bake, *what, samples):
        if time == "night":
            return bake(*what, {"DIRECT", "INDIRECT"}, n(samples * 2))
        sun.hide_render = True
        from_sky = bake(*what, {"DIRECT"}, n(samples))
        sun.hide_render = False
        return from_sky + bake(*what, {"INDIRECT"}, n(samples))

    on_kit = filled(kit, soft(bake_points, k, samples=256))
    print("points done", flush=True)
    on_floor = calm(soft(bake_image, floor, floor_image, samples=128))
    print("floor done", flush=True)
    on_ground = calm(soft(bake_image, ground, ground_image, samples=64), 3)
    in_air = soft(bake_points, probes, samples=512).reshape(4, PROBES["nz"], PROBES["nx"], 3, 3).mean(3)
    round_view = surroundings()
    top = float(np.percentile(np.concatenate([on_kit.max(1), on_floor.reshape(-1, 3).max(1)]), 99.7))
    air, high = float(in_air.max()), float(min(24, np.percentile(round_view, 99.9)))
    far = np.concatenate([on_ground[:4].reshape(-1, 3), on_ground[-4:].reshape(-1, 3)]).mean(0)
    print(f"{time}: brightest {top:.2f}, air {air:.2f}, reflections {high:.2f}, open ground {far}", flush=True)

    def rows(a):
        return a.reshape(-1, a.shape[-1])

    write(
        f"{time}.bin",
        {"time": time, "top": top, "air": air, "high": high, "floor": list(FLOOR_SIZE), "ground": [380, 300], "around": [256, 128],
         "probes": PROBES, "floorArea": FLOOR, "groundArea": GROUND, "lamps": hall.LAMPS if time == "night" else []},
        {"kit": small(on_kit, top), "floorLight": small(rows(on_floor), top), "groundLight": small(rows(on_ground / far).mean(1, keepdims=True), 1.2),
         "air": small(in_air.reshape(-1, 3), air), "aroundLight": small(rows(round_view), high)},
    )  # fmt: skip


def shaded(p: Part, least=0.0) -> np.ndarray:
    """How much of the surroundings each point sees, standing on a floor. The strap is left out: it is not always there."""
    is_strap = p.m == MATERIALS.index("strap")
    faces = p.t[~is_strap[p.t].any(1)]
    scene.fresh()
    o = scene.add(Part(p.v, p.n, faces, p.m), "one")
    scene.add(box(4, 0.02, 4, "wall", 0).at(0, -0.011, 0), "ground")
    bpy.context.scene.world.light_settings.distance = 0.35
    a = bake_points(o, None, 96, "AO").mean(1)
    a[is_strap] = 1
    # Corners of a case lie under its metal or leather caps and measure as black, which would darken the whole side.
    hidden = (p.m == MATERIALS.index("body")) & (a < 0.35)
    a[hidden] = 0.6 + 0.35 * np.clip(p.v[hidden, 1] / 0.35, 0, 1)
    return small(np.maximum(a, least)[:, None], 1.0)


def models() -> None:
    kit = hall.build()
    head, arrays = geometry(kit)
    write("hall.bin", {**head, "materials": MATERIALS}, arrays)
    for name, kinds in (("suitcases", bags.SUITCASES), ("freight", bags.FREIGHT)):
        head, arrays, info = {}, {}, []
        pieces = [(f"{i}{d}", kind(d == "a")) for i, kind in enumerate(kinds) for d in "ab"] + [("t", bags.tray())]
        for key, p in pieces:
            h, a = geometry(p, key)
            head |= h
            arrays |= a | {f"{key}ao": shaded(p, 0.8 if key == "t" else 0)}
            body = p.v[p.m == MATERIALS.index("body")]
            if key.endswith("a"):
                info.append(
                    [round(float(v), 3) for v in (*(body.max(0) - body.min(0))[:2], (body.max(0) - body.min(0))[2])]
                )
        write(f"{name}.bin", {**head, "sizes": info, "materials": MATERIALS}, arrays)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    asked = sys.argv[1:]
    quality = next((float(a) for a in asked if a.replace(".", "").isdigit()), 1.0)
    if "models" in asked:
        models()
    for t in ("day", "night"):
        if t in asked:
            light(t, quality)
