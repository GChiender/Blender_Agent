"""One supplemental closed-door P9 shot. Nothing in the source file is saved.

Use Blender in offline background mode. Keep the official open-door P9 frame
and the registered D1 view separate. A different portrait has no D1 score.
"""
import argparse
import json
from pathlib import Path
import runpy
import struct
import sys
import tempfile
import time

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
CAMERAS = HERE.parent / "touring" / "parade" / "stills.py"


def setup(scene):
    """Existing soft boxes. Avoid burning out the steering wheel through an open door."""
    lamps = bpy.data.collections["52   •   Cabin sitting"]
    lamps.hide_viewport = lamps.hide_render = False
    bpy.data.collections["46   •   Filtered sun   /   scrims"].hide_render = True
    for k in ("Side", "Front"):
        lamps.objects["Parade | " + k + " diffusion"].hide_render = True
    targets = {
        "Seat contour": ((-0.12, -2.11, 1.26), (-0.97, -0.30, 0.97), 165.0),
        "Soft return": ((-0.20, 1.82, 1.25), (-0.94, 0.21, 0.82), 120.0),
    }
    for name, (eye, aim, power) in targets.items():
        obj = lamps.objects["Parade | " + name]
        obj.location = eye
        obj.rotation_euler = (Vector(aim) - obj.location).to_track_quat("-Z", "Y").to_euler()
        obj.data.energy = power
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 1.16
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for key in ("FL", "FR", "RL", "RR"):
        hinge = scene.objects["Hinge " + key].evaluated_get(depsgraph)
        if abs(hinge.matrix_world.to_euler().z) > 1e-6:
            raise ValueError(f"Door {key} is not closed")
    return targets


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("output", type=Path)
    cli.add_argument("--quick", action="store_true")
    cli.add_argument("--cpu", action="store_true")
    args = cli.parse_args(sys.argv[sys.argv.index("--") + 1:])
    src = Path(bpy.data.filepath)
    scene = bpy.context.scene
    if not (bpy.app.background and not bpy.app.online_access and src.is_file()):
        raise ValueError("Use a saved daylight scene in background, offline mode")
    if args.output.is_symlink() or args.output.exists():
        raise FileExistsError("Choose a new output directory")
    runpy.run_path(str(HERE / "build.py"))["verify"](scene)
    tools = runpy.run_path(str(CAMERAS))
    recipe = tools["plan"]()["fascia"]
    digest = tools["sha"]
    source = digest(src)
    tools["device"](args.cpu)
    scene.camera = scene.objects[recipe["name"]]
    lamps = setup(scene)
    width, height = (888, 451) if args.quick else recipe["pixels"]
    cycles = scene.cycles
    cycles.use_denoising = True
    cycles.samples = 16 if args.quick else recipe["spp"]
    cycles.adaptive_min_samples = 4 if args.quick else 24
    cycles.adaptive_threshold = 0.052 if args.quick else 0.006
    render = scene.render
    render.resolution_x, render.resolution_y, render.resolution_percentage = width, height, 100
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGB"
    render.image_settings.color_depth = "16"
    job = dict(
        sha256_source=source, renderer_sha256=digest(Path(__file__)), helper=digest(CAMERAS),
        plan=digest(CAMERAS.with_name("views.json")), role="closed_fascia",
        camera=scene.camera.name, lens=scene.camera.data.lens, frame=scene.frame_current,
        manual={k: 0 for k in ("FL", "FR", "RL", "RR")}, depth=16, pixels=[width, height],
        samples_limit=cycles.samples, threshold=cycles.adaptive_threshold, device=cycles.device,
        color=scene.view_settings.view_transform, look=scene.view_settings.look,
        exposure=scene.view_settings.exposure, lights=lamps, quick=args.quick,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    move = runpy.run_path(str(HERE.parent / "heritage_workshop.py"))["transfer"]
    with tempfile.TemporaryDirectory(dir=args.output.parent) as folder:
        png = Path(folder) / "closed_fascia.png"
        render.filepath = str(png)
        start = time.monotonic()
        if bpy.ops.render.render(write_still=True, scene=scene.name) != {"FINISHED"}:
            raise RuntimeError("Incomplete photograph")
        with png.open("rb") as stream:
            header = stream.read(26)
            stream.seek(-12, 2)
            if (header[:8] != b"\x89PNG\r\n\x1a\n"
                    or struct.unpack(">IIBB", header[16:]) != (width, height, 16, 2)
                    or stream.read() != b"\0\0\0\0IEND\xaeB\x60\x82"):
                raise ValueError("Incomplete RGB16 output")
        if source != digest(src):
            raise RuntimeError("Input changed")
        report = dict(job=job, engine=bpy.app.version_string, png_sha256=digest(png),
                      bytes=png.stat().st_size, seconds=round(time.monotonic() - start, 2))
        record = png.with_suffix(".json")
        record.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        args.output.mkdir()
        for artifact in (png, record):
            move(artifact, args.output / artifact.name)
        print("DONE", report["png_sha256"], width, height, flush=True)


if __name__ == "__main__":
    main()
