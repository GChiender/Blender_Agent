"""Blender driver for editable profile meshes, lighting and round-trip checks."""

import json
import math
from pathlib import Path
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from presentation import prepare_workspace

spec = json.loads(Path("design.json").read_bytes())
points = spec["profile_mm"]
w, _, h = spec["size_mm"]
low, high = min(z for r, z in points), max(z for r, z in points)
segments = spec["segments"]
origin = Vector((0, 0, (low + high) * 0.0005))
scale = max(w, h) * 0.001


def require(valid, message):
    if not valid:
        raise ValueError(message)


def connected(vertices):
    """Count components by indexed edge adjacency."""
    remaining = set(vertices)
    count = 0
    while remaining:
        todo = [remaining.pop()]
        count += 1
        while todo:
            v = todo.pop()
            for edge in v.link_edges:
                link = edge.other_vert(v)
                if link in remaining:
                    remaining.remove(link)
                    todo.append(link)
    return count


def inspect(obj, imported=False):
    """Evaluate a temporary copy in mm, leaving the editable profile untouched."""
    bpy.context.view_layer.update()
    mesh = bmesh.new()
    try:
        mesh.from_object(obj, bpy.context.evaluated_depsgraph_get())
        for v in mesh.verts:
            v.co = (obj.matrix_world @ v.co) * 1000
        if imported:  # Only GLB may split vertices at attribute seams.
            bmesh.ops.remove_doubles(mesh, verts=list(mesh.verts), dist=0.00001)
        mesh.normal_update()
        require(
            mesh.faces and all(e.is_manifold and e.is_contiguous for e in mesh.edges),
            "Open mesh or inconsistent winding",
        )
        require(all(v.is_manifold for v in mesh.verts), "Non-manifold vertex")
        require(all(face.calc_area() > 0 for face in mesh.faces), "Zero-area face")
        count = connected(mesh.verts)
        chi = len(mesh.verts) - len(mesh.edges) + len(mesh.faces)
        require(count == 1 and chi == 2 - 2 * spec["genus"], "Connectivity or Euler check failed")
        volume = mesh.calc_volume(signed=True)
        require(
            math.isclose(volume, spec["mesh_mm3"], rel_tol=5e-5),
            f"Unexpected signed volume {volume} vs {spec['mesh_mm3']}",
        )
        lo = [min(v.co[i] for v in mesh.verts) for i in range(3)]
        hi = [max(v.co[i] for v in mesh.verts) for i in range(3)]
        intended = [-w / 2, -w / 2, low, w / 2, w / 2, high]
        require(
            all(abs(x - y) <= 0.001 for x, y in zip(lo + hi, intended)), "Coordinate or unit mismatch"
        )
        # Each quarter-turn must independently recover the wall and cavity.
        max_error = 0.0
        for axis in (0, 1):
            for sign in (1, -1):
                sites = [
                    (math.hypot(v.co.x, v.co.y), v.co.z)
                    for v in mesh.verts
                    if abs(v.co[1 - axis]) <= 0.0005 and sign * v.co[axis] >= -0.0005
                ]
                require(len(sites) == len(points), "Unexpected section point count")
                for expected in points:
                    match = min(sites, key=lambda pair: math.dist(pair, expected))
                    max_error = max(max_error, math.dist(match, expected))
                    sites.remove(match)
        require(max_error <= 0.005, "Meridian differs from design")
        return dict(
            faces=len(mesh.faces),
            vertices=len(mesh.verts),
            watertight=True,
            components=count,
            genus=count - chi // 2,
            volume_mm3=volume,
            size_mm=[b - a for a, b in zip(lo, hi)],
            meridians_checked=4,
            max_section_error_mm=max_error,
        )
    finally:
        mesh.free()


def revolve(scene):
    verts = [(r, 0, z) for r, z in points]
    edges = [(i, i + 1) for i in range(len(points) - 1)]
    if spec["genus"]:
        edges.append((len(points) - 1, 0))
    data = bpy.data.meshes.new("Wall profile")
    data.from_pydata(verts, edges, [])
    data.update()
    native = bpy.data.objects.new("Profile", data)
    scene.collection.objects.link(native)
    native.scale = (0.001,) * 3
    spin = native.modifiers.new("Revolution", "SCREW")
    spin.axis = "Z"
    spin.angle = math.tau
    spin.steps = spin.render_steps = segments
    spin.use_merge_vertices = True
    spin.merge_threshold = 0.00001
    spin.use_normal_flip = True
    spin.use_smooth_shade = True
    spin.show_in_editmode = True
    return native


