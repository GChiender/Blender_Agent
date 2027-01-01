"""Compare two delivered revisions without counting static checks as preservation."""

import hashlib
import json
import math
import re
from pathlib import Path


# The archived files carry public numeric observations, no file locations from a case.
ARCHIVE = Path(__file__).resolve().parents[1] / "studies" / "phantom-parade"
HISTORY = {
    "exterior": "ff5551c09711312fec48c73e7d1576bce69188c52c54257d8214f56c77b4e11e",
    "readings": "7c5e3fd20d06a588d19c4e125b016d45e56d8f793800ded9e6b39bada0dfc073",
}
# This sealed case binds Touring, Parade, the photograph and the original D1
# recipe. A matching resolution alone does not authorize using the bundled grid.
REGISTERED_CASE = "efdb2f6c4a529bb08a714d57879c4add4d4f098436541e3f40fe51bb8e7da88a"
# Cross-version observations use the same workstations and close-up instructions.
RETENTION = {"wheel": "tyre", "seat_contact": "salon"}
RETENTION_BASE = "39cb486c1e24af50bd62f611c37ddaf2c19cb25fa74bbb878c94764111ae7633"
# A public replay carries only object counts and the canonical digest of each
# [group inventory, evaluated measurements] pair from the sealed assembly.
GROUPS = {
    "wheel": {
        "wheels": (336, "bebe7d55b1b7b4fb58d01af8a69c1a2041e1a5b2ab8c2d224e2ae5547c074c1e"),
    },
    "seat_contact": {
        "cabin": (1243, "59a450e3edb9817da608b61e4bb0b893d5bf1654deb3517046d01b06734e23e7"),
        "door_trim": (234, "7409ca51f619757a62aee7ebf7989d83cbb906bcbb02b22f39adc6d4d4044e1c"),
    },
}


