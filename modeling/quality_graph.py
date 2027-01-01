"""Offline Blender quality decisions with optional LangGraph support.

The graph consumes observations. Only explicit CLI inputs invoke Blender.
A local, stateless runner uses the same decision functions without extra packages.
"""
from __future__ import annotations
import argparse
from functools import cache
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sqlite3
import os
import shutil
import subprocess
from typing import Annotated, TypedDict

try:
    from langgraph.channels import UntrackedValue
    from langgraph.graph import END, START, StateGraph
except ModuleNotFoundError as exc:
    if exc.name != "langgraph":
        raise
    StateGraph = None
else:
    from typing_extensions import TypedDict


HERE = Path(__file__).resolve().parent
BOOK = json.loads((HERE / "lessons.json").read_text(encoding="utf-8"))
# Stable rule names link to this book. External cards are optional, user-supplied data.
BOOK["resources"] = {key: row["inspect"] for key, row in BOOK["lessons"].items()}
BOOK["resources"].update({"detail." + key: row["check"] for key, row in BOOK["fieldwork"].items()})
ASSETS = tuple(BOOK["assets"])
FOCUS = tuple(BOOK["focus"])
STAGES = tuple(BOOK["stages"])
# Do not promote an incomplete inspection into a visual acceptance result.
REQUIRES = {
    "registration": ("reference", "main"), "silhouette": ("reference", "main"),
    "light": ("main", "alternate"), "views": ("main", "alternate"),
    "glass": ("main", "alternate"), "material": ("main",),
    "small_parts": ("main",), "wheel": ("reference", "main"),
    "inlet": ("reference", "main"), "ornament": ("reference", "main"),
    "temporal": ("movie",),
}


class Request(TypedDict, total=False):
    asset: str
    motion: bool
    focus: list[str]
    observations: dict[str, list[dict]]
    model_sha256: str
    cards: dict[str, str]
    photo_samples: dict
    wheel_samples: dict
    wheel_pixels_checked: bool
    details: list[str]
    followup: bool
    retention: dict


if StateGraph is not None:
    # Never inherit observations, selections or a prior model across checkpointed runs.
    from typing import get_type_hints

    Request = TypedDict(
        "Request",
        {k: Annotated[t, UntrackedValue(t)] for k, t in get_type_hints(Request).items()},
        total=False,
    )


class Result(TypedDict, total=False):
    decision: str
    route: list[str]
    pipeline: list[str]
    rules: dict[str, dict]
    failed: list[str]
    missing: list[str]
    unrequested: list[str]
    next_step: str
    stage: str
    actions: list[dict]
    diagnosis: list[dict]
    findings: dict[str, list[dict]]
    source: str
    references: dict[str, str]
    reading: dict[str, list[str]]
    guidance: dict[str, list[dict]]
    background: dict[str, list[str]]
    library: dict
    unavailable: list[str]
    comparison: dict
    wheel_comparison: dict
    retention_review: dict
    fieldwork: dict[str, dict]


class State(Request, Result, total=False):
    pass


def canonical_detail(name):
    """An early vehicle workbook called the same grille finish 'pantheon'."""
    return "trim_finish" if name == "pantheon" else name


def detail_scope(request):
    wanted = request.get("details", [])
    if isinstance(wanted, list):
        wanted = [canonical_detail(name) for name in wanted]
    library = BOOK["fieldwork"] if request["asset"] == "car" else {}
    if (not isinstance(wanted, list) or any(type(k) is not str or k not in library for k in wanted)
            or len(set(wanted)) != len(wanted)):
        raise ValueError("近景专项必须与资产匹配，不能重复。")
    return wanted


def closeups(state: State) -> dict:
    """Track subcomponent evidence independently of the general inspection."""
    observations = {key: list(rows) for key,rows in state["observations"].items()}
    requested = detail_scope(state)
    covered = set()
    for key, rows in observations.items():
        for i, row in enumerate(rows):
            if "detail" not in row:
                continue
            name = canonical_detail(row["detail"])
            rows[i] = dict(row, detail=name)
            if name not in requested or state["fieldwork"][name]["rule"] != key or name in covered:
                raise ValueError(f"近景记录与验收范围不匹配 {key}")
            if not row.get("objects"):
                raise ValueError(f"近景记录缺少分件明细 {name}")
            covered.add(name)
    for name in requested:
        item = state["fieldwork"][name]
        rows = observations.setdefault(item["rule"], [])
        if not any("detail" not in row for row in rows):
            rows.append(dict(tested=0, bad=0, note="近景不能代替整项核查。"))
        if name not in covered:
            rows.append(dict(tested=0, bad=0, detail=name, note=item["check"]))
    return dict(observations=observations, route=state["route"] + ["closeups"])


def catalogue(state: State) -> dict:
    asset = state["asset"]
    followup = state.get("followup", False)
    if type(followup) is not bool or (followup and asset != "car"):
        raise ValueError("followup 仅接受汽车复验的布尔开关。")
    if not followup and "retention" in state:
        raise ValueError("跨版保留检查需要 followup。")
    if "wheel_samples" in state and asset != "car":
        raise ValueError("轮区实拍对照仅适用于汽车。")
    # Readings alone request a comparison but supply no physical checks.
    defaults = {}
    if followup and "wheel_samples" not in state:
        defaults["wheel_samples"] = {}
    if (followup or "wheel_samples" in state) and "observations" not in state:
        defaults["observations"] = {}
    state = {**defaults, **state}
    if asset not in ASSETS or type(state.get("motion", False)) is not bool:
        raise ValueError("未知资产或动作类型。")
    topics = state.get("focus", [])
    if not isinstance(topics, list) or set(topics)-set(FOCUS):
        raise ValueError("未识别的建模专项。")
    scopes = {"*", asset, *topics}
    if state.get("motion"):
        scopes.add("animated")
    rules = {k: v for k, v in BOOK["lessons"].items() if v["asset"] in scopes}
    # Ask about painted bands at planning time. A plain vehicle does not
    # acquire a missing check when a new optional finish is added to the book.
    regions = state.get("photo_samples", {}).get("recipe", {}).get("regions", {})
    unrequested = []
    if ("livery" in rules and "observations" in state and "livery" not in state["observations"]
            and not any(r["rule"] == "livery" for r in regions.values())):
        unrequested.append("livery")
    stages = [s for s in STAGES if any(v["stage"] == s for v in rules.values())]
    unknown = set(state.get("observations", {})) - rules.keys()
    if unknown:
        raise ValueError(f"检查项与资产种类不符 {sorted(unknown)}")
    wanted = detail_scope(state)
    if "observations" in state:
        for k, rows in state["observations"].items():
            if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
                raise ValueError(f"{k} 需要一组观测。")
            if followup:
                for row in rows:
                    helper("followup").require_static(row)
            if not wanted and any("detail" in r for r in rows):
                raise ValueError("近景记录缺少验收范围。")
    craft = BOOK["fieldwork"] if asset == "car" else {}
    return dict(rules=rules, fieldwork=craft, pipeline=stages, unrequested=unrequested, route=["catalogue"], failed=[], missing=[],
                findings={}, diagnosis=[], comparison={}, wheel_comparison={}, retention_review={},
                source=state.get("model_sha256", ""),
                **defaults, **lookup(rules, state.get("cards"), asset))


def validate_counts(detail):
    n, bad = detail["tested"], detail["bad"]
    if type(n) is not int or type(bad) is not int or not 0 <= bad <= n:
        raise ValueError("检测数和缺陷数必须是相符的非负整数。")


def incomplete(row, key=None):
    """Reconcile component totals. An unmeasured object must remain visible."""
    validate_counts(row)
    if not isinstance(row["note"], str) or not row["note"].strip():
        raise ValueError("缺少观测说明。")
    if "objects" not in row:
        return not row["tested"]
    parts = row["objects"]
    if not isinstance(parts, dict) or not parts:
        raise ValueError("提供了空的零件清单。")
    for name, item in parts.items():
        if not isinstance(name, str) or not name.strip() or not isinstance(item, dict):
            raise ValueError("无效的分件记录。")
        validate_counts(item)
        if key == "vent_fit" and BORE_KEYS.intersection(item):
            verify_web(item, item.get("neighbours"), None)
        if key == "specular" and {"ridge", "profiles", "ridge_drop"}.intersection(item):
            # Direct graph calls can bypass the case reader. Validate every
            # directed strip using the self-declared scope as well.
            verify_ridge(None, item)
    for field in ("tested", "bad"):
        if sum(p[field] for p in parts.values()) != row[field]:
            raise ValueError("零件明细与汇总不符 " + field)
    return any(p["tested"] == 0 for p in parts.values())


def inspect(stage: str):
    def visit(state: State) -> dict:
        failures, missing = list(state["failed"]), list(state["missing"])
        findings = dict(state["findings"])
        for key, rule in state["rules"].items():
            if rule["stage"] != stage or key in state["unrequested"]:
                continue
            rows = state["observations"].get(key, [])
            if not isinstance(rows, list):
                raise ValueError(f"{key} 需要一组观测。")
            # Validate every row, even when the first one is incomplete.
            empty = [incomplete(row, key) for row in rows]
            if not rows or any(empty):
                missing.append(key)
            if any(r["bad"] > 0 for r in rows):
                failures.append(key)
            if rows:
                findings[key] = rows
        return dict(failed=failures, missing=missing, findings=findings, route=state["route"]+[stage])
    return visit


