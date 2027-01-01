"""Build the editable Heritage outdoor study from the distributed Parade car.

No extra packages are needed for this launcher. Use quality_graph.py and
parade_workshop.py separately for source-bound and component inspections.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
PARTS = HERE / "heritage"
STUDIES = HERE.parent / "studies"
INPUT = STUDIES / "phantom-parade" / "Phantom_Parade.blend"
PARK = STUDIES / "phantom-heritage" / "Park.blend"
PEARL = PARK.with_name("Pearl.blend")
PEARL_HASH = "1722c9356d8504aa1e8036d1704dbfc065bcfac15a7ffca26c7c260708114d8e"
PARK_HASH = "2ef8dc840aff1dc60784f879087a60ff9018449dd4bc9874d7b79abef326b60c"
SOURCES = {
    "8cfd5ccba92f5179d903d5e0cb7fe7a6e8c1b7093be370faccd62a0f0152a3cd": "park",
    "cf698952546713190190be0c721b1772ae846ff9c5a443014f3aa5b4ca561661": "daylight",
}
RECIPE = "bdba5c748392c4d6322c0e50b3e00e0f1aae8d8ecf370240a2ce5e9f854385dc"


def digest(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"没有找到常规文件 {path.name}")
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(2**20), b""):
            h.update(chunk)
    return h.hexdigest()


def transfer(src, dst):
    """Install a completed file exclusively, including on volumes without hard links."""
    try:
        os.link(src, dst)
    except FileExistsError:
        raise
    except OSError:
        # The exclusive open also protects against a file created after the check.
        with src.open("rb") as stream, dst.open("xb") as out:
            shutil.copyfileobj(stream, out, length=1024 * 1024)
        if digest(src) != digest(dst):
            raise RuntimeError("复制后的文件不完整 " + dst.name)


def validate_recipe():
    recipe = PARTS / "recipe.json"
    if digest(recipe) != RECIPE:
        raise ValueError("室外布光清单已变化")
    files = json.loads(recipe.read_text(encoding="utf-8"))["files"]
    if set(files) != {
        "build.py",
        "park.py",
        "daylight.py",
        "settings.json",
        "audit.py",
        "views.json",
        "details.py",
    }:
        raise ValueError("布光所需工序不完整")
    for name, wanted in files.items():
        if digest(PARTS / name) != wanted:
            raise ValueError(f"工序与发布版不同 {name}")
    return files


def fullres_tools():
    extension = PARTS / "fullres.py"
    if digest(extension) != "ef806c825ce9a1da02a5457a074f6105c04dc31157fcf3026ea99cf038b0008b":
        raise ValueError("高清环境工序与发布版不同")
    return runpy.run_path(str(extension))


def plan(model, folder, textures=None, download=False):
    original = digest(model)
    if original not in SOURCES:
        raise ValueError("仅支持经核验的 Parade 原件或其公开摄影棚副本")
    if folder.is_symlink() or folder.exists():
        raise FileExistsError("输出请使用新目录，已有内容保持不变")
    files = validate_recipe()
    stage = SOURCES[original]
    if stage == "park" and digest(PARK) != PARK_HASH:
        raise ValueError("外景库与发布版不同")
    if stage == "park" and digest(PEARL) != PEARL_HASH:
        raise ValueError("反射环境中的背景车与发布版不同")
    result = dict(
        stage=stage,
        neighbour_sha256=PEARL_HASH if stage == "park" else None,
        frame=1,
        active_camera="D1",
        pixels=[4810, 2743],
        input_sha256=original,
        files=files,
        park_sha256=PARK_HASH if stage == "park" else None,
    )
    if download or textures is not None:
        if stage != "park" or (download and textures is not None):
            raise ValueError("请对仓库的摄影棚原件选择一种高清贴图来源。")
        result["environment"] = fullres_tools()["manifest"](textures)
    return result


def build(model, folder, request, executable, textures=None, download=False):
    binary = shutil.which(executable)
    if not binary:
        raise ValueError("找不到 Blender。用 --blender 传入 Blender 可执行文件路径。")
    folder.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent, prefix=".heritage-") as work:
        temp = Path(work)
        car = temp / "Phantom_VIII.blend"
        high_res = "environment" in request
        stage = temp / "park.blend" if high_res else car
        assets = textures
        if download:
            assets = temp / "assets"
            fullres_tools()["fetch"](assets)

        def offline(source, script, *args):
            command = [
                binary, "-b", "--factory-startup", "--offline-mode", "-Y", "-t", "4",
                str(source), "--python-exit-code", "1", "-P", str(PARTS / script), "--",
                *map(str, args),
            ]
            run = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=1200)
            if run.returncode:
                end = (run.stdout + run.stderr).decode("utf-8", errors="replace").splitlines()[-10:]
                raise RuntimeError(f"{script} 未完成。" + " / ".join(end))

        offline(model, "build.py", stage)
        if high_res:
            offline(stage, "fullres.py", digest(stage), assets, car)
        checked = temp / "lighting.json"
        offline(car, "fullres.py" if high_res else "audit.py", checked)
        audit = json.loads(checked.read_text(encoding="utf-8"))
        if (
            audit["model_sha256"] != digest(car)
            or audit["settings_sha256"] != request["files"]["settings.json"]
        ):
            raise RuntimeError("照明报告与重开的模型或参数不匹配")
        if audit.get("neighbour", {}).get("materials") != 77:
            raise RuntimeError("未核实邻车的有效材质")
        if high_res and audit.get("full_resolution") != request["environment"]["files"]:
            raise RuntimeError("重开后高清贴图与所选文件不一致")
        if request != plan(model, folder, textures, download):
            raise RuntimeError("源文件或配方在组装期间发生变化")
        result = dict(
            request,
            output=car.name,
            sha256=digest(car),
            bytes=car.stat().st_size,
            lighting=digest(checked),
        )
        receipt = temp / "assembly.json"
        with receipt.open("x", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        folder.mkdir()
        # Everything was validated on this volume. A failed link never
        # replaces an existing file. Keep the native file portable on FAT too.
        for src in (car, checked, receipt):
            dst = folder / src.name
            transfer(src, dst)
        if (
            digest(folder / car.name) != result["sha256"]
            or digest(folder / checked.name) != result["lighting"]
            or json.loads((folder / receipt.name).read_text(encoding="utf-8")) != result
        ):
            raise RuntimeError("输出摘要与组装副本不符")
        return result


def main():
    cli = argparse.ArgumentParser(description="在独立目录重建幻影，保留源文件。", allow_abbrev=False)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true", help="核对模型和配方，仅读取")
    mode.add_argument("--build", action="store_true", help="后台调用 Blender 组装")
    high = cli.add_mutually_exclusive_group()
    high.add_argument("--textures", type=Path, help="离线使用两张 8K HDR 和 4K 草地颜色图所在的目录")
    high.add_argument("--download", action="store_true", help="仅 --build 时从 Poly Haven 下载三份 CC0 贴图，约 229 MB")
    cli.add_argument("--blender", default="blender")
    cli.add_argument("--model", type=Path, default=INPUT)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--json", action="store_true")
    args = cli.parse_args()
    try:
        source, dst = args.model.absolute(), args.out.absolute()
        textures = args.textures.absolute() if args.textures else None
        data = plan(source, dst, textures, args.download)
        if args.build:
            data = build(source, dst, data, args.blender, textures, args.download)
    except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif args.plan:
        print("配方与原件匹配。", data["stage"], "· D1 · 4810 × 2743")
        if "environment" in data:
            print("高清选项", data["environment"]["mode"], "·", data["environment"]["bytes"], "字节，预检不联网")
    else:
        print("已生成", dst / data["output"], "·", data["sha256"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
