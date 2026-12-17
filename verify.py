"""Check a local run or a published example without starting Blender or ComfyUI."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from png_clean import clean_bytes

ROOT = Path(__file__).resolve().parent
FILES = ("source.png", "returned.png", "workflow.json", "preview.blend")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(content):
    return hashlib.sha256(content).hexdigest()


def verify(folder, public=False):
    require(not folder.is_symlink(), "输出目录不能是软链接")
    for name in (*FILES, "result.json"):
        path = folder / name
        require(path.is_file() and not path.is_symlink(), f"缺少普通文件 {name}")
    data = json.loads((folder / "result.json").read_bytes())
    require(data["status"] == "passed" and data["ai_inference"] is False, "流程状态不符")
    server, preview, comfy = data["server"], data["preview"], data["comfy"]
    require(server["device"] == "cpu" and all(server[k] is True for k in (
        "offline", "stopped", "port_released", "temporary_directory_removed",
        "custom_nodes_disabled", "partner_nodes_disabled", "port_owner_verified")), "本机服务状态不符")
    if not public:
        src = data["source"]
        require(src["sha256"] == digest(Path(src["path"]).read_bytes()) == src["after_sha256"],
                "源文件发生变化")
    else:
        require(data["source_unchanged"] is True and "source" not in data, "源文件记录不符")
    require(set(data["files"]) == set(FILES), "文件清单不符")
    for filename in FILES:
        content = (folder / filename).read_bytes()
        require(digest(content) == data["files"][filename], f"摘要不符 {filename}")
        if filename.endswith(".png"):
            require(clean_bytes(content) == content, f"图片含额外元数据 {filename}")
    require(comfy["status"] == "success" and
            comfy["uploaded_sha256"] == data["files"]["source.png"], "上传核验失败")
    require(preview["packed_sha256"] == data["files"]["returned.png"] == comfy["downloaded_sha256"],
            "内嵌图片摘要不符")
    require(preview["reopened_without_png"] and preview["image_editor"] and preview["scene_objects"] == 0,
            "独立预览回读失败")
    require(0 <= data["area_scale_max_error"] <= 1, "面积缩放误差过大")
    def size(name):
        return list(struct.unpack(">II", (folder / name).read_bytes()[16:24]))
    width, height = size("returned.png")
    require(size("source.png") == data["render"]["size"] == [2*width, 2*height]
            and preview["size"] == [width, height], "尺寸不符")
    expected = {
        "1": {"class_type": "LoadImage", "inputs": {"image": "source.png"}},
        "2": {"class_type": "ImageScale", "inputs": {"image": ["1", 0], "width": width,
              "height": height, "crop": "disabled", "upscale_method": "area"}},
        "3": {"class_type": "SaveImage", "inputs": {"images": ["2", 0], "filename_prefix": "preview"}}
    }
    require(json.loads((folder / "workflow.json").read_bytes()) == expected, "API 工作流不符")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--example", help="检查 examples 下的样例名，如 p30w")
    args = parser.parse_args()
    if args.example and (Path(args.example).name != args.example or args.example in {".", ".."}):
        parser.error("请输入样例名")
    folder = ROOT/"examples"/args.example if args.example else ROOT/"checks"
    report = verify(folder, public=bool(args.example))
    print("PASS", folder.name, report["render"]["size"], "→", report["preview"]["size"])