def region_metric(row):
    if "percentile" in row:
        p = row["percentile"]
        if ("above" in row or type(p) not in (float, int) or not 0 <= p <= 100):
            raise ValueError("亮度百分位数需要 0–100 的数值，不能和高亮分界共用一条记录。")
        return "luma_percentile"
    if "above" in row:
        if type(row["above"]) not in (float, int) or not 0 < row["above"] < 255:
            raise ValueError("亮度分界需要在 0–255 之间。")
        return "bright_fraction"
    return "median_rgb"


ANCHOR = {"anchor", "anchor_job", "anchor_model", "anchor_case"}
LEGACY_WHEEL = {"wheel_samples", "wheel_prior", "wheel_prior_job", "wheel_prior_model", "wheel_calibration"}


def verify_lineage(case, bound, paths):
    """A follow-up keeps the old swatches. Do not open paths from the historical case."""
    active = case.get("track_regressions", False)
    followup = case.get("followup", False)
    if type(followup) is not bool or (followup and (case["asset"] != "car" or not active)):
        raise ValueError("followup 需要汽车和 track_regressions。")
    if not followup and {"retention", "retention_base", "retention_proof"}.intersection(paths):
        raise ValueError("保留报告仅用于 followup。")
    if followup and LEGACY_WHEEL.intersection(paths):
        raise ValueError("跨版复验从四张对照图直接读取轮区，不接收旧轮区基准或读数报告。")
    if type(active) is not bool or active != bool(ANCHOR.intersection(paths)):
        raise ValueError("前次交付与 track_regressions 必须同时提供。")
    if not active:
        return
    required = ANCHOR | {"main", "main_job", "reference", "prior", "prior_model", "prior_job", "swatches"}
    if not required.issubset(paths):
        raise ValueError(f"跟踪对照缺少 {sorted(required-paths.keys())}")
    if followup and bound["anchor_case"] != helper("followup").REGISTERED_CASE:
        raise ValueError("轮区配准仅适用于已封存的 Parade 案例。")
    old = read_json(paths["anchor_case"])
    if case["asset"] != old["asset"] or not isinstance(old["files"], dict):
        raise ValueError("前次交付资产不匹配。")
    for name in ("reference", "prior", "prior_model", "prior_job", "swatches", "anchor", "anchor_model", "anchor_job"):
        prev = {"anchor": "main", "anchor_model": "model", "anchor_job": "main_job"}.get(name, name)
        if followup and name.startswith("prior"):
            prev = name.replace("prior", "anchor", 1)
        if old["files"].get(prev, {}).get("sha256") != bound[name]:
            raise ValueError(f"前次交付的 {name} 与本次复验不匹配。")
    if len({bound[k] for k in ("prior_model", "anchor_model", "model")}) != 3:
        raise ValueError("需要三个不同的模型版本。")
    return old


def photo_spec(bound, paths, historical_prior=None):
    """Bind all comparison inputs to model, image, rendering and shot."""
    extra = {"prior", "prior_job", "prior_model", "swatches"}
    if not (extra & paths.keys()):
        return {}
    needed = extra | {"reference", "main", "main_job"}
    if not needed.issubset(paths):
        raise ValueError(f"对照缺少 {sorted(needed - paths.keys())}")
    recipe = read_json(paths["swatches"])
    # The archived recipe still names its original baseline. Verify it against
    # the sealed case while taking the new baseline from that case's anchor.
    if recipe["reference"] != bound["reference"] or recipe["prior"] != (historical_prior or bound["prior"]):
        raise ValueError("对照框与参考图或原对照版不匹配。")
    size = recipe["pixels"]
    if not isinstance(size, list) or len(size) != 2 or not all(type(v) is int and v > 0 for v in size):
        raise ValueError("需要 [宽, 高] 正整数画幅。")
    groups = recipe["regions"]
    if not isinstance(groups, dict) or not groups:
        raise ValueError("对照取样区不可为空。")
    for name, row in groups.items():
        if (not name.strip() or not isinstance(row, dict) or set(row) - {"rule", "box", "above", "percentile"}
                or not isinstance(row["rule"], str) or not isinstance(row["box"], list)
                or len(row["box"]) != 4 or any(type(c) is not int for c in row["box"])):
            raise ValueError("区域需要规则和四个整数边界，可选亮度分界或亮度百分位数。")
        region_metric(row)
        x, y, right, bottom = row["box"]
        if not (0 <= x < right <= size[0] and 0 <= y < bottom <= size[1]):
            raise ValueError(f"对照框超出画幅或没有面积 {name}")
    jobs = {}
    versions = {"main": "model", "prior": "prior_model"}
    if "anchor" in paths:
        versions["anchor"] = "anchor_model"
    if "wheel_prior" in paths:
        versions["wheel_prior"] = "wheel_prior_model"
    for role, source in versions.items():
        stamp = read_json(paths[role+"_job"])
        job = stamp["job"]
        if historical_prior is not None or ("wheel_prior" in versions and role != "prior"):
            wheel_tools().validate_shot(role, job)
        if (bound[role] != stamp["png_sha256"] or bound[source] != job["sha256_source"]
                or job["pixels"] != size or job["camera"] != recipe["camera"]
                or type(job["frame"]) is not int or type(job["exposure"]) not in (float, int)
                or not math.isfinite(job["exposure"])):
            raise ValueError("对照图与渲染记录不匹配。")
        jobs[role] = job
    for key in ("manual", "frame"):
        if any(j.get(key) != jobs["main"].get(key) for j in jobs.values()):
            raise ValueError(f"对照帧或姿态不同 {key}")
    if "anchor" in jobs:
        peers = ("anchor", "prior") if historical_prior is not None else ("anchor", "wheel_prior")
        for key in ("exposure", "samples_limit", "threshold", "depth", "renderer_sha256"):
            if any(jobs["main"].get(key) != jobs[k].get(key) for k in peers if k in jobs):
                raise ValueError(f"复拍设置变化 {key}")
    return dict(recipe=recipe, **{k+"_ev": j["exposure"] for k,j in jobs.items() if k != "wheel_prior"})


def compare_photos(state: State):
    """Rank actual regressions. Never turn lower pixel error into automatic approval."""
    samples = state["photo_samples"]
    strict = state.get("followup", False)
    if strict:
        recipe, missing, targets = helper("followup").body_scope(samples)
    else:
        recipe, missing = samples["recipe"], {}
    rows = {}
    for label, row in recipe["regions"].items():
        if label in missing:
            continue
        key = row["rule"]
        if key not in state["rules"]:
            raise ValueError(f"对照区域与检查类型不匹配 {key}")
        vals = {k: samples[k][label] for k in ("main", "prior", "reference")}
        metric = region_metric(row)
        fraction = metric == "bright_fraction"
        scalar = metric != "median_rgb"
        def vector(value):
            values = [value] if scalar else value
            if (not isinstance(values, list) or len(values) != (1 if scalar else 3)
                    or any(type(v) not in (float, int) or not 0 <= v <= (1 if fraction else 255)
                           for v in values)):
                raise ValueError(f"区域统计值无效 {label}")
            return values
        measurement = {k: vector(v) for k, v in vals.items()}
        delta = {k: math.dist(measurement[k], measurement["reference"]) for k in ("prior", "main")}
        rows[label] = dict(**row, **vals, metric=metric,
                           prior_error=delta["prior"], main_error=delta["main"],
                           delta=delta["main"] - delta["prior"], inspect=state["rules"][key]["inspect"],
                           method=state["rules"][key]["repair"], reading=state["reading"][key])
    # Units differ. Rank only within each metric. Never average unrelated surfaces.
    concern = [name for name, r in rows.items() if r["delta"] > 0]
    concern.sort(key=lambda name: (rows[name]["metric"], -rows[name]["delta"]))
    comparison = dict(regions=rows, attention=concern, camera=recipe["camera"], pixels=recipe["pixels"],
                      main_ev=samples.get("main_ev"), prior_ev=samples.get("prior_ev"),
                      note="以左上为原点，右下不计入。显示 RGB 码值、亮度百分位数与高亮面积占比各自比较。"
                           "受曝光、位置、倒影和遮挡影响，须看原图。此对照不能证明材料精度。")
    if strict:
        comparison.update(missing=missing, targets=targets)
    return dict(comparison=comparison, route=state["route"]+["compare"])