def color():
    def linear(byte):
        x = byte / 255
        return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4

    return tuple(linear(v) for v in bytes.fromhex(spec["glaze"][1:])) + (1.0,)


def material(name, rgba, roughness):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = rgba
    mat.use_nodes = True
    surface = mat.node_tree.nodes.get("Principled BSDF")
    surface.inputs["Base Color"].default_value = rgba
    surface.inputs["Roughness"].default_value = roughness
    return mat, surface


def celadon():
    mat, surface = material("Celadon · glaze", color(), 0.23)
    surface.inputs["Coat Weight"].default_value = 0.28
    surface.inputs["Coat Roughness"].default_value = 0.16
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new

    def node(name, x, y):
        n = nodes.new("ShaderNode" + name)
        n.location = (x, y)
        return n

    # Generated coords on a zero-width XZ profile collapse one texture axis.
    # The evaluated object has isotropic local coordinates in millimeters.
    coords = node("TexCoord", -1940, 70).outputs["Object"]
    normalize = node("VectorMath", -1680, 70)
    normalize.operation = "SCALE"
    normalize.inputs["Scale"].default_value = 1 / max(w, h)
    link(coords, normalize.inputs[0])
    tex = normalize.outputs[0]
    clay = node("TexNoise", -1300, 350)
    link(tex, clay.inputs["Vector"])
    clay.inputs["Scale"].default_value = 6.0
    clay.inputs["Detail"].default_value = 5.0
    clay.inputs["Roughness"].default_value = 0.66
    ramp = node("ValToRGB", -1020, 330)
    link(clay.outputs["Fac"], ramp.inputs["Fac"])
    for element, pos, factor in zip(ramp.color_ramp.elements, (0.26, 0.72), (0.56, 1.30)):
        element.position = pos
        element.color = [min(c * factor, 1) for c in color()[:3]] + [1]

    # Glaze crazing, broken up by multiscale distortion and fine pits.
    distortion = node("TexNoise", -1310, -160)
    distortion.inputs["Scale"].default_value = 25
    link(tex, distortion.inputs["Vector"])
    warp = node("VectorMath", -1060, -130)
    warp.operation = "MULTIPLY_ADD"
    warp.inputs[1].default_value = (0.039,) * 3
    link(distortion.outputs["Color"], warp.inputs[0])
    link(tex, warp.inputs[2])
    cracks = node("TexVoronoi", -850, -160)
    cracks.feature = "DISTANCE_TO_EDGE"
    cracks.inputs["Scale"].default_value = 15.0
    link(warp.outputs[0], cracks.inputs["Vector"])
    fracture = node("ValToRGB", -635, -110)
    fracture.color_ramp.elements[0].color = (0.46, 0.41, 0.34, 1.0)
    fracture.color_ramp.elements[1].position = 0.022
    link(cracks.outputs["Distance"], fracture.inputs["Fac"])
    mix = node("MixRGB", -347, 290)
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 0.68
    link(ramp.outputs["Color"], mix.inputs[1])
    link(fracture.outputs["Color"], mix.inputs[2])
    foot = node("SeparateXYZ", -1050, 710)
    link(coords, foot.inputs[0])
    base = node("Math", -815, 690)
    base.operation = "MULTIPLY_ADD"
    base.inputs[1].default_value = h * 0.008
    link(distortion.outputs["Fac"], base.inputs[0])
    link(foot.outputs["Z"], base.inputs[2])
    bare = node("Math", -600, 700)
    bare.operation = "LESS_THAN"
    bare.inputs[1].default_value = low + h * 0.017
    link(base.outputs[0], bare.inputs[0])
    biscuit = node("MixRGB", -335, 670)
    biscuit.inputs[2].default_value = (0.32, 0.177, 0.084, 1)
    link(bare.outputs[0], biscuit.inputs[0])
    link(mix.outputs[0], biscuit.inputs[1])
    link(biscuit.outputs[0], surface.inputs["Base Color"])
    rough = node("Math", -340, 925)
    rough.operation = "MULTIPLY_ADD"
    rough.inputs[1].default_value = 0.49
    rough.inputs[2].default_value = 0.19
    link(bare.outputs[0], rough.inputs[0])
    link(rough.outputs[0], surface.inputs["Roughness"])
    pores = node("TexNoise", -835, -535)
    pores.inputs["Scale"].default_value = 215
    pores.inputs["Detail"].default_value = 2.0
    link(tex, pores.inputs["Vector"])
    bump = node("Bump", -330, -300)
    bump.inputs["Strength"].default_value = 0.19
    bump.inputs["Distance"].default_value = scale * 0.00033
    link(pores.outputs["Fac"], bump.inputs["Height"])
    link(bump.outputs["Normal"], surface.inputs["Normal"])
    return mat


