"""Assemble or inspect a Parade car, then ask for the missing views or review the altered parts.

Run with Blender 4.5.18 LTS on the PATH. A clean repository includes a
self-contained Touring studio input. The daylight predecessor stays local.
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

try:
    from typing_extensions import TypedDict
    from langgraph.graph import START, END, StateGraph
except ModuleNotFoundError as e:
    if e.name not in ("typing_extensions", "langgraph"):
        raise
    raise SystemExit(
        "装配图需要 LangGraph 和 typing_extensions。复算读数可用 studies/phantom-parade/review.py。"
    ) from e

ROOT = Path(__file__).resolve().parent
PARTS = ROOT / "touring" / "parade"
PROJECT = ROOT.parent / "studies"
PREVIOUS = runpy.run_path(str(ROOT / "touring_workshop.py"))
GRAPH = PREVIOUS["QUALITY"]
load = GRAPH["read_json"]
check = PREVIOUS["checked"]
signed = PREVIOUS["signed"]
INPUTS = {
    "6c93ca21dbe25b991b42ccc8f6b583582ad0d89d385439eb0dc69df1cd507413": "daylight",
    "ee376e8b0b7c33220176bc36c4027db2f0525e5fb4cb2917011e80032f586296": "studio",
}
SOURCE = PROJECT / "phantom-touring" / "Phantom_Studio.blend"
DISPLAY = PROJECT / "phantom-parade" / "Phantom_Parade.blend"
RECIPE = "4c2ad6c182952be6444c8eeaba23bd6e84266e6a42d88b0e300658da92e6d05d"
PROFILE = "60371f91d3f140136811d42dea539142c7c894e9710baf2522ef689b36d6c652"
STEPS = ("seats", "console", "driver", "display", "doors", "wheel", "cameras", "lighting")
SCRIPTS = (*STEPS, "assemble", "stations", "stills", "survey")


def manifest():
    PREVIOUS["manifest"]()
    data = load(check(PARTS / "recipe.json", RECIPE))
    names = {k + ".py" for k in SCRIPTS} | {"views.json", "finish.json", "targets.json"}
    if data["files"].keys() != names:
        raise ValueError("工序文件不完整")
    for name in names:
        check(PARTS / name, data["files"][name])
    return load(PARTS / "targets.json")


def profile(out):
    with tempfile.TemporaryDirectory() as temp:
        base = load(PREVIOUS["profile"](Path(temp)))
    plan = runpy.run_path(str(PARTS / "stations.py"))["coach_stations"](base)
    for code, i in zip(("FL", "RL", "FR", "RR"), (1, 11, 23, 33)):
        key = f"French piping.{i:03d}"
        if key in plan["contact_pairs"]:
            raise ValueError("腿托测站重复")
        plan["contact_pairs"][key] = "Thigh support " + code
    dst = out / "profile.json"
    with dst.open("xb") as f:
        f.write(json.dumps(plan, ensure_ascii=False, separators=(",", ":")).encode())
    return check(dst, PROFILE)


def blender(model, action, out, destination):
    manifest()
    exe = shutil.which("blender")
    if exe is None:
        raise ValueError("未找到 Blender。请把 4.5 LTS 放入 PATH。")
    cmd = [
        exe,
        "-b",
        "--factory-startup",
        "--offline-mode",
        "-Y",
        "-t",
        "4",
        str(model),
        "--python-exit-code",
        "1",
        "-P",
        str(PARTS / (action + ".py")),
        "--",
        str(destination),
    ]
    log = out / (action + ".log")
    with log.open("xb") as stream:
        r = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=stream,
            stderr=subprocess.STDOUT,
            timeout=900,
            env=dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1"),
        )
    if r.returncode or not destination.is_file() or destination.is_symlink():
        tail = log.read_text(encoding="utf-8", errors="replace").splitlines()[-10:]
        raise ValueError(f"Blender 未完成 {action}。" + " / ".join(tail))


class Trial(TypedDict, total=False):
    model: str
    root: str
    build: bool
    digest: str
    candidate: str
    route: list[str]
    installed: list[str]
    data: dict
    gaps: dict
    review: list[dict]


def bind(s):
    manifest()
    src = Path(s["model"])
    if src.suffix.lower() != ".blend" or not src.is_file() or src.is_symlink():
        raise ValueError("需要常规 .blend 文件")
    fingerprint = GRAPH["digest"](src)
    if s["build"] and fingerprint not in INPUTS:
        raise ValueError("只能由已验证的 Touring 原件另存")
    Path(s["root"]).mkdir(exist_ok=False, parents=True)
    return dict(digest=fingerprint, route=["bind"])


def qualify(s):
    source = check(Path(s["model"]), s["digest"])
    before = PREVIOUS["run"](source, Path(s["root"]) / "before")
    if before["changed"] or before["after"]["model_sha256"] != s["digest"]:
        raise ValueError("前代的实测对象与已校准版本不同")
    return dict(route=s["route"] + ["qualify"])


def assemble(s):
    folder = Path(s["root"])
    src = check(Path(s["model"]), s["digest"])
    name = "Phantom_Parade.blend" if INPUTS[s["digest"]] == "studio" else "Phantom_VIII.blend"
    result = folder / name
    blender(src, "assemble", folder, result)
    check(src, s["digest"])
    return dict(candidate=str(result), installed=list(STEPS), route=s["route"] + ["assemble"])


def differences(before, after):
    return sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))


def audit(s):
    targets = manifest()
    src = Path(s.get("candidate", s["model"]))
    out = Path(s["root"])
    if not s["build"]:
        check(src, s["digest"])
    case = GRAPH["inspect_model"](src, profile(out), out / "inspection")
    result = GRAPH["graph"].invoke(GRAPH["load_case"](case))
    PREVIOUS["save"](out / "geometry.json", result)
    filename = out / "survey.json"
    blender(src, "survey", out, filename)
    check(src, result["source"])
    scan = load(filename)
    gaps = {}
    for group in targets["objects"].keys() | scan["objects"].keys():
        missing = differences(targets["objects"].get(group, {}), scan["objects"].get(group, {}))
        if missing:
            gaps[group] = missing
    for k, names in targets["per_part"].items():
        rows = result["findings"].get(k, [])
        observed = {a: signed(v) for r in rows for a, v in r.get("objects", {}).items()}
        changed = differences(names, observed)
        if changed:
            gaps[k] = changed
    checks = differences(targets["stations"], {name: signed(v) for name, v in result["findings"].items()})
    for k in set(checks) | set(result["failed"]):
        if k not in gaps:
            gaps[k] = [k]
    markers = PREVIOUS["car_signature"](scan["parts"])
    for k in differences(targets["parts"], markers):
        gaps.setdefault(k, [k])
    data = dict(
        source=result["source"],
        checks=list(result["findings"]),
        failed=result["failed"],
        missing=result["missing"],
        status=result["decision"],
        geometry_sha256=GRAPH["digest"](filename),
    )
    if (
        result["decision"] != "collect"
        or set(result["missing"]) != result["rules"].keys() - result["findings"].keys()
    ):
        if not gaps:
            gaps["coverage"] = ["incomplete"]
    return dict(route=s["route"] + ["audit"], data=data, gaps=dict(sorted(gaps.items())))


# Start with the collection. A selector on the steering column and one on
# an armrest share a word, not a function. Keep the changed camera itself
# on the list even for an optional macro without a mandatory appearance rule.
VIEWS = {row["name"]: role for role, row in load(PARTS / "views.json").items()}
CAMERA_REVIEW = {
    "wheel": ("turning", "tyre"), "upholstery": ("salon",),
    "speaker": ("speaker_fringe",), "tread": ("upper_lands", "tread_walls", "side_mould"),
    "lounge": ("cushion_form",), "cockpit": ("controls",), "belt": ("caps",),
    "armrest": ("fold_arm",), "dash": ("registers",), "saloon_match": ("cabin_frame",),
    "gallery": ("gallery_relief",), "clock": ("gallery_relief",),
    "front_door": ("coach_direction",), "dials": ("gauges",),
    "climate": ("registers",), "hub_detail": ("floating_badge",),
    "rear_wheel": ("rear_dressing",), "fascia": ("registers", "gauges", "gallery_relief"),
    "folds": ("gallery_relief",),
}


def referrals(group, part):
    name = part.casefold()
    if group == "cameras":
        return CAMERA_REVIEW.get(VIEWS.get(part), ("cabin_frame", "optical_gate"))
    if group == "surface":
        return PREVIOUS["affected_part"](group, part)
    if group == "vent_fit":
        return ("speaker_fringe",) if part.startswith("Perforated") else ("grille",)
    if group == "seat_contact":
        if name.startswith(("armrest welt", "armrest saddle stitching", "pocket ")):
            return ("coach_direction", "salon")
        if name.startswith(("armrest saddle", "switch bead", "console")):
            return ("fold_arm",)
        return ("cushion_form", "lining")
    if group == "portable":
        return ("cabin_frame", "optical_gate")
    if group == "hinge_degrees":
        return ("coach_direction", "cabin_frame")
    if group in PREVIOUS["RECHECK"]:
        return PREVIOUS["RECHECK"][group]
    if group.startswith(("02", "03", "15")):
        if any(x in name for x in ("perforated", "grille", "speaker", "audio", "dust cap")):
            return ("speaker_fringe", "audio")
        if group.startswith("15") or name.startswith(("door latch", "salon / latch")):
            return ("caps",)
        if name.startswith(("glass ", "side glass", "weatherstrip", "frame ", "window ")):
            return ("rear_side" if group.startswith("03") else "front_side",)
        if name.startswith(("pull ", "handle ", "access ", "finger ")):
            return ("grip",)
        return ("coach_direction",)
    if group.startswith(("08", "09")):
        if name.startswith(("console", "armrest", "front of armrest", "seat adjustment",
                            "rear adjustment", "rear armrest", "central arm")):
            return ("fold_arm",)
        if any(x in name for x in ("belt", "anchor", "tongue", "latch")):
            return ("caps",)
        return ("cushion_form", "lining")
    if group.startswith("12"):
        return ("spokes", "controls") if "spoke" in name else ("controls",)
    if group.startswith("13"):
        if any(t in name for t in ("climate", "bullseye", "hvac", "air flow", "vent",
                                    "temperature", "organ stop", "heat/cool", "veneer")):
            return ("registers",)
        return ("controls",)
    if group.startswith("11"):
        if name.startswith(("gallery", "the gallery", "clock", "swiss dial", "time |", "hour")):
            return ("gallery_relief",)
        if name.startswith(("driver / lcd", "motorcar", "dial", "driver / dial", "cluster")):
            return ("gauges", "controls")
        if any(x in name for x in ("register", "defrost", "demister", "bullseye", "blade",
                                    "organ stop", "vent ", "veneer", "fascia", "glove")):
            return ("registers",)
        return ("gauges", "controls")
    if "wheel" in group.casefold() or group == "materials" and any(
        t in name for t in ("foundry", "wheel", "rubber type")
    ):
        if any(x in name for x in ("centre keys", "key seats", "satin key")):
            return ("turning", "key_seat")
        if any(x in name for x in ("centre", "platinum", "inkwell", "enamel", "inlay", "hub ", "letters")):
            return ("floating_badge", "key_seat")
        if "wide " in name or group.endswith((" RL", " RR")):
            return ("rear_dressing", "tyre")
        if "tread" in name or name.startswith("tyre "):
            return ("upper_lands", "tread_walls", "side_mould")
        if any(x in name for x in ("panel", "rubber", "relief", "mould", "trim insert", "extra load",
                                    "outside", "radial", "sportcontact", "continental")):
            return ("side_mould", "tyre")
        return ("turning", "key_seat")
    if group == "materials":
        if any(x in name for x in ("clock", "gallery", "marquetry")):
            return ("gallery_relief",)
        if any(x in name for x in ("register", "veneer", "timber", "walnut")):
            return ("registers",)
        if any(x in name for x in ("dial", "cockpit", "sapphire", "calibrations")):
            return ("gauges", "controls")
        if any(x in name for x in ("leather", "hide", "stitch", "suede")):
            return ("salon", "lining")
        if "grip" in name:
            return ("grip",)
        if "coachline" in name or "clearcoat" in name:
            return ("shoulder", "bonnet")
    return ("establishing",)


def examine(s):
    registry = dict(GRAPH["BOOK"]["fieldwork"])
    generic = GRAPH["BOOK"]["lessons"]["surface"]
    registry["surface"] = dict(
        views=["main", "alternate"], repair=generic["repair"], check=generic["inspect"]
    )
    evidence = {}
    for k, names in s["gaps"].items():
        for name in names:
            for topic in referrals(k, name):
                record = evidence.setdefault(topic, {"objects": set(), "groups": set(), "cameras": set()})
                record["groups"].add(k)
                record["objects"].add(name)
                if k == "cameras" and name in VIEWS:
                    record["cameras"].add(VIEWS[name])
    review = []
    for key, row in sorted(evidence.items()):
        station = registry[key]
        review.append(
            dict(
                topic=key,
                objects=sorted(row["objects"]),
                groups=sorted(row["groups"]),
                views=list(dict.fromkeys([*station["views"], *sorted(row["cameras"])])),
                probe=station["check"],
                method=station["repair"],
            )
        )
    return dict(route=s["route"] + ["examine"], review=review)


def render(s):
    return dict(route=s["route"] + ["render_required"], review=[])


def flow():
    graph = StateGraph(Trial)
    for k, v in [
        ("bind", bind),
        ("qualify", qualify),
        ("assemble", assemble),
        ("audit", audit),
        ("examine", examine),
        ("render_required", render),
    ]:
        graph.add_node(k, v)
    graph.add_edge(START, "bind")
    graph.add_conditional_edges(
        "bind", lambda s: "qualify" if s["build"] else "audit", ["qualify", "audit"]
    )
    graph.add_edge("qualify", "assemble")
    graph.add_edge("assemble", "audit")
    graph.add_conditional_edges(
        "audit", lambda s: "examine" if s["gaps"] else "render_required", ["examine", "render_required"]
    )
    for k in ("examine", "render_required"):
        graph.add_edge(k, END)
    return graph.compile()


def run(model, folder, build=False):
    state = flow().invoke(dict(model=str(model.absolute()), root=str(folder.absolute()), build=build))
    receipt = {k: state[k] for k in ("route", "installed", "data", "gaps", "review") if k in state}
    PREVIOUS["save"](folder / "result.json", receipt)
    return receipt


def main():
    p = argparse.ArgumentParser(
        description="重开 Parade，或从 Touring 副本另存后复测。", allow_abbrev=False
    )
    p.add_argument("--build", action="store_true", help="默认由随包的 Touring 摄影棚副本重建")
    p.add_argument("--out", type=Path, help="只能新建目录")
    p.add_argument("--model", type=Path, help="待查副本或已校准的前一代")
    a = p.parse_args()
    if a.build and a.out is None:
        p.error("--build 必须指定新的 --out 目录")
    try:
        with tempfile.TemporaryDirectory(prefix="parade-") as temp:
            job = run(a.model or (SOURCE if a.build else DISPLAY), a.out or Path(temp) / "inspect", a.build)
    except (OSError, KeyError, TypeError, ValueError, RuntimeError, subprocess.TimeoutExpired) as e:
        print("检查中断。", e, file=sys.stderr)
        return 2
    print(" → ".join(job["route"]))
    if job.get("installed"):
        print("已另存", a.out, "、".join(job["installed"]))
    print("结构检查", "、".join(job["data"]["checks"]))
    for check_row in job["review"]:
        print("、".join(check_row["objects"]), "→", "、".join(check_row["views"]), check_row["probe"])
    if job["gaps"]:
        return 1
    print("样车读数一致。尚须核对实拍、材质、实渲和影片。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