def reconcile(state: State) -> dict:
    """Replay the previous comparison. Never choose targets from today's scores.

    'prior' is the original baseline. 'anchor' is the delivered revision that
    lost ground. 'main' is the candidate. Keep differences in their own units.
    """
    samples = state["photo_samples"]
    comp = dict(state["comparison"])
    rows = {name: dict(row) for name, row in comp["regions"].items()}
    strict = state.get("followup", False)
    anchor = samples.get("anchor", {})
    exposure = samples.get("anchor_ev")
    if not strict:
        if not isinstance(anchor, dict) or anchor.keys() != rows.keys():
            raise ValueError("前次交付必须包含同一组取样区。")
        if (any(type(samples.get(k)) not in (float, int) or not math.isfinite(samples[k])
                for k in ("main_ev", "anchor_ev", "prior_ev")) or exposure != samples["main_ev"]):
            raise ValueError("复拍与前次交付需要相同曝光。")
    targets, unresolved, regressions = comp.get("targets", []), [], []
    for label, row in rows.items():
        value = anchor[label]
        check = row["metric"]
        rgb = check == "median_rgb"
        vector = value if rgb else [value]
        if (not isinstance(vector, list) or len(vector) != (3 if rgb else 1)
                or any(type(v) not in (int, float) or not 0 <= v <= (1 if check == "bright_fraction" else 255)
                       for v in vector)):
            raise ValueError(f"前次区域统计值无效 {label}")
        error = math.dist(vector, row["reference"] if rgb else [row["reference"]])
        row.update(anchor=value, anchor_error=error, change_from_anchor=row["main_error"]-error)
        if error > row["prior_error"]:
            if not strict:
                targets.append(label)
            if row["delta"] > 0 or (strict and row["delta"] == 0):
                unresolved.append(label)
        elif row["delta"] > 0:
            regressions.append(label)
    problems = unresolved + regressions
    # Keep the repair and verification method for each historical target, even after recovery.
    for label in (targets + regressions if strict else problems):
        if label not in rows:
            continue
        row = rows[label]
        for name, item in state["fieldwork"].items():
            if item["rule"] == row["rule"] and label in item["labels"]:
                row["fieldwork"] = name
                row["method"] = item["repair"] + item["check"]
                if strict:
                    helper("followup").trace(label, row, item)
                break
    failed = set(state["failed"]) | {rows[k]["rule"] for k in problems}
    comp.update(regions=rows, anchor_ev=exposure, targets=targets, unresolved=unresolved,
                ties=[k for k in targets if k in rows and rows[k]["delta"] == 0], new_regressions=regressions,
                weaker_than_anchor=[k for k,v in rows.items() if v["change_from_anchor"] > 0])
    if strict:
        comp.update(recovered=[k for k in targets if k in rows and rows[k]["delta"] < 0],
                    pixels_checked=isinstance(samples, _DecodedSamples)
                    and samples.matches(state.get("model_sha256"), "body"))
    return dict(comparison=comp, failed=ordered_rules(state, failed), route=state["route"]+["reconcile"])


def ordered_rules(state, keys):
    return [k for stage in state["pipeline"] for k, v in state["rules"].items()
            if k in keys and v["stage"] == stage]


@cache
def helper(name):
    # Explicit sibling paths also work under python -I.
    spec = importlib.util.spec_from_file_location(name, HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def wheel_tools():
    return helper("wheel_review")


class _DecodedSamples(dict):
    """Keep an in-process record of the sampled image values and their source.

    Plain JSON from a caller cannot carry this marker. Replacing observations
    after load_case, copying them as numbers alone or changing the model ID
    must not credit the new values with the original comparison.
    """
    def __init__(self, samples, model, kind):
        super().__init__(samples)
        self.model, self.kind = model, kind
        self.snapshot = json.dumps(samples, sort_keys=True, allow_nan=False)

    def matches(self, model, kind):
        return (self.model == model and self.kind == kind
                and self.snapshot == json.dumps(self, sort_keys=True, allow_nan=False))


def wheel_review(state: State) -> dict:
    result = wheel_tools().compare(state["wheel_samples"], state["fieldwork"], followup=state.get("followup", False))
    readings = state["wheel_samples"]
    result["pixels_checked"] = (
        isinstance(readings, _DecodedSamples) and not result["missing"]
        and readings.matches(state.get("model_sha256"), "shared" if state.get("followup") else "legacy")
    )
    if state.get("followup"):
        old = helper("followup").history("readings", readings, decoded=result["pixels_checked"])
        wheel_tools().protect(result, old)
    failed, missing = set(state["failed"]), set(state["missing"])
    if wheel_tools().repair_sites(result):
        failed.add("wheel")
    if result["missing"]:
        missing.add("wheel")
    return dict(wheel_comparison=result, failed=ordered_rules(state, failed),
                missing=ordered_rules(state, missing), route=state["route"] + ["wheel_review"])


def retention_check(state: State) -> dict:
    result = helper("followup").review(state.get("retention", {}), incomplete)
    failed = set(state["failed"]) | set(result["failed"])
    missing = set(state["missing"]) | set(result["missing"])
    if not state["comparison"].get("regions") or state["comparison"].get("missing"):
        missing.add("registration")
    return dict(retention_review=result, failed=ordered_rules(state, failed),
                missing=ordered_rules(state, missing), route=state["route"] + ["retention_check"])


def dispatch(state: State) -> str:
    if "observations" not in state:
        return "plan"
    stages = state["pipeline"]
    if state["route"][-1] == "catalogue" and state.get("details"):
        return "closeups"
    pos = len(state["route"])-1-int("closeups" in state["route"])
    if pos < len(stages):
        return stages[pos]
    if state["route"][-1] == "render" and state.get("photo_samples"):
        return "compare"
    if state["route"][-1] == "compare" and (state.get("followup")
            or {"anchor", "anchor_ev"} & state["photo_samples"].keys()):
        return "reconcile"
    if "wheel_samples" in state and "wheel_review" not in state["route"]:
        return "wheel_review"
    if state.get("followup") and "retention_check" not in state["route"]:
        return "retention_check"
    if state["failed"]:
        return "repair_" + state["rules"][state["failed"][0]]["stage"]
    return "collect" if state["missing"] else "review"


def repair_stage(stage):
    """Make the earliest failing workshop explicit, without hiding downstream defects."""
    def recommend(state: State) -> dict:
        issues = {}
        for key in state["failed"]:
            if state["rules"][key]["stage"] != stage:
                continue
            for row in state["findings"].get(key, []):
                for name, obj in row.get("objects", {}).items():
                    if not obj["bad"]:
                        continue
                    for metric in BOOK["repairs"]:
                        if obj.get(metric):
                            issues.setdefault(metric, set()).add(name)
        notes = [dict(metric=k, objects=sorted(keys), instruction=BOOK["repairs"][k])
                 for k, keys in issues.items()]
        return dict(diagnosis=notes, route=state["route"]+["repair_"+stage])
    return recommend


def outcome(status: str):
    def finish(state: State) -> dict:
        key = (state["failed"] or state["missing"] or ["registration"])[0]
        rule = state["rules"][key]
        message = {"plan": rule["inspect"], "repair": rule["repair"],
                   "collect": "补证据。" + rule["inspect"],
                   "review": "已有记录未发现缺陷。请对照实物查看主图、第二机位与原寸局部，另做审美判断。"}
        attention = state.get("comparison", {}).get("attention", [])
        attention = attention + state["wheel_comparison"].get("weaker_than_anchor", [])
        if state.get("followup"):
            groups = (("整车", state["comparison"]), ("轮组", state["wheel_comparison"]))
            changes = [name + "（" + "、".join(table["weaker_than_anchor"]) + "）"
                       for name, table in groups if table.get("weaker_than_anchor")]
            if changes:
                message["review"] = "较上版偏差增大，复看" + "和".join(changes) + "。" + message["review"]
        elif attention:
            message["review"] = "先看对照偏差增大的区域（" + "、".join(attention[:3]) + "）。" + message["review"]
        actions = []
        pending = [(problem, True) for problem in state["failed"]]
        pending.extend((problem, False) for problem in state["missing"])
        for problem, fix in pending:
            rows = state["findings"].get(problem, [])
            lesson = state["rules"][problem]
            labels = sorted({name for row in rows for name, detail in row.get("objects", {}).items()
                             if (detail["bad"] > 0 if fix else detail["tested"] == 0)})
            actions.append(dict(key=problem, stage=lesson["stage"], kind="repair" if fix else "collect",
                                objects=labels, instruction=lesson["repair" if fix else "inspect"],
                                sources=lesson["source"], reading=state["reading"][problem]))
            comp = state["comparison"]
            if not fix and problem == "registration" and comp.get("missing"):
                actions[-1].update(objects=sorted(set(labels) | comp["missing"].keys()),
                                   regions=list(comp["missing"]))
            retry = comp.get("unresolved", []) + comp.get("new_regressions", [])
            regions = [k for k in retry if fix and comp["regions"][k]["rule"] == problem]
            if regions:
                detail = [comp["regions"][k] for k in regions]
                methods = list(dict.fromkeys(row["method"] for row in detail))
                if labels and lesson["repair"] not in methods:
                    methods.insert(0, lesson["repair"])
                refs = list(lesson["source"])
                for row in detail:
                    refs.extend(state["fieldwork"].get(row.get("fieldwork"), {}).get("source", []))
                traces = {r: comp["regions"][r]["optics"] for r in regions if "optics" in comp["regions"][r]}
                if traces:
                    actions[-1]["optics"] = traces
                actions[-1].update(objects=sorted(set(labels + regions)), regions=regions,
                                   instruction=" ".join(methods), sources=list(dict.fromkeys(refs)))
            details = [r["detail"] for r in rows if "detail" in r and
                       (r["bad"] if fix else incomplete(r, problem))]
            if details:
                action = actions[-1]
                actions_text = [state["fieldwork"][d]["repair" if fix else "check"] for d in details]
                action["instruction"] = " ".join([action["instruction"], *actions_text])
                action["details"] = details
                action["sources"] = list(dict.fromkeys(action["sources"] + [
                    ref for d in details for ref in state["fieldwork"][d]["source"]]))
            if problem == "wheel" and state["wheel_comparison"]:
                wheel_tools().add_action(actions[-1], state["wheel_comparison"], state["fieldwork"])
            if state["retention_review"]:
                helper("followup").add_action(actions[-1], state["retention_review"], state["fieldwork"])
        if status == "collect" and actions and any(
                actions[0].get(k) for k in ("details", "wheel_regions", "retention")):
            message[status] = "补证据。" + actions[0]["instruction"]
        if status == "repair" and actions:
            message[status] = actions[0]["instruction"]
        if status == "repair" and state["diagnosis"]:
            first = state["diagnosis"][0]
            message[status] = "、".join(first["objects"][:3]) + "。" + first["instruction"]
        return dict(decision=status, actions=actions, route=state["route"]+[status], next_step=message[status],
                    stage=rule["stage"] if status != "review" else "visual_review")
    return finish


class LocalReview:
    """Run the same stages in memory, without checkpoints or external state."""

    def invoke(self, request):
        state = {k: request[k] for k in Request.__annotations__ if k in request}
        state.update(catalogue(state))
        while True:
            step = dispatch(state)
            if step in ("plan", "review", "collect"):
                break
            if step.startswith("repair_"):
                state.update(repair_stage(step.removeprefix("repair_"))(state))
                step = "repair"
                break
            if step in STAGES:
                state.update(inspect(step)(state))
            else:
                visit = {"closeups": closeups, "compare": compare_photos, "reconcile": reconcile,
                         "wheel_review": wheel_review, "retention_check": retention_check}[step]
                state.update(visit(state))
        state.update(outcome(step)(state))
        return {k: state[k] for k in Result.__annotations__ if k in state}


def build_graph():
    if StateGraph is None:
        return LocalReview()
    g = StateGraph(State, input_schema=Request, output_schema=Result)
    g.add_node("catalogue", catalogue)
    g.add_edge(START, "catalogue")
    g.add_node("closeups", closeups)
    g.add_conditional_edges("catalogue", dispatch, ["closeups", "reference", "plan"])
    g.add_edge("closeups", "reference")
    fixes = ["repair_" + stage for stage in STAGES]
    g.add_node("compare", compare_photos)
    g.add_node("reconcile", reconcile)
    g.add_node("wheel_review", wheel_review)
    g.add_node("retention_check", retention_check)
    ends = [*fixes, "collect", "review"]
    g.add_conditional_edges("compare", dispatch, ["reconcile", "wheel_review", *ends])
    g.add_conditional_edges("reconcile", dispatch, ["wheel_review", *ends])
    g.add_conditional_edges("wheel_review", dispatch, ["retention_check", *ends])
    g.add_conditional_edges("retention_check", dispatch, ends)
    for i, stage in enumerate(STAGES):
        g.add_node(fixes[i], repair_stage(stage))
        g.add_edge(fixes[i], "repair")
        g.add_node(stage, inspect(stage))
        targets = ["compare", "wheel_review", *ends] if stage == "render" else [STAGES[i+1]]
        if stage == "lighting":
            targets.append("render")
        g.add_conditional_edges(stage, dispatch, targets)
    for branch in ("repair", "collect", "review", "plan"):
        g.add_node(branch, outcome(branch))
        g.add_edge(branch, END)
    return g.compile(name="blender-modeling")


graph = build_graph()


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(1 << 20), b""):
            h.update(data)
    return h.hexdigest()


