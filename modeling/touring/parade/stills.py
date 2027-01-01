"""Render the saved Parade cameras offline. Choose the natural, open or diffused light setup per view."""

from pathlib import Path
import argparse
import hashlib
import json
import math
import os
import struct
import sys
import tempfile
import time
import bpy

HERE = Path(__file__).resolve().parent
SCENE = bpy.context.scene
SOFTBOXES = "51   •   Interior softboxes"
STUDIO = SCENE.name.startswith("Parade   /   Phantom VIII")
DOORS = ("FL", "FR", "RL", "RR")


def sha(file):
    h = hashlib.sha256()
    with file.open("rb") as stream:
        for block in iter(lambda: stream.read(2**20), b""):
            h.update(block)
    return h.hexdigest()


def device(cpu):
    scene = SCENE
    scene.cycles.device = "CPU"
    if not cpu:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        try:
            prefs.compute_device_type = "OPTIX"
            prefs.refresh_devices()
            for d in prefs.devices:
                d.use = d.type == "OPTIX"
            if any(d.use for d in prefs.devices):
                scene.cycles.device = "GPU"
        except (TypeError, RuntimeError):
            scene.cycles.device = "CPU"
    scene.cycles.denoising_use_gpu = scene.cycles.device == "GPU"


def plan():
    book = json.loads((HERE / "views.json").read_text(encoding="utf-8"))
    if STUDIO:
        # Interior fill is a second lighting setup, not a view-dependent shader.
        for v in book.values():
            v["ev"] = v["studio_ev"]
    for i, label, frame in (
        (1, "main", 1),
        (2, "alternate", 1),
        (3, "opened", 96),
        (4, "rear", 1),
        (5, "lamp", 1),
        (7, "seat", 1),
    ):
        (name,) = [
            c.name for c in SCENE.objects if c.type == "CAMERA" and c.name.startswith("D" + str(i) + " ")
        ]
        book[label] = dict(
            name=name,
            title=label,
            manual=[65, 0, 68, 0] if i == 7 else [0] * 4,
            set="open" if i == 7 else "exterior",
            frame=frame,
            pixels={1: [4810, 2743], 4: [2880, 1642], 5: [2880, 1642]}.get(i, [3200, 1825]),
            spp={1: 256, 2: 168, 4: 144, 7: 224}.get(i, 192),
            ev=(-0.12 if STUDIO else 0.757) if i == 7 else (0.42 if STUDIO else 0.418),
        )
    # Keep the original close-up for comparison. The taller version keeps
    # the raised horse and the shoulder inside the same frame.
    book["sidewall"] = dict(book["tread"], title="胎侧全标", pixels=[3024, 2268])
    return book


