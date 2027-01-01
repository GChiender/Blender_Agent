"""Touring derivative for the local, pinned Contour file. Run via touring_workshop."""

from pathlib import Path
import hashlib
import json
import math
import os
import runpy
import sys
import tempfile
import bpy

ROOT = Path(__file__).resolve().parent
SOURCE = "33018ebc1f80bc353354185b7d8665cb14db77e5c192271a1938b4e8aaa7a2e6"


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def verify(scene):
    props = scene.objects["Coach doors | Controls"]
    if (
        scene.frame_current != 1
        or not scene.camera.name.startswith("D1 ")
        or not scene.name.endswith("草坪日光")
        or any(props[n] for n in ("FL", "FR", "RL", "RR"))
        or scene.frame_start != 1
        or scene.frame_end != 192
        or scene.render.fps != 24
        or not math.isclose(scene.view_settings.exposure, 0.418, abs_tol=1.0e-6)
        or scene.use_nodes
        or scene.render.use_sequencer
        or scene.render.film_transparent
        or bpy.utils.blend_paths(absolute=True, packed=False)
        or bpy.data.libraries
    ):
        raise ValueError("Unexpected light stage, controls, timeline or external assets")


def guide(views):
    t = bpy.data.texts["START HERE  |  幻影操作说明"]
    old = (
        t.as_string()
        .replace("曝光 0.356", "曝光 0.418")
        .replace("日景使用上述 D1 至 D7", "日景另有 D1 至 D7 和 T8 至 T16")
    )
    lines = [
        "TOURING   /   轮胎与座舱   •   近景",
        "用场景属性切换相机，在第 1 帧设置车门、分辨率与曝光。近景使用真实景深。",
        "左侧打开时将 FL 设为 65、RL 设为 68。FR、RR 保持 0。闭合时四项都设为 0。",
        "",
    ]
    for v in views.values():
        state = "开左门" if v["door_open"] else "关门"
        w, h = v["pixels"]
        lines.append(f"{v['name']}   ·   {state}   ·   {w} × {h}   ·   EV {v['ev']}")
    lines += [
        "",
        "复看动画使用 D6，四门手动值归零，曝光 0.418。",
        "雨臂按静止位置建模。座舱颜色、轮胎变形和可见标识依据资料推定。",
        "",
        old,
    ]
    t.from_string("\n".join(lines))
    t.cursor_set(0)


def main(dest):
    src = Path(bpy.data.filepath)
    if (
        dest.suffix != ".blend"
        or dest.exists()
        or dest.is_symlink()
        or not dest.parent.is_dir()
        or not src.is_file()
        or src.is_symlink()
        or hashlib.sha256(src.read_bytes()).hexdigest() != SOURCE
    ):
        raise ValueError("Use a new output path and the original, measured Contour model")
    s = bpy.context.scene
    verify(s)
    for part in ("lens", "rubber", "salon", "cockpit", "wiper"):
        runpy.run_path(str(ROOT / (part + ".py")), run_name="__main__")
    light = read("light.json")
    views = read("views.json")
    for part, params in (("rims", light), ("daylight", light)):
        runpy.run_path(str(ROOT / (part + ".py")))["install"](params)
    runpy.run_path(str(ROOT / "mounts.py"), run_name="__main__")
    runpy.run_path(str(ROOT / "cameras.py"))["install"](views)
    guide(views)
    verify(s)
    # Same volume and an exclusive destination, even if another process raced us.
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".assembly-") as staging:
        file = Path(staging) / dest.name
        result = bpy.ops.wm.save_as_mainfile(
            filepath=str(file), compress=True, relative_remap=False, copy=True
        )
        if "FINISHED" not in result or not file.is_file():
            raise RuntimeError("Blender could not save the derivative")
        os.link(file, dest)


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--") + 1]).absolute())