def read_json(path: Path) -> dict:
    def unique(items):
        d = {}
        for k, v in items:
            if k in d:
                raise ValueError(f"重复的证据键 {k}")
            d[k] = v
        return d
    if not path.is_file():
        raise ValueError(f"证据缺失 {path.name}")
    obj = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    if not isinstance(obj, dict):
        raise ValueError(f"{path.name} 不是 JSON 对象")
    return obj


def verify_media(bound, paths, details=(), wheel_samples=None, historical_prior=None):
    comparison = photo_spec(bound, paths, historical_prior)
    # details selects the inspections that must be present. Every supplied
    # shot still has to decode and belong to this model, even in older cases.
    shots = {role for lesson in BOOK["fieldwork"].values() for role in lesson["views"]}
    shots.update(("main", "alternate", "movie", "prior", "anchor", "rear", "tread", "lounge", "cockpit",
                  "belt", "armrest", "dash", "wheel_prior", "fascia", "folds", "sidewall"))
    for key in sorted(shots):
        if key + "_job" in paths and key not in paths:
            raise ValueError(f"缺少 {key} 对应的画面。")
    roles = {k: str(paths[k].resolve()) for k in ("reference", *sorted(shots)) if k in paths}
    if not roles:
        return {}
    for role in roles.keys()-{"reference"}:
        if role+"_job" not in paths:
            raise ValueError(f"{role} 缺少渲染记录。")
    executable = shutil.which("blender")
    if not executable:
        raise ValueError("核对实渲图和影片需安装 Blender。")
    # Only this registered study has a bundled grid. Other vehicles need
    # their own registration and must not inherit this one's pixel check.
    pinned = wheel_samples is not None and (
        bound.get("anchor_model") == "6c93ca21dbe25b991b42ccc8f6b583582ad0d89d385439eb0dc69df1cd507413"
        or bound.get("wheel_calibration") == "c7f139bcc43ae83c6c0004e697f2b07b18ad8ab830a822d74fcb42106b8a7c58"
    )
    flags = ["--registered-wheels"] if pinned or historical_prior is not None else []
    result = subprocess.run([executable, "-b", "--factory-startup", "--offline-mode", "-Y", "-t", "3",
                             "--python-exit-code", "1", "-P", HERE/"media_probe.py", "--", json.dumps(roles), "--samples", *flags],
                            input=json.dumps(comparison.get("recipe", {})), capture_output=True, text=True, timeout=240)
    lines = [line[8:] for line in result.stdout.splitlines() if line.startswith("DECODED ")]
    if result.returncode or len(lines) != 1:
        raise ValueError("媒体解码失败。只支持本地 PNG、JPEG 参考照、PNG 实渲和 MP4。")
    decoded = json.loads(lines[0])
    if set(decoded) != set(roles):
        raise ValueError("未解码全部输入。")
    if historical_prior is not None:
        wheels = wheel_tools()
        if {k for k, v in decoded.items() if "wheel" in v} != set(wheels.ROLES):
            raise ValueError("必须且只能解码实拍、基准、上版和当前四组轮区像素。")
        values = {role: decoded[role]["wheel"] for role in wheels.ROLES}
        wheels.validate(values)
        for role, readings in values.items():
            frame = decoded[role]
            if (set(readings) != set(wheels.SITES) or frame["pixels"] != comparison["recipe"]["pixels"]
                    or set(frame["stats"]) != set(comparison["recipe"]["regions"])):
                raise ValueError(f"对照画幅或像素取样不完整 {role}")
        comparison["wheel_samples"] = values
    elif pinned:
        for role, label in (("reference", "reference"), ("wheel_prior", "prior"),
                            ("anchor", "anchor"), ("main", "main")):
            values = decoded[role].get("wheel", {})
            expected = wheel_samples.get(label, {})
            if set(values) != set(wheel_tools().SITES):
                raise ValueError(f"轮区像素未完整解码 {role}")
            for site, numbers in expected.items():
                measured = values[site]
                if len(measured) != len(numbers) or not all(
                    abs(v - w) <= 1e-9 for v, w in zip(measured, numbers)
                ):
                    raise ValueError(f"轮区像素与报告不符 {role} {site}")
        comparison["wheel_pixels_checked"] = True
    cameras, images = set(), set()
    for role, meta in decoded.items():
        if digest(paths[role]) != bound[role]:
            raise ValueError(f"{role} 在检查期间变化。")
        if role == "movie":
            record = read_json(paths["movie_job"])
            job = record["source"]
            if (record["mp4_sha256"] != bound[role] or job["blend"] != bound["model"]
                    or job["resolution"] != meta["pixels"] or abs(job["fps"]-meta["fps"]) > .001
                    or record["pts"] != list(range(meta["frames"]))
                    or len(record["decoded_yuv420p_sha256"]) != meta["frames"]):
                raise ValueError("影片与模型、逐帧记录或时间轴不匹配。")
            continue
        if comparison and role in ("reference", "main", "prior", "anchor"):
            comparison[role] = meta["stats"]
        if meta["rgb"] in images:
            raise ValueError("同一像素内容不能代替对照版本、另一机位或实拍。")
        images.add(meta["rgb"])
        if role == "wheel_prior":
            if meta["pixels"] != comparison["recipe"]["pixels"]:
                raise ValueError("轮区基准图画幅不匹配。")
            continue
        if role not in ("reference", "prior", "anchor"):
            record = read_json(paths[role+"_job"])
            job = record["job"]
            camera = job["camera"]
            if (record["png_sha256"] != bound[role] or job["sha256_source"] != bound["model"]
                    or job["pixels"] != meta["pixels"] or not isinstance(camera, str)
                    or not camera.strip() or camera.strip() in cameras):
                raise ValueError("实渲与模型、机位或分辨率不匹配。")
            cameras.add(camera.strip())
    return comparison


BORE_KEYS = {"bore_hits", "bore_axis", "probe_sha256", "blocked_paths", "missed_ribs",
             "wrong_openings", "bore_groups", "unframed_paths"}


