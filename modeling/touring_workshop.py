"""Measure an editable Touring car, or replay the fixed Contour-to-Touring workshop."""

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

try:
    from typing_extensions import TypedDict
    from langgraph.graph import END, START, StateGraph
except ModuleNotFoundError as exc:
    if exc.name not in ("typing_extensions", "langgraph"):
        raise
    raise SystemExit(
        "本脚本需要 LangGraph 和 typing_extensions。离线复算图片读数请运行 studies/phantom-touring/review.py。"
    ) from exc

HERE = Path(__file__).resolve().parent
PARTS = HERE / "touring" / "phantom"
DISPLAY = HERE.parent / "studies" / "phantom-touring" / "Phantom_Studio.blend"
QUALITY = runpy.run_path(str(HERE / "quality_graph.py"))
SOURCE = "33018ebc1f80bc353354185b7d8665cb14db77e5c192271a1938b4e8aaa7a2e6"
PROFILE = "023b2996185d46dbbb270b2d0047403de88045029601b4cd8de54c2a1dddbd28"
OLD_READINGS = "c35ad5d15c1e38fc98997f0520a885bfd98c0f88e751f5b530951c24e7b1c517"
MANIFEST = "9109b1a1ba87f1eb5c6ac22f4f43ab945c8e62759e0c3e5a4ed6b18103385676"
SUBJECTS = "6ad1874d5167206939f76fd981158d9b3b01e57f0e7a15b3147bc1d99d8fda4a"
STEPS = ("lens", "rubber", "salon", "cockpit", "wiper", "rims", "daylight", "mounts", "cameras")
SCRIPTS = (*STEPS, "measure", "assemble")


def compact(data):
    return json.dumps(
        data, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False
    ).encode()


def save(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)


def checked(path, expected):
    if path.is_symlink() or not path.is_file() or QUALITY["digest"](path) != expected:
        raise ValueError(f"文件与记录不一致，已保留原件。{path}")
    return path


def manifest():
    plan = QUALITY["read_json"](checked(PARTS / "recipe.json", MANIFEST))
    names = {s + ".py" for s in SCRIPTS} | {"light.json", "views.json", "cabin_probes.json"}
    if names != plan["files"].keys():
        raise ValueError("工序版本不完整。")
    for name in names:
        checked(PARTS / name, plan["files"][name])
    index = QUALITY["read_json"](checked(PARTS / "subjects.json", SUBJECTS))
    checked(PARTS / "detail_audit.py", index["reader"])
    return dict(plan, subjects=index)


def profile(folder):
    """Extend existing supply-air and upholstery stations, without moving a reference ray."""
    base = QUALITY["read_json"](PARTS / "phantom_contour.json")
    ducts = QUALITY["read_json"](PARTS / "phantom_vents.json")
    if base["perforated_inserts"] != ducts["perforated_inserts"]:
        raise ValueError("格网与测站不匹配。")
    base["bore_probes"] = ducts["bore_probes"]
    interior = QUALITY["read_json"](PARTS / "cabin_probes.json")
    for k in ("contact_pairs", "perforated_inserts", "bore_probes"):
        if base[k].keys() & interior[k].keys():
            raise ValueError("观测配置重复。")
        base[k].update(interior[k])
    base["stitch_curves"].extend(interior["stitch_curves"])
    target = folder / "profile.json"
    with target.open("xb") as f:
        f.write(json.dumps(base, ensure_ascii=False, separators=(",", ":")).encode())
    return checked(target, PROFILE)


def run_blender(model, script, folder, destination):
    cmd = [
        shutil.which("blender") or "blender",
        "-b",
        "--factory-startup",
        "--offline-mode",
        "-Y",
        "-t",
        "5",
        str(model),
        "--python-exit-code",
        "1",
        "-P",
        str(PARTS / (script + ".py")),
        "--",
        str(destination),
    ]
    with (folder / (script + ".log")).open("xb") as log:
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
            stdout=log,
            timeout=900,
            env=dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1"),
        )
    if proc.returncode or not destination.is_file() or destination.is_symlink():
        raise ValueError(f"Blender 未完成 {script}，保留检查目录。")


def inspect(model, folder, *, detailed=False):
    case = QUALITY["inspect_model"](model, profile(folder), folder / "inspection")
    data = QUALITY["load_case"](case)
    result = QUALITY["graph"].invoke(data)
    save(folder / "geometry.json", result)
    measured = folder / "parts.json"
    run_blender(model, "detail_audit" if detailed else "measure", folder, measured)
    checked(model, result["source"])
    return result, QUALITY["read_json"](measured)


def signed(readings):
    return hashlib.sha256(compact(readings)).hexdigest()


def car_signature(parts):
    return {name: signed(item) for name, item in parts.items()}


class Trial(TypedDict, total=False):
    model: str
    folder: str
    build: bool
    before: dict
    stages: list[str]
    candidate: str
    after: dict
    changed: list[str]
    recheck: list[dict]


