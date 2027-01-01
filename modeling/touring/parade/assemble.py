"""Apply one ordered set of edits to the pinned, single-owner input in memory.

The uncompressed studio derivative can be recompressed with zstd after its
payload and packed lighting have been audited. Never overwrite a model.
"""

from pathlib import Path
import sys, runpy, tempfile, os, hashlib, json
import bpy

HERE = Path(__file__).resolve().parent
ORIGINAL = {
    "6c93ca21dbe25b991b42ccc8f6b583582ad0d89d385439eb0dc69df1cd507413": "daylight",
    "ee376e8b0b7c33220176bc36c4027db2f0525e5fb4cb2917011e80032f586296": "studio",
}


def digest(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for a in iter(lambda: f.read(2**20), b""):
            h.update(a)
    return h.hexdigest()


def plan(name):
    return json.loads((HERE / (name + ".json")).read_text(encoding="utf-8"))


def verify(scene):
    if (
        scene.frame_current != 1
        or scene.frame_start != 1
        or scene.frame_end != 192
        or scene.render.fps != 24
        or scene.render.resolution_percentage != 100
        or scene.render.use_border
        or scene.render.use_sequencer
        or scene.use_nodes
        or scene.render.film_transparent
        or not scene.camera.name.startswith("D1 ")
        or any(scene.objects["Coach doors | Controls"][k] != 0 for k in ("FL", "FR", "RL", "RR"))
        or bpy.data.libraries
        or bpy.utils.blend_paths(absolute=True, packed=False)
    ):
        raise ValueError("Unexpected time, camera, door settings or external files")


def guide(poses):
    note = bpy.data.texts["START HERE  |  幻影操作说明"]
    prefix = [
        "PARADE   /   左舵标轴幻影   •   2022 改款",
        "D1 为定点实拍对照。D6 巡游 1–192 帧，先将四扇门手动值清零。",
        "新增 P 机位。通过场景属性切换摄影机，手动值的顺序为 FL、FR、RL、RR。",
        "P1、P9 的乘员摄影布光开启 52 集合，同时关闭 46 集合，拍完需恢复。默认外景使用 46，关闭 52。",
        "T10 已按声网新位置移动。T 系列的其他机位沿用原设置。",
        "",
    ]
    for v in poses.values():
        if v["name"].startswith("P"):
            width, height = v["pixels"]
            prefix.append(f"{v['name']}  ·  {width} × {height}  ·  EV {v['ev']}  ·  {v['manual']}")
    prefix += [
        "",
        "座椅、内饰及遮挡位置按公开照片推定。只有外部主图参与轮区读数比较。",
        "",
        note.as_string(),
    ]
    note.from_string("\n".join(prefix))
    note.cursor_set(0)


def apply(stage):
    scene = bpy.context.scene
    verify(scene)
    for name in ("seats", "console", "driver", "display", "doors"):
        runpy.run_path(str(HERE / (name + ".py")), run_name="__main__")
        bpy.context.view_layer.update()
        print("FITTED", name, flush=True)
    runpy.run_path(str(HERE / "wheel.py"))["setup"]()(plan("finish"))
    views = plan("views")
    runpy.run_path(str(HERE / "cameras.py"))["install"](views)
    runpy.run_path(str(HERE / "lighting.py"))["install"]()
    if stage == "studio":
        scene.name = "Parade   /   Phantom VIII • Studio"
        if len(bpy.data.scenes) != 1 or bpy.data.texts:
            raise ValueError("Unexpected studio payload")
        # A shorter relative path should not retain any original folder bytes.
        for screen in bpy.data.screens:
            for area in screen.areas:
                for space in area.spaces:
                    if space.type == "FILE_BROWSER" and space.params:
                        space.params.directory = b"/" * 220
                        space.params.directory = b"//"
        scene.render.filepath = "//stills/Parade-"
    else:
        guide(views)
    scene.frame_set(1)
    bpy.context.view_layer.update()
    verify(scene)


def main(out, plain):
    if (
        not bpy.app.background
        or out.exists()
        or out.is_symlink()
        or out.suffix != ".blend"
        or not out.parent.is_dir()
        or not __debug__
    ):
        raise ValueError("Use a new .blend path in background mode")
    input_file = Path(bpy.data.filepath)
    if input_file.is_symlink() or not input_file.is_file():
        raise ValueError("Missing input")
    identity = digest(input_file)
    if identity not in ORIGINAL:
        raise ValueError("Input is not the pinned Touring model")
    stage = ORIGINAL[identity]
    if plain and stage != "studio":
        raise ValueError("Plain output only used for the studio derivative")
    apply(stage)
    with tempfile.TemporaryDirectory(prefix="build-", dir=out.parent) as tmp:
        target = Path(tmp) / out.name
        state = bpy.ops.wm.save_as_mainfile(
            filepath=str(target), compress=not plain, relative_remap=False, copy=True
        )
        if "FINISHED" not in state or not target.is_file() or digest(input_file) != identity:
            raise RuntimeError("Input changed or derivative was not saved")
        os.link(target, out)
    print("SAVED", stage, out.name, out.stat().st_size, flush=True)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :]
    if len(args) != 1 and not (len(args) == 2 and args[1] == "--plain"):
        raise ValueError("Expected destination and optional --plain")
    main(Path(args[0]).absolute(), len(args) == 2)