def bore_plans(profile):
    """Frozen stations in the two other world axes, in XYZ order, in mm."""
    probes = profile.get("bore_probes", {})
    vents = profile.get("perforated_inserts", {})
    if (not isinstance(probes, dict) or not isinstance(vents, dict)
            or probes.keys() - vents.keys() or ("bore_probes" in profile and not probes)):
        raise ValueError("孔位必须对应已选择的进气格网。")
    for plan in probes.values():
        if (not isinstance(plan, dict) or set(plan) != {"axis", "rays_mm"}
                or plan["axis"] not in ("X", "Y", "Z") or not isinstance(plan["rays_mm"], list)
                or not plan["rays_mm"]):
            raise ValueError("缺少格网孔位或检查方向。")
        seen = set()
        for row in plan["rays_mm"]:
            if (not isinstance(row, list) or len(row) != 12
                    or not all(type(v) in (float, int) and math.isfinite(v) for v in row)):
                raise ValueError("每个孔需要六组平面坐标。")
            seen.update(zip(row[::2], row[1::2]))
        if len(seen) != 6 * len(plan["rays_mm"]):
            raise ValueError("同一格网的测点不能重复。")
    return probes


def outside_rays(groups, hits):
    """Count non-blocked rays outside a unique, common enclosed passage."""
    if not isinstance(groups,list) or len(groups)!=len(hits):
        raise ValueError("缺少逐孔包围检查。")
    owners = {}
    for index, (row, mask) in enumerate(zip(groups, hits)):
        if not isinstance(row, list) or len(row) != 5:
            raise ValueError("每个孔需要五个透射位置。")
        for k, bit in zip(row, mask):
            if type(k) is not int or k < -1 or (k == -1) != (bit == "1"):
                raise ValueError("包围记录与命中路径不符。")
            if k > 0:
                if k not in owners and k != len(owners)+1:
                    raise ValueError("孔号必须按首次遇到的顺序编号。")
                owners.setdefault(k, set()).add(index)
    failed = 0
    for row in groups:
        ports = {k for k in row if k > 0}
        single = len(ports)==1 and len(owners[next(iter(ports))])==1
        failed += sum(k==0 or (k>0 and not single) for k in row)
    return failed


def verify_web(part, neighbours, plan):
    """Recount per-ray outcomes before directing a failure to assembly."""
    if part.get("neighbours") != neighbours or not isinstance(neighbours, list):
        raise ValueError("进气组件的检测组已变。")
    probed = bool(BORE_KEYS.intersection(part))
    if not part["tested"]:
        if probed or part["bad"]:
            raise ValueError("未测量的格网不能给出光路结果。")
        return
    if plan is not None or {"components","solid","self_contact"}.intersection(part):
        if (type(part.get("components")) is not int or part["components"]<1
                or type(part.get("solid")) is not bool or type(part.get("self_contact")) is not int
                or part["self_contact"]<0 or type(part.get("openings")) is not int or part["openings"]<0
                or (part["openings"] and (not part["solid"] or part["components"]!=1))
                or ((not part["openings"] or part["self_contact"]) and not part.get("defective_web"))):
            raise ValueError("格网连通性、封闭状态与孔数不符。")
    extra = faults = 0
    if plan is not None:
        probe_digest = hashlib.sha256(json.dumps(plan, sort_keys=True, allow_nan=False).encode()).hexdigest()
        if (part.get("probe_sha256") != probe_digest or part.get("bore_axis") != plan["axis"]
                or not isinstance(part.get("bore_hits"), list)
                or len(part["bore_hits"]) != len(plan["rays_mm"])):
            raise ValueError("格网孔位和方向与配置不符。")
    if probed:
        hits = part.get("bore_hits")
        stamp = part.get("probe_sha256")
        if (part.get("bore_axis") not in ("X","Y","Z") or type(part.get("openings")) is not int
                or part["openings"] < 0 or not isinstance(stamp,str) or len(stamp) != 64
                or set(stamp) - set("0123456789abcdef") or not isinstance(hits,list) or not hits
                or not all(isinstance(m,str) and len(m) == 6 and set(m) <= {"0","1"} for m in hits)):
            raise ValueError("格网射线记录不完整。")
        counts = dict(unframed_paths=outside_rays(part.get("bore_groups"), hits),
                      blocked_paths=sum(m[:5].count("1") for m in hits),
                      missed_ribs=sum(m[-1]=="0" for m in hits),
                      wrong_openings=int(len(hits) != part["openings"]))
        if any(type(part.get(k)) is not int or part[k] != v for k,v in counts.items()):
            raise ValueError("格网透射、孔壁或孔数与明细不符。")
        extra = 6 * len(hits) + 1
        faults = sum(counts.values())
    contacts = part.get("contacts")
    if (not isinstance(contacts, dict) or set(contacts) != set(neighbours)
            or any(type(count) is not int or count < 0 for count in contacts.values())
            or part["tested"] != 1 + len(contacts) + extra
            or type(part.get("overlaps")) is not int or part["overlaps"] != sum(bool(n) for n in contacts.values())
            or type(part.get("defective_web")) is not int or part["defective_web"] not in (0, 1)
            or part["bad"] != part["overlaps"] + part["defective_web"] + faults):
        raise ValueError("进气组件的交叉计数不匹配。")


def verify_profile(report, bound, paths, case):
    vents = report["checks"].get("vent_fit",{}).get("objects",{})
    measured = {k for k, v in vents.items() if BORE_KEYS.intersection(v)}
    if "profile_sha256" not in report:
        if measured:
            raise ValueError("孔位实测记录缺少检测配置。")
        return
    if bound.get("profile") != report["profile_sha256"]:
        raise ValueError("检测配置缺失或不匹配。")
    profile = read_json(paths["profile"])
    if any(profile.get(k, case[k]) != case[k] for k in ("asset", "motion")):
        raise ValueError("配置的资产种类或运动范围已变。")
    if sorted(profile.get("focus", [])) != sorted(case.get("focus", [])):
        raise ValueError("配置专项已变。")
    checks = report["checks"]
    expected = {"surface": profile.get("surfaces"), "seat_contact": profile.get("contact_pairs"),
                "vent_fit": profile.get("perforated_inserts"),
                "specular": profile.get("specular_patches"),
                "clearcoat": profile.get("coated_panels"),
                "livery": profile.get("painted_bands"),
                "reflection_flow": profile.get("continuous_spans"),
                "wheel_fit": [f"{i+1}. {a} ↔ {b}" for i,(a,b) in enumerate(profile.get("wheel_pairs", []))],
                "trim_fit": [f"{i+1}. {a} ↔ {b}" for i,(a,b) in enumerate(profile.get("trim_pairs", []))]}
    for key, names in expected.items():
        if names and set(names) != set(checks.get(key, {}).get("objects", {})):
            raise ValueError(f"{key} 检查范围与配置不一致。")
    for name, plan in profile.get("painted_bands", {}).items():
        part = checks["livery"]["objects"][name]
        if any(part.get(k)!=v for k,v in plan.items()) or part["tested"] not in (0,1):
            raise ValueError("彩绘测量与声明的面、属性或宽度不符。")
        if part["tested"] and (type(part.get("missing_paint")) is not int or part["bad"] != part["missing_paint"]):
            raise ValueError("彩绘检查计数不匹配。")
        if part["tested"] and not part["bad"]:
            width = part.get("measured_max_mm")
            if (type(part.get("crossings")) is not int or part["crossings"]<=0
                    or type(width) not in (int,float)
                    or not math.isclose(width, plan["width_mm"],rel_tol=8*2.**-23)):
                raise ValueError("彩绘缺少可复核的中线或宽度。")
            if report.get("capabilities", {}).get("livery") == "surface-chart-v2":
                full = part.get("full_width_samples")
                if type(full) is not int or not 0 < full <= part["crossings"]:
                    raise ValueError("彩绘的中线全宽采样数无效。")
    verify_optical_report(profile.get("specular_patches", {}), checks)
    for name, probe in profile.get("continuous_spans", {}).items():
        sample = checks["reflection_flow"]["objects"][name]
        if sample.get("mesh") != probe["mesh"] or sample["tested"] not in (0, probe["count"]):
            raise ValueError("蒙皮截面测量不完整。")
    probes = bore_plans(profile)
    if measured - probes.keys():
        raise ValueError("格网测点未列入配置。")
    for name, neighbours in profile.get("perforated_inserts", {}).items():
        part = vents[name]
        verify_web(part, neighbours, probes.get(name))
    hosts = checks.get("seat_contact", {}).get("objects", {})
    for curve, host in profile.get("contact_pairs", {}).items():
        if hosts[curve].get("host") != host:
            raise ValueError("缝线与宿主不符。")


