"""Supplemental close-ups. Create temporary cameras from a pose table, never overwrite the car."""

from pathlib import Path
import argparse
import json
import runpy
import struct
import sys
import tempfile
import time

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
BOOK = HERE / "views.json"
SET = json.loads(BOOK.read_text(encoding="utf-8"))
CAMERAS = HERE.parent / "touring" / "parade" / "stills.py"
RENDER = runpy.run_path(str(CAMERAS))
sha = RENDER["sha"]


def expose(here, key, cam, quick):
    pose = SET[key]
    scene = bpy.context.scene
    scene.camera = cam
    label = pose["name"]
    cam.name = cam.data.name = label
    cam.location = pose["eye"]
    ray = Vector(pose["aim"]) - cam.location
    cam.rotation_euler = ray.to_track_quat("-Z", "Y").to_euler()
    lens = cam.data
    lens.lens = pose["lens"]
    lens.dof.focus_distance = pose["focus"]
    lens.dof.use_dof = True
    lens.dof.aperture_fstop = pose["f_stop"]
    lens.dof.aperture_blades = 9
    lens.clip_start = 0.005
    lens.clip_end = 200
    lens.sensor_width = 36
    lens.sensor_fit = "HORIZONTAL"
    scene.view_settings.exposure = pose["ev"]
    scene.cycles.use_denoising = True
    scene.cycles.samples = 36 if quick else pose["spp"]
    scene.cycles.adaptive_min_samples = 8 if quick else 24
    scene.cycles.adaptive_threshold = 0.018 if quick else 0.006
    w, h = pose["pixels"]
    if quick:
        w, h = 1200, round(h * 1200 / w)
    r = scene.render
    r.resolution_percentage = 100
    r.resolution_x, r.resolution_y = w, h
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    hit, point, _, _, first, _ = scene.ray_cast(graph, cam.location, ray.normalized(), distance=14.0)
    if not hit or first.name.endswith("low muslin") or first.hide_render or cam.name != label:
        raise ValueError("Check first hit and camera name " + label)
    job = dict(
        sha256_source=sha(Path(bpy.data.filepath)),
        renderer_sha256=sha(Path(__file__)),
        camera_plan=sha(BOOK),
        device_helper=sha(CAMERAS),
        camera=cam.name,
        role=key,
        first=first.name,
        depth_m=round((point - cam.location).length, 5),
        exposure=pose["ev"],
        pixels=[w, h],
        frame=1,
        depth=16,
        scene=scene.name,
        lens=lens.lens,
        focus=lens.dof.focus_distance,
        f_stop=lens.dof.aperture_fstop,
        manual=dict.fromkeys(("FL", "FR", "RL", "RR"), 0.0),
        dof=lens.dof.use_dof,
        device=scene.cycles.device,
        samples_limit=scene.cycles.samples,
        threshold=scene.cycles.adaptive_threshold,
        quick=quick,
    )
    image = here / (pose["title"] + ".png")
    note = image.with_suffix(".json")
    if image.exists() or note.exists() or image.is_symlink() or note.is_symlink():
        if image.is_file() and note.is_file() and not image.is_symlink() and not note.is_symlink():
            old = json.loads(note.read_text(encoding="utf-8"))
            if (
                old.get("job") == job
                and old.get("engine") == bpy.app.version_string
                and old.get("png_sha256") == sha(image)
            ):
                print("REUSE", label, flush=True)
                return
        raise FileExistsError("A different or incomplete capture exists")
    with tempfile.TemporaryDirectory(dir=here) as directory:
        dst = Path(directory) / image.name
        r.filepath = str(dst)
        start = time.monotonic()
        print("BEGIN", label, first.name, flush=True)
        if bpy.ops.render.render(write_still=True) != {"FINISHED"}:
            raise RuntimeError("Render interrupted")
        with dst.open("rb") as handle:
            header = handle.read(26)
            handle.seek(-12, 2)
            if (
                header[:8] != b"\x89PNG\r\n\x1a\n"
                or struct.unpack(">IIBB", header[16:]) != (w, h, 16, 2)
                or handle.read() != b"\x00\x00\x00\x00IEND\xaeB\x60\x82"
            ):
                raise RuntimeError("Not a complete RGB16 render")
        if sha(Path(bpy.data.filepath)) != job["sha256_source"]:
            raise RuntimeError("Model changed during capture")
        meta = dict(
            job=job,
            engine=bpy.app.version_string,
            png_sha256=sha(dst),
            seconds=round(time.monotonic() - start, 2),
            bytes=dst.stat().st_size,
        )
        record = Path(directory) / note.name
        record.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        transfer = runpy.run_path(str(HERE.parent / "heritage_workshop.py"))["transfer"]
        transfer(dst, image)
        transfer(record, note)
    print("DONE", key, meta["seconds"], flush=True)


def main():
    cli = argparse.ArgumentParser(allow_abbrev=False)
    cli.add_argument("out", type=Path)
    cli.add_argument("shots", nargs="+", choices=tuple(SET))
    cli.add_argument("--quick", action="store_true")
    cli.add_argument("--cpu", action="store_true")
    options = cli.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    s = bpy.context.scene
    r = s.render
    if (
        not bpy.app.background
        or bpy.data.libraries
        or not s.name.endswith("草坪日光")
        or not s.camera.name.startswith("D1 ")
        or s.frame_current != 1
        or s.use_nodes
        or r.use_sequencer
        or r.use_border
        or r.film_transparent
        or r.engine != "CYCLES"
        or r.image_settings.color_depth != "16"
        or r.image_settings.color_mode != "RGB"
        or r.image_settings.file_format != "PNG"
        or any(s.objects["Coach doors | Controls"][k] for k in ("FL", "FR", "RL", "RR"))
    ):
        raise ValueError("Open a saved Heritage scene at the parked D1 pose")
    if options.out.is_symlink():
        raise ValueError("Use a real output directory")
    options.out.mkdir(exist_ok=True, parents=True)
    RENDER["device"](options.cpu)
    cam = bpy.data.objects.new("Close study", bpy.data.cameras.new("Close study"))
    s.collection.objects.link(cam)
    for key in dict.fromkeys(options.shots):
        expose(options.out, key, cam, options.quick)


if __name__ == "__main__":
    main()