def digest(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def history(name, samples, *, decoded=False):
    """Validate every supplied historical reading. Absences are handled by the graph."""
    old = json.loads((ARCHIVE / (name + ".json")).read_text(encoding="utf-8"))
    if digest(old) != HISTORY[name]:
        raise ValueError(f"封存的同机位读数已改变 {name}")
    for role, previous in (("reference", "reference"), ("prior", "anchor"), ("anchor", "main")):
        group = samples.get(role, {})
        if not isinstance(group, dict) or group.keys() - old[previous].keys():
            raise ValueError(f"复验历史分区无效 {role}")
        for label, actual in group.items():
            saved = old[previous][label]
            if decoded and name == "readings":
                # Reproducing the archived wheel probe can introduce round-off.
                # Only the internal decoder gets this allowance, never the score.
                if len(actual) == len(saved) and all(abs(a-b) <= 1e-9 for a,b in zip(actual, saved)):
                    continue
            if actual != saved:
                raise ValueError(f"复验历史读数变化 {role} {label}")
    return old


def body_scope(samples):
    old = history("exterior", samples)
    fixed = old["recipe"]
    recipe = samples.get("recipe", {})
    labels = fixed["regions"]
    declared = recipe.get("regions", {})
    main = samples.get("main", {})
    if (not isinstance(declared, dict) or declared.keys() - labels.keys()
            or not isinstance(main, dict) or main.keys() - labels.keys()):
        raise ValueError("整车复验分区不匹配。")
    missing_meta = []
    for key in ("camera", "pixels"):
        if key not in recipe:
            missing_meta.append(key)
        elif digest(recipe[key]) != digest(fixed[key]):
            raise ValueError(f"复验机位或画幅不匹配 {key}")
    for key in ("main_ev", "anchor_ev", "prior_ev"):
        if key not in samples:
            missing_meta.append(key)
        elif samples[key] != old["anchor_ev"]:
            raise ValueError(f"复验曝光不匹配 {key}")

    def error(value, ref):
        return math.dist(value, ref) if isinstance(ref, list) else abs(value - ref)

    missing, targets = {}, []
    for label, spec in labels.items():
        if label in declared and digest(declared[label]) != digest(spec):
            raise ValueError(f"复验取样定义变化 {label}")
        absent = missing_meta + (["recipe"] if label not in declared else [])
        absent.extend(role for role in ("reference", "prior", "anchor", "main")
                      if label not in samples.get(role, {}))
        if absent:
            missing[label] = absent
        ref = old["reference"][label]
        if error(old["main"][label], ref) > error(old["anchor"][label], ref):
            targets.append(label)
    return fixed, missing, targets


def trace(label, row, field):
    """Describe the source of an exterior reflection. Never auto-fit a shader."""
    hint = field.get("optics", {}).get(label)
    if not hint:
        return
    if row["metric"] == "median_rgb":
        difference = [x - y for x, y in zip(row["main"], row["reference"])]
        channel = max(range(3), key=lambda i: abs(difference[i]))
        dominant, signed = "RGB"[channel], difference[channel]
    else:
        dominant = "P" + str(row["percentile"]) if "percentile" in row else "fraction"
        signed = row["main"] - row["reference"]
    row["optics"] = dict(hint, dominant=dominant, signed=signed)
    row["method"] = hint["control"] + "。" + hint["method"] + "交叉检查" + "、".join(hint["watch"]) + "。"


def retention_checks(proof):
    """Export only the three measured groups from a successful saved-pose comparison."""
    if (proof.get("status") != "pass" or any(type(proof.get(k)) is not int or proof[k] != 0
            for k in ("blocked", "unexpected", "missing"))):
        raise ValueError("跨版检查存在未批准的改动或证据缺口。")
    static = proof["static"]
    checks = {}
    for key, groups in GROUPS.items():
        objects = {}
        for name, expected in groups.items():
            inventory = static["groups"][name]
            probes = static["doors" if name == "door_trim" else name]
            count, fingerprint = inventory["objects"], digest([inventory, probes])
            if type(count) is not int or (count, fingerprint) != expected:
                raise ValueError(f"跨版保留件数或测量摘要变化 {name}")
            objects[name] = dict(tested=count, bad=0, sha256=fingerprint)
        parts = "轮组与接地测点" if key == "wheel" else "座舱、车门饰件与控制器"
        checks[key] = dict(scope="retention", tested=sum(row["tested"] for row in objects.values()),
                           bad=0, objects=objects,
                           note=parts + "在保存姿态与上版一致，运动及视角遮挡另查。")
    return checks


def require_static(row):
    """A reformatted or split retention row is still a cross-version observation."""
    protected = {fingerprint for groups in GROUPS.values() for _, fingerprint in groups.values()}
    if row.get("scope") == "retention" or any(
            obj.get("sha256") in protected for obj in row.get("objects", {}).values()):
        raise ValueError("不能把跨版保留组重复计作本次模型的装配检查。")


def protected_static(static):
    """Exterior editing may change scene-wide totals, never the protected subsets."""
    fields = ("camera", "frame", "wheel_parts", "protected", "protected_world_visibility_sha256", "probes_sha256")
    scenes = {name: {k: scene[k] for k in fields} for name, scene in static["scenes"].items()}
    return digest(dict(static, scenes=scenes))


def verify_proof(base, proof, bound):
    # Never follow paths embedded in a receipt. The case binds each input separately.
    old, new = base["capture"], proof["candidate"]
    code = new["native"]["returncode"]
    capture = new["observations"]["sha256"]
    if (old["model"]["sha256"] != bound["anchor_model"] or proof["original_sha256"] != bound["anchor_model"]
            or proof["original"]["sha256"] != bound["retention_base"] or new["model"]["sha256"] != bound["model"]
            or new["blender"] != old["blender"] or capture == old["observations"]["sha256"]
            or not isinstance(capture, str) or not re.fullmatch(r"[0-9a-f]{64}", capture)
            or type(code) is not int or code != 0 or type(proof["allowed_changes"]) is not int
            or proof["allowed_changes"] <= 0):
        raise ValueError("跨版保留证明的版本、模型或采集回执不匹配。")
    if protected_static(base["static"]) != protected_static(proof["static"]):
        raise ValueError("保留组的几何、材质、测点或场景记录与上版不符。")
    return retention_checks(proof)


def load_retention(bound, paths, read_json, dependencies):
    sources = {"retention_base", "retention_proof"}
    if not (sources | {"retention"}) <= paths.keys():
        return {}
    report = read_json(paths["retention"])
    inputs = report.get("inputs")
    required = sources | {"model", "anchor_model", "anchor_case"}
    if (report.keys() != {"inputs", "checks"} or not isinstance(inputs, dict)
            or not required <= inputs.keys() or bound["retention_base"] != RETENTION_BASE
            or any(k not in bound or bound[k] != v for k, v in inputs.items())):
        raise ValueError("跨版保留检查需要封存基准、比对证明、上版案例和两版模型。")
    dependencies.update(inputs)
    base = read_json(paths["retention_base"])
    proof = read_json(paths["retention_proof"])
    try:
        expected = verify_proof(base, proof, bound)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("跨版保留证明缺少测量记录。") from exc
    checks = report["checks"]
    if not isinstance(checks, dict) or any(k not in expected or digest(row) != digest(expected[k])
                                           for k, row in checks.items()):
        raise ValueError("跨版保留记录与原件复算结果不同。")
    return checks


def review(checks, incomplete):
    if not isinstance(checks, dict) or checks.keys() - RETENTION.keys():
        raise ValueError("跨版保留检查仅支持 wheel、seat_contact。")
    failed, missing = [], []
    for key in RETENTION:
        if key not in checks:
            missing.append(key)
            continue
        row = checks[key]
        if not isinstance(row, dict) or "detail" in row:
            raise ValueError(f"跨版检查须单独列分件 {key}")
        partial = incomplete(row, key)
        objects = row.get("objects", {})
        if objects.keys() != GROUPS[key].keys():
            partial = True
        for name, (count, expected) in GROUPS[key].items():
            item = objects.get(name, {})
            if item.get("tested") != count or not item.get("sha256"):
                partial = True
            elif item["sha256"] != expected and not item["bad"]:
                raise ValueError(f"跨版保留摘要不能证明该组未变 {name}")
        if partial:
            missing.append(key)
        if row["bad"]:
            failed.append(key)
    return dict(checks=checks, failed=failed, missing=missing)


def add_action(action, review, fieldwork):
    key = action["key"]
    repair = action["kind"] == "repair"
    if key not in review.get("failed" if repair else "missing", ()):
        return
    item = fieldwork[RETENTION[key]]
    parts = review["checks"].get(key, {}).get("objects", {})
    subjects = {name for name, obj in parts.items() if (obj["bad"] if repair else not obj["tested"])}
    if not repair:
        subjects.update(name for name, (count, _) in GROUPS[key].items()
                        if parts.get(name, {}).get("tested") != count or not parts[name].get("sha256"))
    method = item["repair" if repair else "check"]
    action.update(retention=True, objects=sorted(set(action["objects"]) | subjects),
                  instruction=action["instruction"] + " 对照上版逐件核实保留情况。" + method,
                  sources=list(dict.fromkeys(action["sources"] + item["source"])))