def load_case(case_path: Path) -> Request:
    """Read data only. Refuse to combine reports across revisions or across different shots."""
    case = read_json(case_path)
    if "wheel_samples" in case:
        raise ValueError("命令行须通过 files.wheel_samples 提供路径和文件摘要。")
    if "retention" in case:
        raise ValueError("命令行须通过 files.retention 提供路径和文件摘要。")
    details = detail_scope(case)
    root = case_path.parent
    bound, paths = {}, {}
    for name, info in case["files"].items():
        path = root / info["path"]
        if not path.is_file() or not path.stat().st_size or digest(path) != info["sha256"]:
            raise ValueError(f"{name} 与记录的文件摘要不符")
        bound[name], paths[name] = info["sha256"], path
    model = bound["model"]
    observations: dict[str, list[dict]] = {}
    if not isinstance(case["reports"], list):
        raise ValueError("检查记录需要为列表。")
    seen = set()
    has_profile_report = False
    for item in case["reports"]:
        if item["sha256"] in seen:
            raise ValueError("同一份报告被重复计入。")
        seen.add(item["sha256"])
        record = root / item["path"]
        if not record.is_file() or digest(record) != item["sha256"]:
            raise ValueError(f"检查记录已改变 {record.name}")
        report = read_json(record)
        verify_profile(report, bound, paths, case)
        has_profile_report |= "profile_sha256" in report
        inputs = report["inputs"]
        if inputs.get("model") != model or any(k not in bound or bound[k] != v for k, v in inputs.items()):
            raise ValueError(f"{record.name} 混用了其他模型或图像版本。")
        for key, row in report["checks"].items():
            if case.get("followup"):
                helper("followup").require_static(row)
            must = REQUIRES.get(key, ())
            if "detail" in row:
                name = canonical_detail(row["detail"])
                if name not in details or BOOK["fieldwork"][name]["rule"] != key:
                    raise ValueError(f"{key} 与近景专项不对应。")
                views = BOOK["fieldwork"][name]["views"]
                must = (*must, *views, *(role + "_job" for role in views))
            if any(k not in inputs for k in must):
                raise ValueError(f"{key} 缺少关联的原件 {must}")
            if key == "views" and inputs["main"] == inputs["alternate"]:
                raise ValueError("不能把相同画面当两个机位。")
            observations.setdefault(key, []).append(dict(row, report=record.name))
            # Preserve faults from earlier scans while exposing missing coverage.
            required = {"portable": "external+camera", "clearcoat": "active+slots+reroute",
                        "reflection_flow": "local-chord", "specular": "normal-ray-v1",
                        "livery": "surface-chart-v2"}.get(key)
            if ("profile_sha256" in report and required
                    and report.get("capabilities", {}).get(key) != required):
                observations[key].append(dict(tested=0, bad=0, report=record.name,
                                              note=f"旧检测未覆盖 {required}，需要重新检查。"))
    old = verify_lineage(case, bound, paths)
    extra = {}
    historical_prior = None
    if case.get("followup"):
        if bound.get("retention") in seen:
            raise ValueError("跨版保留报告不能重复计为当前模型的检查。")
        historical_prior = old["files"]["prior"]["sha256"]
        attachments = set()
        extra.update(followup=True, retention=helper("followup").load_retention(bound, paths, read_json, attachments))
    elif LEGACY_WHEEL.intersection(paths):
        if case["asset"] != "car":
            raise ValueError("轮区实拍对照仅适用于汽车。")
        extra["wheel_samples"] = wheel_tools().load_samples(bound, paths, old, read_json)
    samples = verify_media(bound, paths, details, extra.get("wheel_samples"), historical_prior)
    if case.get("followup"):
        # The frame digests were rechecked in verify_media. Recheck all comparison
        # sources after decoding before giving the measurements in-process provenance.
        attachments.update(("model", "anchor_model", "prior_model", "anchor_case", "swatches",
                            "prior_job", "anchor_job", "main_job", "retention"))
        for name in sorted(attachments):
            if name in paths and digest(paths[name]) != bound[name]:
                raise ValueError(f"{name} 在检查期间变化。")
        extra["wheel_samples"] = _DecodedSamples(samples.pop("wheel_samples"), model, "shared")
        extra["wheel_pixels_checked"] = True
        samples = _DecodedSamples(samples, model, "body")
    elif "wheel_samples" in extra:
        extra["wheel_pixels_checked"] = samples.pop("wheel_pixels_checked", False)
        if extra["wheel_pixels_checked"]:
            extra["wheel_samples"] = _DecodedSamples(extra["wheel_samples"], model, "legacy")
        # The decoder rechecks the images. Recheck the remaining wheel evidence
        # as well, in case a model or its report changed during the decode.
        images = {"reference", "wheel_prior", "anchor", "main"}
        for name in sorted((wheel_tools().INPUTS | {"wheel_samples"}) - images):
            if digest(paths[name]) != bound[name]:
                raise ValueError(f"{name} 在检查期间变化。")
    config = read_json(paths["profile"]) if "profile" in paths else {}
    if bore_plans(config) and not has_profile_report:
        observations.setdefault("vent_fit", []).append(dict(tested=0, bad=0, note="缺少对应测站的孔内及孔壁记录。"))
    if config.get("painted_bands"):
        # Absence of a report is missing evidence when the job requested a band.
        observations.setdefault("livery", [])
    return Request(photo_samples=samples, details=details, asset=case["asset"], motion=case["motion"], model_sha256=model,
                   observations=observations, focus=case.get("focus", []), **extra)


def read_cards(db: Path) -> dict[str, str]:
    if not db.is_file():
        return {}
    con = sqlite3.connect(db.resolve().as_uri()+"?mode=ro", uri=True)
    try:
        con.execute("PRAGMA query_only=ON")
        con.execute("PRAGMA trusted_schema=OFF")
        return dict(con.execute("SELECT id, record FROM cards"))
    finally:
        con.close()


def lookup(rules: dict, cards: dict[str, str] | None, asset: str) -> dict:
    """Read the curated local library as reference data. It never supplies pass/fail counts."""
    cards = cards or {}
    reading = {key: list(rule["source"]) for key, rule in rules.items()}
    if asset == "car":
        for feature in BOOK["fieldwork"].values():
            reading[feature["rule"]].extend(feature["source"])
    # A card named <rule>.<asset> is only actionable for that asset.
    # Other domains remain references even when their example mentions the same rule.
    all_ids = set(BOOK["resources"])
    all_ids.update(f"{rule}.{kind}" for rule in BOOK["lessons"] for kind in ASSETS)
    for key, ids in reading.items():
        ids.extend(f"{key}.{kind}" for kind in ASSETS if f"{key}.{kind}" in cards)
    wanted = {code for ids in reading.values() for code in ids}
    refs = {k: BOOK["resources"][k] for k in sorted(wanted) if k in BOOK["resources"]}
    status = "loaded" if cards else "absent"
    material = {k: json.loads(cards[k]) for k in sorted(wanted & cards.keys())}
    refs.update({k: v["title"] for k, v in material.items()})
    direct = {key: [code for code in ids if code in material
                    and (code in BOOK["resources"] or code == f"{key}.{asset}")]
              for key, ids in reading.items()}
    background = {key: [code for code in ids if code in material and code not in direct[key]]
                  for key, ids in reading.items()}
    guidance = {key: [dict(id=code, title=material[code]["title"],
                           method=material[code].get("method") or material[code]["answer"],
                           limit=material[code].get("limit", ""),
                           sources=material[code].get("sources", []))
                      for code in ids] for key, ids in direct.items()}
    library = dict(status=status, total=len(cards), routed=len(all_ids & cards.keys()),
                   selected=len(material), unmapped=sorted(cards.keys()-all_ids),
                   missing=sorted(wanted-cards.keys()) if cards else [])
    return dict(references=refs, reading=reading, guidance=guidance, background=background, library=library,
                unavailable=sorted(wanted-refs.keys()))


def optical_measurement(v):
    def hexdigest(x):
        return isinstance(x, str) and len(x)==64 and all(c in "0123456789abcdef" for c in x)
    return (isinstance(v,dict) and set(v)=={"pairs","triples","mask","pose","peak_deg","rms"}
            and all(hexdigest(v[k]) for k in ("pose","mask"))
            and all(type(v[k]) is int and v[k]>0 for k in ("pairs","triples"))
            and all(type(v[k]) in (int,float) and math.isfinite(v[k]) and v[k]>=0
                    for k in ("peak_deg","rms"))
            and v["peak_deg"]<=180. and v["rms"]<=4.)


SWEEP_METRICS = ("mean_back_deg", "worst_back_deg", "peak_deg", "rms_deg")


def check_sweep(spec):
    cfg = spec["sweep"]
    if (not isinstance(cfg, dict) or set(cfg) != {"shape","cols","rows","slope"}
            or set(spec) - {"mesh","sweep","prior"} or not isinstance(spec.get("mesh"), str)
            or not spec["mesh"].strip() or cfg["slope"] not in ("decreasing","increasing")):
        raise ValueError("镜面截线需要目标板件、网格尺寸、行列范围及斜率方向。")
    for key in ("shape","cols","rows"):
        x = cfg[key]
        if not isinstance(x, list) or len(x) != 2 or any(type(k) is not int for k in x):
            raise ValueError("镜面截线的行列参数需要两个整数。")
    nr,nc = cfg["shape"]
    a,b = cfg["rows"]
    c,d = cfg["cols"]
    if not (0 <= a < b <= nr and b - a >= 3 and 0 <= c < d <= nc):
        raise ValueError("镜面截线越界或缺少相邻测站。")
    if "prior" in spec:
        prior = spec["prior"]
        if not sweep_measurement(prior) or any(prior[k] <= 0 for k in SWEEP_METRICS):
            raise ValueError("镜面截线的对照必须来自有回摆的同一组测站。")


def sweep_measurement(row, cfg=None):
    if (not isinstance(row, dict) or set(row) != {"strips","turns","stations",*SWEEP_METRICS}
            or any(type(row[k]) is not int or row[k] < 1 for k in ("strips","turns"))
            or row["turns"] % row["strips"]):
        return False
    k = row["turns"] // row["strips"]
    if cfg and (row["strips"] != cfg["cols"][1]-cfg["cols"][0]
                or k != cfg["rows"][1]-cfg["rows"][0]-2):
        return False
    return (isinstance(row["stations"], str) and len(row["stations"]) == 64
            and all(x in "0123456789abcdef" for x in row["stations"])
            and all(type(row[m]) in (int,float) and math.isfinite(row[m]) and row[m] >= 0
                    for m in SWEEP_METRICS)
            and row["mean_back_deg"] <= row["worst_back_deg"] + 1.e-10 <= k*180. + 1.e-9
            and row["rms_deg"] <= row["peak_deg"] + 1.e-10 <= 180. + 1.e-9)