def diagnose(state):
    src = checked(Path(state["model"]), SOURCE)
    folder = Path(state["folder"]) / "predecessor"
    folder.mkdir()
    result, parts = inspect(src, folder)
    if (
        result["source"] != SOURCE
        or result["decision"] != "repair"
        or set(result["failed"]) != {"seat_contact", "vent_fit"}
        or signed(result["findings"]) != OLD_READINGS
        or car_signature(parts) != manifest()["predecessor"]
    ):
        raise ValueError("旧件的座椅、声网或轮件与工序输入不同，停止自动修改。")
    return {"stages": ["diagnose"], "before": result["failed"]}


def assemble(state):
    folder = Path(state["folder"])
    src = checked(Path(state["model"]), SOURCE)
    candidate = folder / "Phantom_VIII.blend"
    manifest()
    run_blender(src, "assemble", folder, candidate)
    checked(src, SOURCE)
    return {"candidate": str(candidate), "stages": [*state["stages"], *STEPS]}


def measure(state):
    plan = manifest()
    src = Path(state.get("candidate", state["model"]))
    result, parts = inspect(src, Path(state["folder"]), detailed=True)
    measured = result["findings"]
    fingerprints = car_signature(parts)
    changed = [k for k, v in plan["touring"].items() if fingerprints.get(k) != v]
    # Passing the same number of groups does not imply the same seams or
    # openings were measured. Bind the readings of every individual part.
    for group, target in plan["stations"].items():
        if signed(measured.get(group)) != target:
            changed.append(group)
    views = QUALITY["read_json"](PARTS / "views.json")
    if "cameras" not in changed and not set(v["name"] for v in views.values()).issubset(
        set(parts["cameras"])
    ):
        changed.append("cameras")
    if (
        result["failed"]
        or result["decision"] != "collect"
        or len(measured) != 10
        or set(result["missing"]) != result["rules"].keys() - measured.keys()
    ):
        changed.append("geometry")
    # Compare each measured surface and evaluated cabin piece to the
    # independently reopened sample. Retain removed and newly added pieces.
    targets = plan["subjects"]
    extra = QUALITY["read_json"](Path(state["folder"]) / "parts.evaluated.json")
    locations = {}
    for code in ("surface", "seat_contact", "vent_fit", "cabin"):
        if code == "cabin":
            actual = extra
        else:
            actual = {
                name: signed(item)
                for row in measured.get(code, [])
                for name, item in row["objects"].items()
            }
        ref = targets[code]
        names = sorted(name for name in actual.keys() | ref.keys() if actual.get(name) != ref.get(name))
        if code == "cabin":
            # A missing seam changes both its evaluated mesh and the number
            # of seated stitches. Keep the more specific location just once.
            named_contacts = set(locations.get("seat_contact", ()))
            names = [n for n in names if n not in named_contacts]
        if names:
            locations[code] = names
            if code not in changed:
                changed.append(code)
    after = dict(
        objects=locations,
        model_sha256=result["source"],
        measured=list(measured),
        failed=result["failed"],
        unverified=result["missing"],
        parts=fingerprints,
        graph=result["route"],
    )
    return {"after": after, "changed": changed, "stages": [*state.get("stages", []), "measure"]}


# A digest change narrows down where to look. It cannot decide that an edit
# is wrong, and it must never trigger destructive edits to an unknown car.
RECHECK = {
    "wipers": ("wiper",),
    "wheels": ("tyre", "turning", "key_seat"),
    "controls": ("caps", "controls", "spokes"),
    "lamps": ("lens",),
    "pile": ("lining",),
    "plate_genus": ("audio",),
    "cameras": ("optical_gate",),
    "hinge_degrees": ("establishing",),
    "vent_fit": ("grille", "audio"),
    "specular": ("lens", "shoulder"),
    "reflection_flow": ("shoulder",),
    "clearcoat": ("bonnet", "lower_skin"),
    "trim_fit": ("glass_lot", "front_side", "rear_side"),
    "livery": ("shoulder",),
    "portable": ("optical_gate",),
}


def affected_part(metric, name):
    """Route by actual instrument target. The label of a group is too broad."""
    if metric == "surface":
        if name.startswith(("Side glass", "Lacquer ", "Frame ", "Window return", "Weatherstrip")):
            return ("rear_side" if ("Quarter" in name or name.endswith(("RL", "RR"))) else "front_side",)
        if name.startswith("B post"):
            return ("front_side", "rear_side")
        if name.startswith(("Frit | Windscreen", "Rain optics")):
            return ("windscreen",)
        if name.startswith(("Head pillow", "Seat bolster", "Fluted hide", "Side wing", "Vertical flute")):
            return ("salon",)
        if name.startswith("Recessed light"):
            return ("lens",)
        if name.startswith("Bonnet"):
            return ("bonnet",)
        if name.startswith(("Arch |", "Bow wing", "Front wing")):
            return ("shoulder",)
        if name.startswith(("Floating blade", "Return of blade", "Upper shadow")):
            return ("lower_skin",)
        return ("surface",)
    if metric == "cabin":
        if name.startswith("Spoke |"):
            return ("spokes",)
        if name.startswith(
            (
                "Salon / Latch",
                "Salon / Belt",
                "Salon / Anchor",
                "Tongue",
                "Door latch",
                "Seat adjustment",
                "Rear adjustment",
            )
        ):
            return ("caps",)
        if name.startswith("Salon /"):
            return ("salon", "lining")
        return ("controls",)
    if metric == "vent_fit":
        return ("audio" if name.startswith("Perforated metal") else "grille",)
    return ("salon", "lining")


