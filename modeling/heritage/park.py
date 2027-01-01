"""Append Park.blend and Pearl.blend to a local Parade Studio scene in memory (Blender 4.5).

The park and neighbouring vehicle are independent of the car and rig. Existing links would
also be affected by Blender's Make Local All, so only use a standalone studio.
The caller controls saving, render devices, lighting edits and camera changes.
"""

from hashlib import sha256
from pathlib import Path

import bpy


PARK_SHA256 = "2ef8dc840aff1dc60784f879087a60ff9018449dd4bc9874d7b79abef326b60c"
WORLD = "Daylight   /   Cloud and canopy"
GROUPS = (
    "40   •   Exhibition lawn",
    "Field • temporary barriers",
    "43   •   Showground   /   Sunlight",
    "46   •   Filtered sun   /   scrims",
    "42   •   Exhibition lawn   /   fescue",
    "44   •   Park   /   late summer",
)
STUDIO = ("50   •   White room", "51   •   Interior softboxes", "52   •   Cabin sitting")


PEARL_HASH = "1722c9356d8504aa1e8036d1704dbfc065bcfac15a7ffca26c7c260708114d8e"
PEARL = "48   •   Parked vehicles   /   Pearl"


def install_neighbour(path):
    """Bring in a separate closed vehicle. Its transforms never follow the hero doors."""
    data = bpy.data
    if (path.is_symlink() or not path.is_file() or path.stat().st_size != 36_871_183
            or sha256(path.read_bytes()).hexdigest() != PEARL_HASH):
        raise ValueError("Missing or changed Pearl.blend")
    if data.libraries or PEARL in data.collections:
        raise ValueError("Unexpected neighbour or library")
    expected = dict(collections=1, objects=1240, materials=77, meshes=883, curves=355, node_groups=2)
    with data.libraries.load(str(path), link=True) as (src, dst):
        for key, total in expected.items():
            names = getattr(src, key)
            if len(names) != total or set(names).intersection(getattr(data, key).keys()):
                raise ValueError(f"Unexpected or duplicate neighbour {key}")
        dst.collections = [PEARL]
    bpy.context.scene.collection.children.link(dst.collections[0])
    bpy.context.view_layer.update()
    if bpy.ops.object.make_local(type="ALL") != {"FINISHED"}:
        raise RuntimeError("Could not localize the neighbouring vehicle")
    library, = data.libraries
    if library.users_id:
        raise RuntimeError("The neighbouring vehicle still uses linked data")
    data.libraries.remove(library)
    # The collection stays in the render layer. Hide its bounds in the working viewport.
    bpy.context.view_layer.layer_collection.children[PEARL].hide_viewport = True


def inspect_neighbour(scene):
    """A global light-meter reading alone cannot detect a missing off-axis reflector."""
    layer = bpy.context.view_layer.layer_collection.children.get(PEARL)
    if (layer is None or layer.exclude or layer.collection.hide_render or layer.holdout
            or layer.indirect_only or abs(scene.cycles.filter_width - 1.42) > 1e-6):
        raise ValueError("Missing reflector, altered render layer or wrong filter width")
    group = layer.collection
    root = group.objects.get("Car park   /   Closed visitor")
    if root is None or root.type != "EMPTY" or root.animation_data or root.parent:
        raise ValueError("The neighbouring vehicle must be stationary")
    expected = ((0.05764168, 0.91618854, 0., 7.32620573),
                (-0.91618854, 0.05764168, 0., -7.12803602),
                (0., 0., 0.91799998, 0.), (0., 0., 0., 1.))
    if any(abs(root.matrix_world[i][j] - expected[i][j]) > 1.0e-6
           for i in range(4) for j in range(4)):
        raise ValueError("The neighbouring vehicle has moved")
    surfaces = [obj for obj in group.objects if obj.type != "EMPTY"]
    if (len(surfaces) != 1238 or sum(o.type == "MESH" for o in surfaces) != 883
            or any(o.type not in {"MESH", "CURVE"} or o.hide_render or not o.visible_glossy
                   or o.parent != root or o.animation_data or o.constraints for o in surfaces)):
        raise ValueError("Incomplete geometry or disabled reflections on the neighbouring vehicle")
    materials = {slot.material for obj in surfaces for slot in obj.material_slots}
    if None in materials or len(materials) != 77:
        raise ValueError("Incomplete neighbouring paint or glazing")
    return dict(meshes=883, curves=355, materials=len(materials),
                filter_width=scene.cycles.filter_width, position=list(root.matrix_world.translation))