def studio(scene, resolution, samples):
    def place(data, vec):
        ob = bpy.data.objects.new(data.name, data)
        scene.collection.objects.link(ob)
        ob.location = origin + Vector(vec) * scale
        ob.rotation_euler = (origin - ob.location).to_track_quat("-Z", "Y").to_euler()
        ob.hide_set(True)
        return ob

    cam = bpy.data.cameras.new("Inspection")
    cam.type = "ORTHO"
    cam.ortho_scale = 1.32 * scale
    cam.clip_start = 0.00001
    scene.camera = place(cam, (1.25, -3.9, 1.12 if w > h else 0.70))
    for name, loc, energy, width, height, tint in (
        ("Softbox", (-1.65, -2.0, 2.2), 116, 1.25, 2.6, (1, 0.93, 0.79)),
        ("Silk", (1.7, 0.9, 1), 65, 0.48, 2.1, (0.88, 0.94, 1)),
        ("Rim", (-1.75, 1.7, 1.4), 92, 0.35, 2.4, (1, 0.89, 0.68)),
        ("Fill", (1.4, -1.5, 0.4), 8, 1.5, 1.8, (0.76, 0.92, 1)),
    ):
        light = bpy.data.lights.new(name, "AREA")
        light.shape = "RECTANGLE"
        light.energy = energy * scale**2
        light.size, light.size_y = width * scale, height * scale
        light.color = tint
        place(light, loc)
    bpy.ops.mesh.primitive_plane_add(size=100 * scale, location=(0, 0, low / 1000))
    floor = bpy.context.object
    floor.name = "Slate"
    floor.data.materials.append(material("Warm grey", (0.102, 0.089, 0.07, 1.0), 0.82)[0])
    floor.hide_set(True)
    scene.world = bpy.data.worlds.new("Gallery")
    scene.world.color = (0.16, 0.175, 0.18)
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.resolution_x = scene.render.resolution_y = resolution
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.filepath = "//profile.png"
    scene.render.use_stamp = False


def unwrap(mesh, size):
    """Map angle and section arc length. Split the axial seam and both poles."""
    tree = KDTree(len(points))
    lengths = [0.0]
    for i, p in enumerate(points):
        tree.insert((*p, 0), i)
        if i:
            lengths.append(lengths[-1] + math.dist(points[i - 1], p))
    tree.balance()
    total = lengths[-1] + (math.dist(points[-1], points[0]) if spec["genus"] else 0.0)
    uv = []
    for vertex in mesh.vertices:
        x, y, z = vertex.co
        radius = math.hypot(x, y)
        _, index, err = tree.find((radius, z, 0))
        require(err < 0.005, "Cannot recover the section for UV mapping")
        u = math.atan2(y, x) / math.tau % 1 if points[index][0] else None
        uv.append((u, lengths[index] / total))
    layer = mesh.uv_layers.new(name="Revolution")
    pad = 4 / size
    for poly in mesh.polygons:
        corners = [uv[index] for index in poly.vertices]
        axes = []
        # Only the angle wraps on an open section. A tube also has a V seam.
        for axis, values in enumerate(zip(*corners)):
            valid = [v for v in values if v is not None]
            if (axis == 0 or spec["genus"] == 1) and max(valid) - min(valid) > 0.5:
                values = [v + 1 if v is not None and v < 0.5 else v for v in values]
                valid = [v for v in values if v is not None]
            middle = sum(valid) / len(valid)
            axes.append([pad + (1 - 2 * pad) * (middle if v is None else v) for v in values])
        for loop, pair in zip(poly.loop_indices, zip(*axes)):
            layer.data[loop].uv = pair


