"""Create a second, editable passenger lighting setup in a new folder.
Use the supplied studio file with Blender in background mode.
"""

import argparse
import bpy as b
from mathutils import Vector
from pathlib import Path
import sys
import json
import hashlib
import math

EXPECTED = "8cfd5ccba92f5179d903d5e0cb7fe7a6e8c1b7093be370faccd62a0f0152a3cd"
POSE = {
    "eye": [0.147, 1.184, 0.859],
    "aim": [1.026, 0.531, 0.814],
    "door": 35.9,
    "front": 38,
    "lens": 17.71,
    "shift": [0.202, -0.027],
    "focus": 1.19,
    "ev": -0.18,
    "side": 16.77,
    "wind": 0.55,
    "back": 5.51,
    "low": [1, 0.792, 0.322],
    "high": [0.003, 0.002, 0.002],
    "contour": [[0.545, -1.563, 1.324], [0.641, 0.296, 0.638], 143, [1.248, 0.595], [1, 0.941, 0.868]],
    "fill": [[0.099, 0.621, 0.55], [0.221, 0.082, 0.212], 6.095, [0.457, 0.344], [0.766, 0.865, 1]],
    "strip": [[0.827, -0.354, 1.342], [0.52, 0.378, 0.537], 12.03, [0.322, 0.251], [1, 0.985, 0.979]],
    "key": [[-0.15, -1.18, 1.433], [0.932, 0.422, 0.88], 31, [0.685, 0.33], [1, 0.967, 0.9]],
    "rim": [[1.26, 1.422, 1.53], [1.018, -0.221, 0.973], 32, [0.791, 0.324], [1, 0.958, 0.9]],
    "camera": [[0.18, 1.416, 1.211], [0.942, 0.296, 0.934], 11, [0.64, 0.764], [0.948, 0.921, 0.977]],
    "rise": [0.284, 0.704],
}


def digest(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for data in iter(lambda: f.read(2**20), b""):
            h.update(data)
    return h.hexdigest()


def configure():
    s = b.context.scene
    objects = s.objects
    render = s.render
    if s.use_nodes or render.use_sequencer or render.use_border:
        raise ValueError("Use the original camera configuration.")
    s.frame_set(1)
    source = next(o for o in objects if o.name.startswith("P1 "))
    cam = source.copy()
    cam.data = source.data.copy()
    s.collection.objects.link(cam)
    s.camera = cam
    cam.name = "P11   /   Rear seats · Soft portrait"
    cam.data.name = cam.name
    ctrl = objects["Coach doors | Controls"]
    for g in s.collection.children_recursive:
        if g.name.startswith(("50 ", "51 ", "46 ")):
            g.hide_render = True
        if g.name.startswith("52 "):
            g.hide_render = g.hide_viewport = False
    for lamp in s.objects:
        if lamp.type == "LIGHT" and not lamp.name.startswith("Parade |"):
            lamp.hide_render = True
    s.world.node_tree.nodes["Background"].inputs[1].default_value = 0.028

    def panel(name):
        source = b.data.lights.new(name, "AREA")
        source.shape = "RECTANGLE"
        ob = b.data.objects.new(name, source)
        s.collection.objects.link(ob)
        return ob

    def fire(ob, pt, aim, watts, dims, tint):
        ob.location = pt
        ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
        ob.data.energy = watts
        ob.data.size, ob.data.size_y = dims
        ob.data.color = tint

    def silk(ob, ev, base, top):
        tree = ob.data.materials[0].node_tree
        ramp = next(n for n in tree.nodes if n.type == "VALTORGB").color_ramp
        ramp.elements[0].color = (*base, 1)
        ramp.elements[1].color = (*top, 1)
        emit = next(n for n in tree.nodes if n.type == "EMISSION")
        emit.inputs[1].default_value = ev

    back = objects["Parade | Front diffusion"].copy()
    back.data = back.data.copy()
    back.data.materials[0] = back.data.materials[0].copy()
    s.collection.objects.link(back)
    back.name = "Portrait | Rear cyclorama"
    back.location.x = 7.8
    back.scale.z = 1.4
    strip = panel("Cross light")
    key = panel("Wing light")
    rim = panel("Window strip")
    camera = panel("Door return")

    v = POSE
    for k, a in zip(("FL", "FR", "RL", "RR"), [0, v.get("front", 65), 0, v["door"]]):
        ctrl[k] = float(a)
    ctrl.update_tag()
    cam.location = v["eye"]
    cam.rotation_euler = (Vector(v["aim"]) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = v["lens"]
    cam.data.shift_x, cam.data.shift_y = v["shift"]
    cam.data.dof.focus_distance = v.get("focus", 1.22)
    cam.data.dof.aperture_fstop = 12.0
    s.view_settings.exposure = v.get("ev", -0.15)
    silk(objects["Parade | Side diffusion"], v["side"], v["low"], v["high"])
    silk(objects["Parade | Front diffusion"], v["wind"], v["low"], v["high"])
    # The rear glass and tinted side glass do not receive the same gradient.
    # Both panels remain luminous geometry, including in reflections.
    silk(back, v["back"], [1, .89, .957], [.019, .019, .025])
    lamp = objects["Parade | Side diffusion"].data.materials[0]
    ramp = next(n for n in lamp.node_tree.nodes if n.type == "VALTORGB").color_ramp
    ramp.elements[0].position, ramp.elements[1].position = v["rise"]
    fire(objects["Parade | Seat contour"], *v["contour"])
    fire(objects["Parade | Soft return"], *v["fill"])
    fire(strip, *v["strip"])
    fire(key, *v["key"])
    fire(rim, *v["rim"])
    fire(camera, *v["camera"])
    b.context.view_layer.update()
    dg = b.context.evaluated_depsgraph_get()
    hinges = [
        math.degrees(objects["Hinge " + k].evaluated_get(dg).matrix_world.to_euler().z)
        for k in ("FL", "FR", "RL", "RR")
    ]
    if any(abs(a - expected) > 0.001 for a, expected in zip(hinges, [0.0, POSE["front"], 0.0, -POSE["door"]])):
        raise ValueError("Check the parked door pose")
    render.resolution_percentage = 100
    render.resolution_x = 3360
    render.resolution_y = 2240
    render.filepath = "//portrait.png"
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGB"
    render.image_settings.color_depth = "16"
    render.film_transparent = False
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.cycles.use_denoising = True
    s.cycles.denoising_use_gpu = False
    s.cycles.samples = 256
    s.cycles.adaptive_min_samples = 24
    s.cycles.adaptive_threshold = 0.006
    return cam


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path, help="New directory for an editable lighting study")
    args = cli.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])
    file = Path(b.data.filepath)
    if not b.app.background or not file.is_file() or digest(file) != EXPECTED:
        raise ValueError("Open the published Phantom_Parade.blend in background mode")
    out = args.directory.absolute()
    out.mkdir(parents=True, exist_ok=False)
    cam = configure()
    copy = out / "Portrait.blend"
    if b.ops.wm.save_as_mainfile(filepath=str(copy), compress=True, copy=True) != {"FINISHED"}:
        raise RuntimeError("Could not save portrait")
    if digest(file) != EXPECTED:
        raise ValueError("The studio input changed.")
    receipt = dict(
        studio_sha256=EXPECTED,
        model_sha256=digest(copy),
        script=digest(Path(__file__)),
        camera=cam.name,
        setup=POSE,
    )
    with (out / "setup.json").open("x", encoding="utf-8") as f:
        json.dump(receipt, f, ensure_ascii=False, indent=2)
    print("P11", copy, receipt["model_sha256"], flush=True)


if __name__ == "__main__":
    main()
