"""Add study-specific glaze gradients and macro views to the two photo examples."""

from pathlib import Path
from mathutils import Vector
import sys
import bpy
import json
import math
import shutil
import os

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from png_clean import clean_bytes

kind, dest, pixels, samples = sys.argv[sys.argv.index("--") + 1 :]
if kind not in ("red", "cup") or not bpy.app.background:
    raise ValueError("Use red or cup in background Blender")
cup = kind == "cup"
scene = bpy.context.scene
obj = scene.objects["Profile"]
mesh = obj.data
src = Path(bpy.data.filepath).parent
dest = Path(dest).resolve()
dest.mkdir(parents=True, exist_ok=False)
shutil.copyfile(src / "design.json", dest / "design.json")
spec = json.loads((src / "design.json").read_text())
height = spec["size_mm"][2]
if height != (89 if cup else 235):
    raise ValueError("Profile mismatch")


# Colors are inferred studio sRGB. Every control point carries a color around the screw.
def rgb(hexcode):
    def linear(x):
        return x / 12.92 if x < 0.04045 else ((x + 0.055) / 1.055) ** 2.4

    return [linear(b / 255) for b in bytes.fromhex(hexcode)]


def interpolate(stops, z):
    for (u, a), (v, b) in zip(stops, stops[1:]):
        if z <= v:
            return [x + (y - x) * max(0, (z - u) / (v - u)) for x, y in zip(rgb(a), rgb(b))]
    return rgb(stops[-1][1])


outer = (
    [
        (0, "ab7a4d"),
        (0.6, "d8b283"),
        (1.2, "30251e"),
        (5, "29201b"),
        (28, "171517"),
        (48, "1e191b"),
        (87.8, "2a2122"),
        (88.6, "8e8278"),
        (89, "dce3e3"),
    ]
    if cup
    else [
        (0, "aa744a"),
        (1.5, "6d2b27"),
        (12, "781b29"),
        (82, "8a1828"),
        (138, "981524"),
        (164, "790f1a"),
        (209, "810b16"),
        (222, "ab443c"),
        (229, "be7463"),
        (234, "ddd0af"),
        (235, "fae9cf"),
    ]
)
colors = mesh.color_attributes.new(name="Ceramic", type="FLOAT_COLOR", domain="POINT")
top = max(range(len(mesh.vertices)), key=lambda i: mesh.vertices[i].co.z)
for i, v in enumerate(mesh.vertices):
    z = v.co.z
    tone = interpolate(outer, z)
    if cup and i >= top:
        tone = interpolate([(0, "c9d3d3"), (73, "e0e7e6"), (89, "dce3e3")], z)
    colors.data[i].color = (*tone, 1)
mesh.color_attributes.active_color = colors
mesh.update()
bpy.context.view_layer.update()

# A neutral dielectric PBR material lets the glTF viewer multiply by COLOR_0.
portable = bpy.data.materials.new("Porcelain")
portable.use_nodes = True
surface = portable.node_tree.nodes.get("Principled BSDF")
surface.inputs["Base Color"].default_value = (1, 1, 1, 1)
surface.inputs["Roughness"].default_value = 0.23
obj.data.materials[0] = portable
bpy.ops.object.select_all(action="DESELECT")
bpy.context.view_layer.objects.active = obj
obj.select_set(True)
bpy.ops.export_scene.gltf(
    filepath=str(dest / "profile.glb"),
    use_selection=True,
    export_format="GLB",
    export_apply=True,
    export_animations=False,
    export_vertex_color="ACTIVE",
)

mat = portable.copy()
mat.name = "镜黑釉 · 白瓷内壁" if cup else "铜红釉 · 乳白口沿"
obj.data.materials[0] = mat
nodes = mat.node_tree.nodes
link = mat.node_tree.links.new
surface = nodes.get("Principled BSDF")
surface.inputs["Coat Weight"].default_value = 0.34
surface.inputs["Coat Roughness"].default_value = 0.124
surface.inputs["Roughness"].default_value = 0.195 if cup else 0.14


