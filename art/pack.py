"""Computes light with Blender and packs shapes and light into small files for the website."""

import gzip
import json
import struct
from pathlib import Path

import bpy
import numpy as np
import scene
from mathutils import Vector
from shapes import Part, box

OUT = Path("out")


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
    m = scene.material("plaster", tone).copy()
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
    return out.reshape(image.size[1], image.size[0], 4)[::-1, :, :3].copy()  # first row: the far side


def calm(a: np.ndarray, rounds=2) -> np.ndarray:
    """Takes the grain out of a light map. Only soft light is stored, so nothing sharp is lost."""
    for _ in range(rounds):
        p = np.pad(a, ((2, 2), (2, 2), (0, 0)), mode="edge")
        k = (1, 4, 6, 4, 1)
        a = sum(w * p[i : i + a.shape[0], :] for i, w in enumerate(k)) / 16
        a = sum(w * a[:, i : i + a.shape[1] - 4] for i, w in enumerate(k)) / 16
    return a


def surroundings(size=(256, 128), samples=64, at=(0, 2.6, 5.0)) -> np.ndarray:
    """What shiny surfaces reflect: the whole view from the middle of the house."""
    cam = bpy.data.objects.new("round", bpy.data.cameras.new("round"))
    bpy.context.collection.objects.link(cam)
    cam.location = scene.flip([at])[0]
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


def shaded(p: Part, least=0.0) -> np.ndarray:
    """How much of the surroundings each point sees, standing on a floor."""
    scene.fresh()
    o = scene.add(p, "one")
    scene.add(box(4, 0.02, 4, "plaster", 0).at(0, -0.011, 0), "ground")
    bpy.context.scene.world.light_settings.distance = 0.35
    return small(np.maximum(bake_points(o, None, 96, "AO").mean(1), least)[:, None], 1.0)