def expose(folder, role, view, quick, model):
    sc = SCENE
    frame = view.get("frame", 1)
    interior = view["set"] == "open"
    sitting = view["set"] == "diffusion"
    lamps = bpy.data.collections["52   •   Cabin sitting"]
    lamps.hide_viewport = lamps.hide_render = not sitting
    if not STUDIO:
        # Remove the exterior light cards for the separate passenger portrait.
        # Nothing is excluded only for the camera or only on one side of a ray.
        bpy.data.collections["46   •   Filtered sun   /   scrims"].hide_render = sitting
    if STUDIO:
        rig = bpy.data.collections[SOFTBOXES]
        rig.hide_viewport = rig.hide_render = not interior
    cam = sc.objects[view["name"]]
    sc.frame_set(frame)
    sc.camera = cam
    ctrl = sc.objects["Coach doors | Controls"]
    manual = dict(zip(DOORS, map(float, view["manual"]), strict=True))
    for k, v in manual.items():
        ctrl[k] = v
    ctrl.update_tag()
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    expected = (
        [-65, 65, 68, -68]
        if frame == 96
        else [sign * manual[door] for sign, door in zip((-1, 1, 1, -1), DOORS)]
    )
    for k, angle in zip(DOORS, expected):
        a = sc.objects["Hinge " + k].evaluated_get(graph).matrix_world.to_euler().z
        if not math.isclose(math.degrees(a), angle, abs_tol=0.001):
            raise ValueError("Unexpected door angle " + k)
    w, h = view["pixels"]
    if quick:
        h = round(1200 * h / w)
        w = 1200
    r = sc.render
    r.resolution_x = w
    r.resolution_y = h
    r.resolution_percentage = 100
    sc.view_settings.exposure = view["ev"]
    c = sc.cycles
    c.use_denoising = True
    c.samples = 52 if quick else view["spp"]
    c.adaptive_threshold = 0.018 if quick else 0.006
    c.adaptive_min_samples = 6 if quick else 24
    title = view["title"]
    image = folder / (title + ".png")
    note = image.with_suffix(".json")
    job = dict(
        role=role,
        frame=frame,
        manual=manual,
        exposure=view["ev"],
        camera=cam.name,
        pixels=[w, h],
        scene=sc.name,
        samples_limit=c.samples,
        threshold=c.adaptive_threshold,
        depth=16,
        lighting=view["set"],
        view_shift=[cam.data.shift_x, cam.data.shift_y],
        device=c.device,
        backend=(
            bpy.context.preferences.addons["cycles"].preferences.compute_device_type
            if c.device == "GPU"
            else "CPU"
        ),
        sha256_source=model,
        renderer_sha256=sha(Path(__file__)),
        camera_plan=sha(HERE / "views.json"),
        lens=cam.data.lens,
        focus=cam.data.dof.focus_distance,
        f_stop=cam.data.dof.aperture_fstop,
        dof=cam.data.dof.use_dof,
        quick=quick,
    )
    if image.exists() or note.exists() or note.is_symlink() or image.is_symlink():
        if not note.is_symlink() and not image.is_symlink() and note.is_file() and image.is_file():
            old = json.loads(note.read_text(encoding="utf-8"))
            if (
                old.get("engine") == bpy.app.version_string
                and job == old["job"]
                and old["png_sha256"] == sha(image)
            ):
                print("REUSE", title, flush=True)
                return
        raise FileExistsError("Choose a fresh output directory, preserving " + title)
    with tempfile.TemporaryDirectory(dir=folder) as d:
        tmp = Path(d) / "image.png"
        r.filepath = str(tmp)
        t = time.perf_counter()
        print("BEGIN", role, w, h, flush=True)
        if bpy.ops.render.render(write_still=True, scene=sc.name) != {"FINISHED"}:
            raise RuntimeError("Render cancelled")
        with tmp.open("rb") as f:
            header = f.read(26)
            f.seek(-12, 2)
            if (
                header[:8] != b"\x89PNG\r\n\x1a\n"
                or struct.unpack(">IIBB", header[16:]) != (w, h, 16, 2)
                or f.read() != b"\0\0\0\0IEND\xaeB\x60\x82"
            ):
                raise ValueError("Expected complete RGB16 PNG")
        info = dict(
            job=job,
            engine=bpy.app.version_string,
            seconds=round(time.perf_counter() - t, 2),
            bytes=tmp.stat().st_size,
            png_sha256=sha(tmp),
        )
        meta = Path(d) / "job.json"
        meta.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        os.link(tmp, image)
        os.link(meta, note)
        print("DONE", role, title, info["seconds"], flush=True)


def main():
    r = SCENE.render
    if (
        not bpy.app.background
        or "52   •   Cabin sitting" not in bpy.data.collections
        or not bpy.data.filepath
        or (not STUDIO and not SCENE.name.endswith("草坪日光"))
        or SCENE.use_nodes
        or r.use_sequencer
        or r.film_transparent
        or r.use_border
        or r.engine != "CYCLES"
        or bpy.utils.blend_paths(absolute=True, packed=False)
        or bpy.data.libraries
    ):
        raise ValueError("Open the packed Parade vehicle in background mode")
    book = plan()
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("folder", type=Path)
    parser.add_argument("roles", nargs="+", choices=list(book))
    parser.add_argument("--quick", action="store_true", help="1200 px camera proof")
    parser.add_argument("--cpu", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])
    out = args.folder.absolute()
    out.mkdir(parents=True, exist_ok=True)
    source = Path(bpy.data.filepath)
    stamp = sha(source)
    device(args.cpu)
    r.use_persistent_data = True
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.image_settings.color_depth = "16"
    print("START", bpy.app.version_string, SCENE.cycles.device, stamp, flush=True)
    for role in args.roles:
        expose(out, role, book[role], args.quick, stamp)
    if sha(source) != stamp:
        raise ValueError("Input changed during rendering")


if __name__ == "__main__":
    main()