def verify_sweep(spec, row):
    if row.get("mesh") != spec["mesh"] or row.get("sweep") != spec["sweep"]:
        raise ValueError("镜面截线配置已变。")
    if not row["tested"]:
        return
    measured, prior = row.get("measurement"), spec.get("prior")
    if (row["tested"] != 1 or not prior or not sweep_measurement(measured, spec["sweep"])
            or any(measured[k] != prior[k] for k in ("stations", "strips", "turns"))):
        raise ValueError("镜面截线的测站不匹配。")
    failed = int(any(measured[k] >= prior[k] for k in SWEEP_METRICS))
    if row["bad"] != failed or row.get("reverse_turn") != failed:
        raise ValueError("镜面截线的回摆、峰值或均方根与记录不符。")


def check_ridge(spec):
    """A row or column may only reverse height outside this declared interval."""
    cfg = spec["ridge"]
    if (set(spec) != {"mesh", "ridge"} or not isinstance(spec["mesh"], str)
            or not spec["mesh"].strip() or not isinstance(cfg, dict)
            or set(cfg) != {"shape", "rows", "cols", "walk", "along", "rise"}
            or cfg["walk"] not in ("cols", "rows")):
        raise ValueError("脊线需要目标板件、规则控制网格和前进方向。")
    axes = ("+X", "-X", "+Y", "-Y", "+Z", "-Z")
    if (cfg["along"] not in axes or cfg["rise"] not in axes
            or cfg["along"][1] == cfg["rise"][1]):
        raise ValueError("脊线测站和高度应沿不同的带符号世界轴。")
    for key in ("shape", "rows", "cols"):
        pair = cfg[key]
        if not isinstance(pair, list) or len(pair) != 2 or any(type(n) is not int for n in pair):
            raise ValueError("脊线行列范围需要两个整数。")
    for key, limit in zip(("rows", "cols"), cfg["shape"]):
        lo, hi = cfg[key]
        if not (0 <= lo < hi <= limit and hi - lo >= (3 if key == cfg["walk"] else 2)):
            raise ValueError("至少两根相邻脊线，每根至少三个测站，且不能越界。")


def verify_ridge(spec, row):
    """Recompute drop from the complete directed profile, including the two ends."""
    row_spec = {k: row.get(k) for k in ("mesh", "ridge")}
    check_ridge(row_spec)
    if spec is not None and row_spec != spec:
        raise ValueError("脊线配置已变。")
    if not row["tested"]:
        if row.get("profiles") or row["bad"] or row.get("ridge_drop"):
            raise ValueError("脊线观测与未测状态冲突。")
        return
    cfg = row_spec["ridge"]
    step = cfg["walk"]
    span = "rows" if step == "cols" else "cols"
    first, stop = cfg[span]
    stations = cfg[step][1] - cfg[step][0]
    profiles = row.get("profiles")
    if (not isinstance(profiles, list) or len(profiles) != stop - first
            or row["tested"] != len(profiles)):
        raise ValueError("缺少脊线或跨板重复计数。")
    failed = 0
    for index, line in enumerate(profiles, first):
        if (not isinstance(line, dict) or type(line.get("index")) is not int
                or line["index"] != index):
            raise ValueError("脊线测站的序号不符。")
        for field in ("u_mm", "height_mm"):
            samples = line.get(field)
            if (not isinstance(samples, list) or len(samples) != stations
                    or not all(type(n) in (float, int) and math.isfinite(n) for n in samples)):
                raise ValueError("脊线读数不完整。")
        u, z = line["u_mm"], line["height_mm"]
        if any(b <= a for a,b in zip(u, u[1:])):
            raise ValueError("脊线测站先后顺序不符。")
        drop = math.fsum(max(0., a-b) for a,b in zip(z, z[1:]))
        if (type(line.get("reverse_mm")) not in (int, float)
                or not math.isfinite(line["reverse_mm"]) or drop != line["reverse_mm"]):
            raise ValueError("脊线回落量与坐标不符。")
        failed += int(drop > 0)
    if (row["bad"] != failed or type(row.get("ridge_drop")) is not int
            or row["ridge_drop"] != failed):
        raise ValueError("脊线退回计数与坐标不符。")


def check_optics(patches):
    if not isinstance(patches, dict):
        raise ValueError("镜面检验要按区域配置。")
    for key, patch in patches.items():
        if isinstance(key, str) and key.strip() and isinstance(patch, dict) and "ridge" in patch:
            check_ridge(patch)
            continue
        if isinstance(key, str) and key.strip() and isinstance(patch, dict) and "sweep" in patch:
            check_sweep(patch)
            continue
        if (not isinstance(key, str) or not key.strip() or not isinstance(patch, dict)
                or set(patch) - {"box","mesh","prior"}
                or not isinstance(patch.get("mesh"), str) or not patch["mesh"].strip()
                or not isinstance(patch.get("box"), list) or len(patch["box"])!=4
                or any(type(x) is not int or x<0 for x in patch["box"])
                or "prior" in patch and not optical_measurement(patch["prior"])):
            raise ValueError("镜面检测的窗口、目标或基准数据无效。")
        x,y,r,b=patch["box"]
        if min(r-x,b-y)<3:
            raise ValueError("镜面比较需要横纵方向各至少三个连续像素。")


def verify_optical_report(patches, checks):
    check_optics(patches)
    for name, spec in patches.items():
        result = checks["specular"]["objects"][name]
        if "ridge" in spec:
            verify_ridge(spec, result)
            continue
        if "sweep" in spec:
            verify_sweep(spec, result)
            continue
        if any(result.get(k) != spec[k] for k in ("mesh","box")):
            raise ValueError("镜面区域或零件有变化。")
        if not result["tested"]:
            continue
        prior, actual = spec.get("prior"), result.get("measurement")
        if (not prior or result["tested"]!=1 or not optical_measurement(actual)
                or any(actual[k]!=prior[k] for k in ("pairs","triples","mask","pose"))):
            raise ValueError("镜面基准或相机与命中范围不符。")
        failure = int(any(actual[k]>=prior[k] for k in ("peak_deg","rms")))
        if result["bad"]!=failure or result.get("crease")!=failure:
            raise ValueError("镜面比较的转角或二阶差分与诊断不符。")


def validate_spans(spans):
    """A linear probe grid in Blender world metres, on one declared continuous panel."""
    if not isinstance(spans, dict):
        raise ValueError("连续面检测需要分组。")
    def number(v):
        return type(v) in (int, float) and math.isfinite(v)
    fields = ("origin", "ray", "across", "step")
    for label, section in spans.items():
        if (not isinstance(label, str) or not label.strip() or not isinstance(section, dict)
                or set(section) != {*fields, "mesh", "count", "epsilon_mm"}
                or not isinstance(section["mesh"], str) or not section["mesh"].strip()
                or type(section["count"]) is not int or section["count"] <= 0
                or not number(section["epsilon_mm"]) or section["epsilon_mm"] < 0
                or not all(isinstance(section[k], list) and len(section[k]) == 3
                           and all(map(number, section[k])) for k in fields)):
            raise ValueError("无效的截面检测配置。")
        ray, step, across = (section[k] for k in ("ray", "step", "across"))
        # Reject degenerate grids that would repeatedly sample just one line.
        volume = sum(ray[k]*(step[k-2]*across[k-1] - step[k-1]*across[k-2]) for k in range(3))
        if not volume or not math.isfinite(volume):
            raise ValueError("射线和两个采样方向应张成三维空间。")