def node(kind, x, y):
    n = nodes.new("ShaderNode" + kind)
    n.location = (x, y)
    return n


tint = node("Attribute", -640, 360)
tint.attribute_name = "Ceramic"
coord = node("TexCoord", -1230, -170)
grain = node("TexNoise", -966, -40)
link(coord.outputs["Object"], grain.inputs["Vector"])
grain.inputs["Scale"].default_value = 0.88 if cup else 0.44
grain.inputs["Detail"].default_value = 6
grain.inputs["Roughness"].default_value = 0.70
ramp = node("ValToRGB", -635, 30)
for item, tone, pos in zip(ramp.color_ramp.elements, (0.38, 1.45), (0.22, 0.76)):
    item.position = pos
    item.color = (tone, tone, tone, 1)
link(grain.outputs["Fac"], ramp.inputs["Fac"])
mix = node("MixRGB", -300, 290)
mix.blend_type = "MULTIPLY"
mix.inputs[0].default_value = 0.23 if cup else 0.58
link(tint.outputs["Color"], mix.inputs[1])
link(ramp.outputs["Color"], mix.inputs[2])
link(mix.outputs[0], surface.inputs["Base Color"])
pits = node("TexNoise", -660, -300)
link(coord.outputs["Object"], pits.inputs["Vector"])
pits.inputs["Scale"].default_value = 4.0
pits.inputs["Detail"].default_value = 3.0
bump = node("Bump", -310, -260)
bump.inputs["Distance"].default_value = 0.000018
bump.inputs["Strength"].default_value = 0.10
link(pits.outputs["Fac"], bump.inputs["Height"])
link(bump.outputs[0], surface.inputs["Normal"])

scale = height * 0.001
slate = scene.objects["Slate"].active_material.node_tree.nodes.get("Principled BSDF")
slate.inputs["Base Color"].default_value = (0.77, 0.78, 0.77, 1)
scene.world.color = (0.39, 0.405, 0.425) if cup else (0.57, 0.61, 0.64)
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.render.resolution_x = scene.render.resolution_y = int(pixels)
scene.cycles.samples = int(samples)
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.015
scene.cycles.use_denoising = True
scene.render.image_settings.color_mode = "RGB"
for name, loc, watts, sx, sy in [
    ("Softbox", (-1.6, -2.2, 2.75), 88, 1.60, 1.8),
    ("Silk", (1.55, -1.6, 2.5), 58, 1.32, 1.25),
    ("Rim", (-2.0, 1.8, 1.6), 19, 0.46, 1.9),
    ("Fill", (0.8, -1.7, 0), 4, 1.7, 1.8),
]:
    ob = scene.objects[name]
    ob.location = Vector(loc) * scale
    ob.rotation_euler = (Vector((0, 0, scale * 0.5)) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = watts * scale**2
    ob.data.size, ob.data.size_y = sx * scale, sy * scale


def camera(z, angle, extent):
    target = Vector((0, 0, z)) * scale
    cam = scene.camera
    cam.location = target + Vector((0, -4, 4 * math.tan(math.radians(angle)))) * scale
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.ortho_scale = extent * scale


camera(0.49, 11.1 if cup else 4.15, 1.335 if cup else 1.27)
scene.render.filepath = "//profile.png"
bpy.ops.wm.save_as_mainfile(filepath=str(dest / "profile.blend"), compress=True)
bpy.ops.render.render(write_still=True)
camera(0.83 if cup else 0.865, 24 if cup else 11, 0.62 if cup else 0.395)
scene.render.filepath = str(dest / "detail.png")
bpy.ops.render.render(write_still=True)
for path in (dest / "profile.png", dest / "detail.png"):
    tmp = path.with_suffix(".tmp")
    with tmp.open("xb") as f:
        f.write(clean_bytes(path.read_bytes(), keep_profile=True))
    os.replace(tmp, path)
