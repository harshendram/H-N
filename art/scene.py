"""Puts finished parts into Blender, for pictures and for baking."""

import json
import math
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from shapes import MATERIALS, Part

HERE = Path(__file__).resolve().parent
SHARED = HERE if (HERE / "plan.json").exists() else HERE.parent / "web" / "src" / "world"
PLAN = json.loads((SHARED / "plan.json").read_text())
PALETTE = json.loads((SHARED / "palette.json").read_text())


def linear(hexa: str):
    c = [int(hexa[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    return [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c]


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.cycles.use_denoising = True
    s.view_settings.view_transform = "Standard"
    s.world = bpy.data.worlds.new("sky")
    return s


def sky(color, strength):
    w = bpy.context.scene.world
    w.use_nodes = True
    n = w.node_tree.nodes.get("Background") or w.node_tree.nodes.new("ShaderNodeBackground")
    n.inputs[0].default_value, n.inputs[1].default_value = (*color, 1), strength


def material(name: str, tint=None, glow=0.0):
    key = f"{name}{tint or ''}{glow or ''}"
    if key in bpy.data.materials:
        return bpy.data.materials[key]
    color, rough, metal = PALETTE[name]
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*linear(tint or color), 1)
    b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value = rough, metal
    if glow:
        b.inputs["Emission Color"].default_value = (*linear(color), 1)
        b.inputs["Emission Strength"].default_value = glow
    return m


def flip(v):
    """From y up to Blender's z up."""
    v = np.asarray(v, float)
    return np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1)


def add(part: Part, name: str, tint=None, glow=None):
    """The points keep their order, so baked values can be read back one to one."""
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(part.v))
    mesh.vertices.foreach_set("co", flip(part.v).astype(np.float32).ravel())
    mesh.loops.add(len(part.t) * 3)
    mesh.loops.foreach_set("vertex_index", part.t.astype(np.int32).ravel())
    mesh.polygons.add(len(part.t))
    mesh.polygons.foreach_set("loop_start", np.arange(0, len(part.t) * 3, 3, dtype=np.int32))
    used = sorted(set(part.m.tolist()))
    for i in used:
        mesh.materials.append(
            material(MATERIALS[i], tint if MATERIALS[i] == "body" else None, (glow or {}).get(MATERIALS[i], 0))
        )
    lookup = np.zeros(len(MATERIALS), np.int32)
    lookup[used] = np.arange(len(used))
    mesh.polygons.foreach_set("material_index", lookup[part.m[part.t[:, 0]]])
    mesh.polygons.foreach_set("use_smooth", np.ones(len(part.t), bool))
    mesh.update()
    mesh.normals_split_custom_set_from_vertices(flip(part.n).astype(np.float32).tolist())
    o = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(o)
    return o


def place(part, x=0, y=0, z=0, turn=0):
    return part.turn("y", turn).at(x, y, z)


def look(at, distance, side, up, fov=26, size=(1600, 900)):
    cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    bpy.context.collection.objects.link(cam)
    a, b = math.radians(side), math.radians(up)
    eye = np.array(
        [
            [
                at[0] + distance * math.cos(b) * math.sin(a),
                at[1] + distance * math.sin(b),
                at[2] + distance * math.cos(b) * math.cos(a),
            ]
        ]
    )
    eye, goal = Vector(flip(eye)[0]), Vector(flip(np.array([at]))[0])
    cam.matrix_world = Matrix.Translation(eye) @ (goal - eye).to_track_quat("-Z", "Y").to_matrix().to_4x4()
    cam.data.sensor_fit, cam.data.angle_y = "VERTICAL", math.radians(fov)
    cam.data.clip_end = 500
    s = bpy.context.scene
    s.camera, s.render.resolution_x, s.render.resolution_y = cam, *size
    return cam


def sun(direction, strength, color=(1, 0.86, 0.68), soft=1.5):
    light = bpy.data.lights.new("sun", "SUN")
    light.energy, light.color, light.angle = strength, color, math.radians(soft)
    o = bpy.data.objects.new("sun", light)
    o.matrix_world = Vector(flip(np.array([direction]))[0]).to_track_quat("-Z", "Y").to_matrix().to_4x4()
    bpy.context.collection.objects.link(o)
    return o


def picture(path, samples=48):
    s = bpy.context.scene
    s.cycles.samples = samples
    s.render.image_settings.file_format = "JPEG"
    s.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