def inspect_model(model: Path, profile: Path, out: Path) -> Path:
    """Run the bundled reader on an explicit local file. No model scripts, no save."""
    model, profile = model.resolve(strict=True), profile.resolve(strict=True)
    spec = read_json(profile)
    selectors = {"surfaces", "coated_panels", "wheel_pairs", "trim_pairs", "specular_patches", "contact_pairs", "stitch_curves", "continuous_spans", "perforated_inserts", "bore_probes", "painted_bands"}
    bore_plans(spec)
    validate_spans(spec.get("continuous_spans", {}))
    check_optics(spec.get("specular_patches", {}))
    if (model.suffix.lower() != ".blend" or not model.is_file() or not model.stat().st_size
            or spec.get("asset") not in ASSETS or type(spec.get("motion")) is not bool
            or set(spec) - selectors - {"asset", "motion", "focus"}
            or not isinstance(spec.get("focus", []), list) or set(spec.get("focus", []))-set(FOCUS)
            or not any(spec.get(k) for k in selectors)):
        raise ValueError("需要本地 .blend 和包含 asset、motion、非空对象名清单的检查配置。")
    if spec["asset"] != "car" and any(spec.get(k) for k in selectors-{"surfaces"}):
        raise ValueError("车辆专用检查只用于 car。")
    contacts = spec.get("contact_pairs", {})
    def name(n):
        return isinstance(n, str) and bool(n.strip())
    bands = spec.get("painted_bands", {})
    if not isinstance(bands, dict):
        raise ValueError("彩绘检查需要按车身板件配置。")
    for part, param in bands.items():
        if (not name(part) or not isinstance(param, dict) or set(param)!={"attribute","width_mm"}
                or not name(param["attribute"]) or type(param["width_mm"]) not in (int,float)
                or not math.isfinite(param["width_mm"]) or param["width_mm"] <= 0):
            raise ValueError("每块彩绘面需要属性名和正的标称宽度（毫米）。")
    vents = spec.get("perforated_inserts", {})
    if not isinstance(vents, dict):
        raise ValueError("进气组件需要列出相邻对象。")
    seen = set()
    for obj, neighbours in vents.items():
        if not name(obj) or not isinstance(neighbours, list) or not all(map(name, neighbours)):
            raise ValueError("进气组件名称或相邻件无效。")
        for other in neighbours:
            pair = tuple(sorted((obj, other)))
            if obj == other or pair in seen:
                raise ValueError("不能对同一进气组件自身或同一对重复检查。")
            seen.add(pair)
    if not isinstance(contacts, dict) or not all(name(c) and name(h) for c, h in contacts.items()):
        raise ValueError("无效的装配接触点。")
    for key in ("wheel_pairs", "trim_pairs"):
        pairs = spec.get(key, [])
        if (not isinstance(pairs, list)
                or not all(isinstance(v, list) and len(v) == 2 and all(map(name, v)) and v[0]!=v[1] for v in pairs)
                or len({tuple(sorted(v)) for v in pairs}) != len(pairs)):
            raise ValueError("无效或重复的装配检查对象。")
    for key in ("surfaces", "stitch_curves", "coated_panels"):
        values = spec.get(key, [])
        if not isinstance(values, list) or not all(map(name, values)) or len(set(values)) != len(values):
            raise ValueError(f"对象名缺失或重复 {key}")
    if not set(spec.get("stitch_curves", [])) <= contacts.keys():
        raise ValueError("针脚没有声明宿主。")
    reader = HERE / "inspect_blend.py"
    binary = shutil.which("blender")
    if not binary:
        raise ValueError("未在 PATH 找到 blender。")
    if out.is_symlink():
        raise ValueError("输出须为新目录。")
    out = out.resolve()
    def file_info(path):
        return dict(path=os.path.relpath(path, out), sha256=digest(path))
    files = {"model": file_info(model), "profile": file_info(profile)}
    reader_version = digest(reader)
    out.mkdir(mode=0o700, exist_ok=False)
    report = out/"inspection.json"
    with (out/"blender.log").open("xb") as log:
        run = subprocess.run([binary, "-b", "--factory-startup", "--offline-mode", "-t", "6", "-Y",
                              "--python-exit-code", "1", "-P", reader, "--", model, profile, report],
                             stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, timeout=900)
    if run.returncode != 0:
        raise ValueError(f"Blender 检查中断，未生成可用结论。详见 {out / 'blender.log'}")
    verified = read_json(report)
    if (verified["profile_sha256"] != files["profile"]["sha256"]
            or verified["tool_sha256"] != reader_version):
        raise ValueError("检查期间脚本或配置已变化。")
    manifest = dict(asset=spec["asset"], motion=spec["motion"], focus=spec.get("focus", []), files=files, reports=[file_info(report)])
    with (out/"case.json").open("x", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    return out/"case.json"


def main() -> int:
    p = argparse.ArgumentParser(description="Blender 建模检查与返工。只读本地证据。",allow_abbrev=False)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--asset", choices=ASSETS, help="只列出检查顺序与对应办法")
    src.add_argument("--case", type=Path, help="核对版本后按观测走检查与返工分支")
    src.add_argument("--inspect", type=Path, help="后台只读检查指定 .blend，不运行文件内置脚本")
    p.add_argument("--profile", type=Path, help="检查对象和资产类别 JSON")
    p.add_argument("--out", type=Path, help="新建测量目录，留存日志、报告和 case.json")
    p.add_argument("--motion", action="store_true", help="与 --asset 一起加入运动检查")
    p.add_argument("--focus", nargs="+", choices=FOCUS, default=[], help="只选当前作品需要的专项")
    p.add_argument("--check", action="store_true", help="除待目视复核外返回非零")
    p.add_argument("--json", action="store_true")
    p.add_argument("--rag", type=Path, help="可选的只读 SQLite 提示库")
    args = p.parse_args()
    if (args.motion or args.focus) and not args.asset:
        p.error("动作与专项由证据或检查配置指定。")
    if args.inspect and not (args.profile and args.out):
        p.error("--inspect 需要同时提供 --profile 和 --out。")
    if not args.inspect and (args.profile or args.out):
        p.error("--profile 和 --out 只能配合 --inspect。")
    try:
        case = inspect_model(args.inspect, args.profile, args.out) if args.inspect else args.case
        data = load_case(case) if case else Request(asset=args.asset, motion=args.motion, focus=args.focus)
        data["cards"] = read_cards(args.rag) if args.rag else {}
        result = graph.invoke(data)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, sqlite3.Error, subprocess.TimeoutExpired) as exc:
        p.error(str(exc))
    if args.json:
        print(json.dumps(result,ensure_ascii=False,indent=2))
    else:
        print(" → ".join(result["route"]))
        print(result["next_step"])
        for detail in result["diagnosis"][1:]:
            print(" · ".join(detail["objects"][:3]) + "。" + detail["instruction"])
        for stage in result["pipeline"]:
            for key, rule in result["rules"].items():
                if rule["stage"] != stage:
                    continue
                if key in result["unrequested"]:
                    print(f'[未指定] {key}  {rule["inspect"]}')
                    continue
                actions = [a for a in result["actions"] if a["key"] == key]
                if not actions:
                    label = "计划" if result["decision"] == "plan" else "已查"
                    print(f'[{label}] {key}  {rule["inspect"]}')
                for action in actions:
                    label = "返工" if action["kind"] == "repair" else "待查"
                    print(f'[{label}] {key}  {rule["inspect"]}')
                    if action["objects"]:
                        print("  " + "、".join(action["objects"]))
                    if action["instruction"] != rule["repair"]:
                        print("  " + action["instruction"])
                if key in result["failed"] or result["decision"] == "plan":
                    print("  "+rule["repair"])
                    print("  "+" · ".join(rule["source"]))
        if result["decision"] == "plan":
            for k, feature in result["fieldwork"].items():
                subjects = "、".join(feature["labels"]) or feature["rule"]
                print(f'[{k}] {subjects}  需核对 {"、".join(feature["views"])}')
                print("  " + feature["repair"] + feature["check"])
                print("  " + " · ".join(feature["source"]))
        if result["comparison"]:
            comp = result["comparison"]
            history = "targets" in comp
            if history:
                print(f'同机位对照，基准 → 上版 → 当前，曝光 {comp["prior_ev"]:+.3f} → '
                      f'{comp["anchor_ev"]:+.3f} → {comp["main_ev"]:+.3f} EV。' + comp["note"])
                if "recovered" in comp:
                    print("严格改善", "、".join(comp["recovered"]) or "无")
                unresolved_title = "待返工" if "recovered" in comp else "仍低于基准"
                for name,title in (("targets","上版退步"),("unresolved",unresolved_title),
                                   ("ties","追平基准"),("new_regressions","新增退步"),
                                   ("weaker_than_anchor","较上版偏差增大")):
                    print(title,"、".join(comp[name]) or "无")
            else:
                print(f'同机位对照，曝光 {comp["prior_ev"]:+.3f} → {comp["main_ev"]:+.3f} EV。'+comp["note"])
            names = comp["attention"] + [n for n in comp["regions"] if n not in comp["attention"]]
            for label in names:
                row = comp["regions"][label]
                unit = "高亮占比" if row["metric"] == "bright_fraction" else "RGB"
                if row["metric"] == "luma_percentile":
                    unit = f'亮度 P{row["percentile"]:g}'
                status = "优先看" if row["delta"] > 0 else "对照"
                if "recovered" in comp:
                    if label in comp["unresolved"] or label in comp["new_regressions"]:
                        status = "返工"
                    elif label in comp["recovered"]:
                        status = "已改善"
                    elif label in comp["weaker_than_anchor"]:
                        status = "复看"
                mid = f'{row["anchor_error"]:.4f} → ' if history else ""
                print(f'[{status}] {label}  {unit} 偏差 {row["prior_error"]:.4f} → {mid}{row["main_error"]:.4f}  {row["inspect"]}')
                if "optics" in row:
                    optics = row["optics"]
                    print(f'  {optics["control"]} · {optics["dominant"]} {optics["signed"]:+.3f} · '
                          f'复拍 {optics["return_view"]} · 联查 {"、".join(optics["watch"])}')
        if result["wheel_comparison"]:
            for line in wheel_tools().summary(result["wheel_comparison"]):
                print(line)
        if result["retention_review"]:
            review = result["retention_review"]
            for key, title in (("wheel", "轮组"), ("seat_contact", "内饰")):
                row = review["checks"].get(key)
                status = "返工" if key in review["failed"] else "待查" if key in review["missing"] else "已查"
                print(f'[{status}] 跨版保留 {title}', row["note"] if row else "缺少逐件对照记录")
        lib = result["library"]
        if lib["status"] == "loaded":
            print(f'本次关联 {lib["selected"]} 张知识卡，已归类 {lib["routed"]}/{lib["total"]} 张。')
        if result["unavailable"]:
            print("可选知识库未检索到",", ".join(result["unavailable"]))
    return int(args.check and result["decision"] != "review")


if __name__ == "__main__":
    raise SystemExit(main())