def examine(state):
    inventory = QUALITY["BOOK"]
    book = dict(inventory["fieldwork"])
    fallback = inventory["lessons"]["surface"]
    book["surface"] = {
        "check": fallback["inspect"],
        "repair": fallback["repair"],
        "views": ["main", "alternate"],
    }
    locations = state["after"].get("objects", {})
    by_location = {}

    def assign(detail, metric, part=None):
        target = by_location.setdefault(detail, dict(changed=set(), objects=set()))
        target["changed"].add(metric)
        if part:
            target["objects"].add(part)

    for metric in state["changed"]:
        names = locations.get(metric, [])
        if names:
            for name in names:
                for detail in affected_part(metric, name):
                    assign(detail, metric, name)
            continue
        if metric == "controls" and locations.get("cabin"):
            # The same mesh also appears in the higher resolution cabin pass.
            continue
        if metric == "surface":
            assign("surface", metric)
            continue
        for detail in RECHECK.get(
            metric, (k for k, v in inventory["fieldwork"].items() if v["rule"] == metric)
        ):
            assign(detail, metric)
    tasks = [
        dict(
            detail=k,
            changed=sorted(v["changed"]),
            objects=sorted(v["objects"]),
            check=book[k]["check"],
            repair=book[k]["repair"],
            views=book[k]["views"],
        )
        for k, v in by_location.items()
    ]
    return {"recheck": tasks, "stages": state["stages"] + ["examine"]}


def require_render(state):
    return {"recheck": [], "stages": state["stages"] + ["render_required"]}


def decision(state):
    return "examine" if state["changed"] else "render_required"


def flow():
    g = StateGraph(Trial)
    g.add_node("diagnose", diagnose)
    g.add_node("assemble", assemble)
    g.add_node("measure", measure)
    for step, handler in (("examine", examine), ("render_required", require_render)):
        g.add_node(step, handler)
        g.add_edge(step, END)
    g.add_conditional_edges(
        START, lambda s: "diagnose" if s["build"] else "measure", ["diagnose", "measure"]
    )
    g.add_edge("diagnose", "assemble")
    g.add_edge("assemble", "measure")
    g.add_conditional_edges("measure", decision, ["examine", "render_required"])
    return g.compile()


def run(model, folder, build=False):
    if model.is_symlink() or not model.is_file() or model.suffix.lower() != ".blend":
        raise ValueError("请指定实际的 .blend 文件。")
    if build:
        checked(model, SOURCE)
    manifest()
    folder.mkdir(parents=True, exist_ok=False)
    state = flow().invoke(dict(model=str(model.absolute()), folder=str(folder.absolute()), build=build))
    receipt = {key: state[key] for key in ("stages", "after", "changed", "recheck")}
    save(folder / "result.json", receipt)
    return receipt


def main():
    p = argparse.ArgumentParser(
        description="幻影专项装配与检查。默认只读检查展示副本。", allow_abbrev=False
    )
    p.add_argument("--model", type=Path, help="要检查的 .blend，重建时须为已验证的 Contour")
    p.add_argument("--out", type=Path, help="新建独立目录，保存读数和工序结果")
    p.add_argument("--build", action="store_true", help="仅从已核验的 Contour 派生，保留原件")
    a = p.parse_args()
    if a.build and (a.model is None or a.out is None):
        p.error("--build 需要 --model 与新的 --out 目录。")
    try:
        with tempfile.TemporaryDirectory(prefix="touring-") as tmp:
            result = run(a.model or DISPLAY, a.out or Path(tmp) / "run", a.build)
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        print("检查中断。", str(exc), file=sys.stderr)
        return 2
    print(" → ".join(result["stages"]))
    print("结构已测", "、".join(result["after"]["measured"]))
    if result["changed"]:
        print("与样车有差异，需复核", "、".join(result["changed"]))
        for target in result["recheck"]:
            if target["objects"]:
                print("关联对象", "、".join(target["objects"]))
            print("、".join(target["changed"]), "→", "、".join(target["views"]), target["check"])
        return 1
    print("专项几何与动作取样通过。实拍、材质观感与成片仍需独立核对。")
    if a.build:
        print(a.out / "Phantom_VIII.blend")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