def install(path):
    """Load the distributed library once. Reject unknown files and name conflicts."""
    scene = bpy.context.scene
    data = bpy.data
    if data.libraries or len(data.scenes) != 1 or bpy.context.mode != "OBJECT":
        raise ValueError("Open the standalone Parade Studio in Object Mode")
    if WORLD in data.worlds or any(name in data.collections for name in GROUPS):
        raise ValueError("Park already installed or a daylight name is in use")
    cameras = [obj for obj in scene.objects if obj.type == "CAMERA"]
    hero = [obj for obj in cameras if obj.name.startswith("D1 ")]
    if (len(cameras) != 26 or len(hero) != 1 or scene.world is None
            or any(name not in scene.collection.children for name in STUDIO)):
        raise ValueError("Expected the Parade Studio camera and lighting rig")
    source = Path(path).resolve(strict=True)
    if source.stat().st_size != 45_843_292 or sha256(source.read_bytes()).hexdigest() != PARK_SHA256:
        raise ValueError("Unexpected park library")

    # A regular append keeps source-library paths in reusable datablocks.
    # Link temporarily, localize, and drop the empty link before any save.
    with data.libraries.load(str(source), link=True) as (src, dst):
        for key in ("objects", "meshes", "lights", "materials", "images"):
            clash = set(getattr(src, key)).intersection(getattr(data, key).keys())
            if clash:
                raise ValueError(f"Park {key} name in use: {min(clash)}")
        dst.collections = list(GROUPS)
        dst.worlds = [WORLD]
    scene.world.use_fake_user = True
    scene.world = dst.worlds[0]
    for group in dst.collections:
        scene.collection.children.link(group)
    bpy.context.view_layer.update()
    if bpy.ops.object.make_local(type="ALL") != {"FINISHED"}:
        raise RuntimeError("Could not localize the park")
    library, = data.libraries
    if library.users_id:
        raise RuntimeError("The park still has linked data")
    data.libraries.remove(library)
    for name in src.images:
        image = data.images[name]
        # Replace the whole fixed-size path buffer, including unused bytes.
        image.filepath_raw = "/" * 1023
        image.filepath_raw = image.packed_files[0].filepath

    install_neighbour(source.with_name("Pearl.blend"))
    for name in STUDIO:
        rig = scene.collection.children[name]
        rig.hide_render = rig.hide_viewport = True
    scene.name = "Phantom VIII  |  00   •   草坪日光"
    scene.camera = hero[0]
    view = scene.view_settings
    view.view_transform = "Standard"
    view.look = "None"
    view.exposure = 0.418
    view.gamma = 1.0
    view.use_curve_mapping = view.use_white_balance = False
    cycles = scene.cycles
    scene.render.use_overwrite = False
    scene.render.use_persistent_data = True
    cycles.filter_width = 1.42
    cycles.seed = 43
    cycles.use_animated_seed = False
    cycles.glossy_bounces = 7
    cycles.transmission_bounces = 12
    cycles.transparent_max_bounces = 24
    cycles.sample_clamp_indirect = 9
    cycles.blur_glossy = 0.12
    cycles.caustics_reflective = cycles.caustics_refractive = False
    cycles.samples = 256
    cycles.adaptive_min_samples = 40
    cycles.adaptive_threshold = 0.006
    bpy.context.view_layer.update()
    inspect_neighbour(scene)
    return scene