def export(obj, size):
    """Use a disposable evaluated mesh after the editable project has been saved."""
    mat, shader = material("Glaze", color(), 0.23)
    if size:
        evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = bpy.data.meshes.new_from_object(evaluated)
        unwrap(mesh, size)
        copy = bpy.data.objects.new("Glazed vessel", mesh)
        bpy.context.scene.collection.objects.link(copy)
        copy.matrix_world = obj.matrix_world.copy()
        obj.hide_render = True
        obj.select_set(False)
        copy.select_set(True)
        bpy.context.view_layer.objects.active = copy
        # Bake color only. Lights and camera must never be painted into the glaze.
        tree = mesh.materials[0].node_tree
        tint = tree.nodes.get("Principled BSDF").inputs["Base Color"].links[0].from_socket
        emission = tree.nodes.new("ShaderNodeEmission")
        tree.links.new(tint, emission.inputs["Color"])
        tree.links.new(emission.outputs[0], tree.nodes.get("Material Output").inputs["Surface"])
        image = bpy.data.images.new("Glaze color", width=size, height=size, alpha=False)
        target = tree.nodes.new("ShaderNodeTexImage")
        target.image = image
        tree.nodes.active = target
        bpy.context.scene.cycles.samples = 1
        require(
            bpy.ops.object.bake(type="EMIT", margin=6, margin_type="EXTEND") == {"FINISHED"},
            "Glaze baking failed",
        )
        image.pack()
        baked = mat.node_tree.nodes.new("ShaderNodeTexImage")
        baked.image = image
        mat.node_tree.links.new(baked.outputs[0], shader.inputs["Base Color"])
        obj = copy
    obj.data.materials[0] = mat
    bpy.ops.export_scene.gltf(
        filepath=str(Path("profile.glb").resolve()),
        use_selection=True,
        export_format="GLB",
        export_apply=True,
        export_animations=False,
    )


def create(resolution, samples, bake_size):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.length_unit = "MILLIMETERS"
    obj = revolve(scene)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    inspect(obj)
    obj.data.materials.append(celadon())
    studio(scene, resolution, samples)
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    prepare_workspace(scene, origin, scale)
    bpy.ops.wm.save_as_mainfile(filepath=str(Path("profile.blend").resolve()), compress=False)
    bpy.ops.render.render(write_still=True)
    export(obj, bake_size)


def verify(bake_size):
    scene = bpy.context.scene
    obj = scene.objects["Profile"]
    (spin,) = obj.modifiers
    require(
        spin.type == "SCREW"
        and spin.axis == "Z"
        and spin.show_viewport
        and spin.show_render
        and spin.steps == spin.render_steps == segments
        and math.isclose(spin.angle, math.tau, abs_tol=1e-5)
        and spin.iterations == 1
        and not spin.screw_offset
        and spin.use_merge_vertices,
        "Expected an editable Screw modifier",
    )
    xyz = [(obj.matrix_world @ v.co) * 1000 for v in obj.data.vertices]
    require(
        len(xyz) == len(points)
        and not obj.data.polygons
        and all(math.dist(p, (r, 0, z)) < 0.001 for p, (r, z) in zip(xyz, points)),
        "Control points do not match",
    )
    native = inspect(obj)
    picture = bpy.data.images.load(str(Path("profile.png").resolve()))
    pixels = np.empty(len(picture.pixels), dtype=np.float32)
    picture.pixels.foreach_get(pixels)
    require(np.ptp(pixels.reshape(-1, 4)[:, :3], axis=0).max() > 0.01, "Uniform image")
    resolution = list(picture.size)
    # Change a real control dimension, observe the evaluated result, never save it.
    for v in obj.data.vertices:
        v.co.x *= 1.01
    obj.data.update()
    bpy.context.view_layer.update()
    delta = obj.dimensions.x * 1000 - native["size_mm"][0]
    require(math.isclose(delta, w * 0.01, rel_tol=0.001, abs_tol=0.0001), "Modifier did not rebuild")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(Path("profile.glb").resolve()))
    (glb,) = [item for item in bpy.context.scene.objects if item.type == "MESH"]
    result = dict(
        blender=bpy.app.version_string,
        active_screw=True,
        editable=native,
        glb=inspect(glb, imported=True),
        edit_delta_mm=delta,
        resolution=resolution,
    )
    if bake_size:
        (picture,) = [n.image for n in glb.data.materials[0].node_tree.nodes if n.type == "TEX_IMAGE"]
        require(
            len(glb.data.uv_layers) and list(picture.size) == [bake_size] * 2, "Missing baked texture"
        )
        pixels = np.empty(len(picture.pixels), dtype=np.float32)
        picture.pixels.foreach_get(pixels)
        region = pixels.reshape(bake_size, bake_size, 4)[8:-8:4, 8:-8:4, :3]
        require(np.ptp(region, axis=(0, 1)).max() > 0.01, "Uniform baked texture")
        result["glb"]["base_color_size"] = list(picture.size)
    with Path("reopen.json").open("x", encoding="utf8") as f:
        json.dump(result, f, allow_nan=False, indent=2)


if not bpy.app.background:
    raise RuntimeError("Background Blender only")
args = sys.argv[sys.argv.index("--") + 1 :]
if args[0] == "create":
    create(int(args[1]), int(args[2]), int(args[3]))
elif args[0] == "verify":
    verify(int(args[1]))
else:
    raise ValueError(args)
