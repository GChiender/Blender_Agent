"""Build an editable car in a separate, self-contained Blender file."""
import hashlib
import json
import math
from pathlib import Path
import runpy
import sys
import tempfile

import bpy

DIR = Path(__file__).resolve().parent
PARK = DIR.parents[1] / "studies" / "phantom-heritage" / "Park.blend"
PARADE = {
    "cf698952546713190190be0c721b1772ae846ff9c5a443014f3aa5b4ca561661": "daylight",
    "8cfd5ccba92f5179d903d5e0cb7fe7a6e8c1b7093be370faccd62a0f0152a3cd": "park",
}


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(2**20), b""):
            h.update(block)
    return h.hexdigest()


def verify(scene):
    r = scene.render
    cameras = sum(o.type == "CAMERA" for o in scene.objects)
    if (
        scene.frame_start != 1 or scene.frame_end != 192 or scene.frame_current != 1
        or not scene.camera.name.startswith("D1 ") or cameras != 26
        or r.fps != 24 or r.fps_base != 1 or r.engine != "CYCLES"
        or (r.resolution_x, r.resolution_y, r.resolution_percentage) != (4810,2743,100)
        or not math.isclose(scene.view_settings.exposure, 0.418, abs_tol=1e-6)
        or scene.view_settings.view_transform != "Standard"
        or scene.cycles.seed != 43 or scene.cycles.use_animated_seed
        or r.use_border or r.use_sequencer or scene.use_nodes or r.film_transparent
        or any(scene.objects["Coach doors | Controls"][code] for code in ("FL","FR","RL","RR"))
        or bpy.data.libraries or bpy.utils.blend_paths(absolute=True, packed=False)
    ):
        raise ValueError("Expected a self-contained parked D1 scene with no crop or compositor")


def main(out):
    source = Path(bpy.data.filepath)
    if not bpy.app.background or not source.is_file() or source.is_symlink():
        raise ValueError("Run on the original Parade file in background mode")
    identity = sha(source)
    stage = PARADE.get(identity)
    if not stage or out.exists() or out.is_symlink() or out.suffix.lower() != ".blend":
        raise ValueError("Expected a verified Parade source and a new .blend path")
    scene = bpy.context.scene
    if stage == "park":
        scene = runpy.run_path(str(DIR / "park.py"))["install"](PARK)
    verify(scene)
    pose = json.loads((DIR / "settings.json").read_text(encoding="utf-8"))
    runpy.run_path(str(DIR / "daylight.py"))["prepare"]()(pose)
    verify(scene)
    scene.render.filepath = "//stills/Heritage-"
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        result = Path(tmp) / out.name
        saved = bpy.ops.wm.save_as_mainfile(filepath=str(result), compress=True, relative_remap=False, copy=True)
        if saved != {"FINISHED"} or not result.is_file() or sha(source) != identity:
            raise RuntimeError("Input changed or save was interrupted")
        transfer = runpy.run_path(str(DIR.parent / "heritage_workshop.py"))["transfer"]
        transfer(result, out)
    print("SAVED", stage, sha(out), out.stat().st_size, flush=True)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--")+1:]
    if len(args) != 1:
        raise ValueError("Supply a new output file")
    main(Path(args[0]).absolute())
