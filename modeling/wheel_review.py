"""Compare registered tyre quantiles and front-wheel sector medians in display codes.

The broad image swatches have their own baseline. Never pool them with these
measurements or substitute a good wheel reading for physical assembly evidence.
"""
import math
import re
from statistics import median


FRONT = ("bead", "mark", "bar", "upper", "shoulder", "equator", "front_panel",
         "low_front", "low_size", "low_side", "trailing", "return")
REAR = ("rear_top", "rear_side", "rear_bottom", "rear_lower")
METAL = ("key", "spoke", "bevel", "centre")
SITES = FRONT + REAR + METAL
ROLES = ("reference", "prior", "anchor", "main")
INPUTS = {"model", "reference", "main", "main_job", "swatches", "anchor", "anchor_job",
          "anchor_model", "anchor_case", "wheel_prior", "wheel_prior_job", "wheel_prior_model",
          "wheel_calibration"}

# The shoulder and cap here are wheel regions, distinct from the body shoulder
# and the planar end caps in the general close-up catalogue.
GUIDE = {
    "bead": "前胎圈。核对轮辋压边与橡胶的贴合、窄缝阴影。",
    "mark": "前胎侧标记。对照压字根部遮挡与凸面亮度。",
    "bar": "前胎上缘肋条。核对模具肋高度和高光宽度。",
    "upper": "前轮上段。检查轮拱遮挡和上胎壁暗部，保留胎纹亮边。",
    "shoulder": "前轮胎肩。核对肩槽深度、胎肩圆角与掠射高光。",
    "equator": "前胎外缘。沿胎冠检查法线连续性与反光带宽度。",
    "front_panel": "前侧胎壁。分开检查侧壁鼓度、细纹和橡胶粗糙度。",
    "low_front": "前胎下部前缘。检查胎圈到接地区的曲率过渡与暗带。",
    "low_size": "前胎下部标识。核对字面起伏与下缘阴影。",
    "low_side": "前胎下缘。保持接地位置，核对近地阴影与鼓包。",
    "trailing": "前胎后下段。核对后缘反光和变形后文字的贴合。",
    "return": "前胎后上段。检查轮拱内返光与胎壁转折。",
    "rear_top": "后轮上段。检查拱下遮挡与肋条高光。",
    "rear_side": "后轮前侧。单独核对后轮配准和掠射亮边。",
    "rear_bottom": "后胎接地侧。保持接地点，核对下缘压扁量和地面反光。",
    "rear_lower": "后轮下段。独立核对后胎鼓度、近地返光与暗部。",
    "key": "轮圈嵌件。分扇区核对嵌件朝向和缎面反射。",
    "spoke": "轮辐亮面。逐扇区核对抛光面法线和映入的环境。",
    "bevel": "轮辋切边。检查切削斜面宽度和高光断点。",
    "centre": "轮心盖。单独核对旋纹、拉丝粗糙度及十二扇区亮暗，保持轮心朝向。",
}


def codes(values, count):
    return (isinstance(values, list) and len(values) == count
            and all(type(v) in (int, float) and 0 <= v <= 255 for v in values))


def validate(samples):
    if not isinstance(samples, dict) or samples.keys() - ROLES:
        raise ValueError("轮区数据只能按 reference、prior、anchor、main 分组。")
    for role, readings in samples.items():
        if not isinstance(readings, dict) or readings.keys() - SITES:
            raise ValueError(f"轮区名称或分组无效 {role}")
        for site, values in readings.items():
            if site in METAL:
                if not codes(values, 12):
                    raise ValueError(f"{role} {site} 需要十二扇区的亮度中位数，范围 0–255。")
            elif not codes(values, 3) or values != sorted(values):
                raise ValueError(f"{role} {site} 需要依次给出 P10、P50、P90 亮度，范围 0–255。")


def deviations(values, reference):
    return [abs(v - r) for v, r in zip(values, reference)]


def validate_shot(role, job):
    """Do not accept an absent setting or JSON boolean as an equal capture value."""
    def number(x):
        return type(x) is int or (type(x) is float and math.isfinite(x))

    pose, pixels = job.get("manual"), job.get("pixels")
    threshold, renderer = job.get("threshold"), job.get("renderer_sha256")
    if (not isinstance(pose, dict) or not pose or not all(number(v) for v in pose.values())
            or not isinstance(pixels, list) or not all(type(v) is int for v in pixels)
            or any(type(job.get(k)) is not int or job[k] <= 0 for k in ("samples_limit", "depth"))
            or not number(threshold) or threshold < 0
            or not isinstance(renderer, str) or not re.fullmatch("[0-9a-f]{64}", renderer)):
        raise ValueError(f"轮区渲染姿态、画幅或渲染参数不完整 {role}")


def verify_calibration(samples, recorded, bound):
    """Replay the old readings, including all quantile errors, before scoring main.

    The historical metal record stores only the median error per material.
    The 1e-9 allowance is for reproducing archived floating point values only.
    It never turns a tie into an improvement.
    """
    def agrees(actual, previous):
        return (codes(previous, len(actual))
                and all(abs(x - y) <= 1e-9 for x, y in zip(actual, previous)))

    if recorded.get("model") != bound["anchor_model"] or recorded.get("reference") != bound["reference"]:
        raise ValueError("轮区校准没有对应上次交付模型和实拍。")
    tyre, metal = recorded.get("tyre"), recorded.get("wheel")
    if (not isinstance(tyre, dict) or set(tyre) != {"front", "rear"}
            or not isinstance(metal, dict) or set(metal) != set(METAL)):
        raise ValueError("校准需要前后轮胎和四组轮圈数据。")
    expected = {}
    for axle, names in (("front", FRONT), ("rear", REAR)):
        record = tyre[axle]
        cells = record.get("sites") if isinstance(record, dict) else None
        if not isinstance(cells, dict) or set(cells) != set(names):
            raise ValueError(f"校准分区不匹配 {axle}")
        weaker = []
        for site in names:
            row = cells[site]
            if (not isinstance(row, dict) or set(row) != {"old", "new"}
                    or not all(codes(v, 3) for v in row.values())):
                raise ValueError(f"轮胎校准读数无效 {site}")
            expected[site] = row["old"], row["new"]
            if sum(row["new"]) > sum(row["old"]):
                weaker.append(site)
        if record.get("weaker") != weaker:
            raise ValueError(f"轮胎校准退步记录不匹配 {axle}")
        if "mean_abs" in record:
            means = [math.fsum(v for k in names for v in cells[k][role]) / (3 * len(names))
                     for role in ("old", "new")]
            if not agrees(means, record["mean_abs"]):
                raise ValueError(f"轮胎校准均值与分区不符 {axle}")
    for site, pair in metal.items():
        if not codes(pair, 2):
            raise ValueError(f"轮圈校准读数无效 {site}")
        expected[site] = [pair[0]], [pair[1]]
    ref = samples.get("reference", {})
    for site, pair in expected.items():
        for role, previous in zip(("prior", "anchor"), pair):
            if site not in ref or site not in samples.get(role, {}):
                continue  # The decision node requests this missing evidence.
            diff = deviations(samples[role][site], ref[site])
            actual = [median(diff)] if site in METAL else diff
            if not agrees(actual, previous):
                raise ValueError(f"轮区复算与原始校准不一致 {role} {site}")


def load_samples(bound, paths, old, read_json):
    """The preceding broad-image anchor is this study's wheel prior."""
    required = INPUTS | {"wheel_samples"}
    if not old or not required.issubset(bound):
        raise ValueError(f"轮区实拍对照需要前次交付和完整来源，缺少 {sorted(required - bound.keys())}")
    for suffix in ("", "_model", "_job"):
        key = "wheel_prior" + suffix
        if old["files"].get("anchor" + suffix, {}).get("sha256") != bound[key]:
            raise ValueError(f"前次交付的轮区基准不匹配 {key}")
    if len({bound[k] for k in ("model", "anchor_model", "prior_model", "wheel_prior_model")}) != 4:
        raise ValueError("车身基准、轮区基准、上版和当前模型必须分开。")
    report = read_json(paths["wheel_samples"])
    if set(report) != {"inputs", "samples"} or report["inputs"] != {k: bound[k] for k in INPUTS}:
        raise ValueError("轮区读数与模型、图像、渲染记录或校准来源不匹配。")
    validate(report["samples"])
    verify_calibration(report["samples"], read_json(paths["wheel_calibration"]), bound)
    return report["samples"]


def error(site, measured, reference):
    diff = deviations(measured, reference)
    if site in METAL:
        return median(diff)
    # Preserve the three-term sum across Python versions for strict ties.
    low, middle, high = diff
    return (low + middle + high) / 3


def compare(samples, fieldwork, *, followup=False):
    validate(samples)
    rows, missing = {}, {}
    targets, unresolved = [], []
    recovered, ties, regressions, weaker = [], [], [], []
    for site in SITES:
        values = {role: samples[role][site] for role in ROLES if site in samples.get(role, {})}
        absent = [role for role in ROLES if role not in values]
        if absent:
            missing[site] = absent
            if absent != ["main"]:
                continue
        prior = error(site, values["prior"], values["reference"])
        anchor = error(site, values["anchor"], values["reference"])
        if anchor > prior:
            targets.append(site)
        if absent:
            continue
        main = error(site, values["main"], values["reference"])
        row = dict(**values, prior_error=prior, anchor_error=anchor, main_error=main,
                   rule="wheel", title=GUIDE[site].partition("。")[0], method=GUIDE[site],
                   delta=main - prior, change_from_anchor=main - anchor,
                   metric="median_abs_sector" if site in METAL else "mean_abs_quantile")
        for name, item in fieldwork.items():
            if item["rule"] == "wheel" and site in item["labels"]:
                row.update(fieldwork=name, method=GUIDE[site] + item["repair"] + item["check"])
                break
        rows[site] = row
        if main > anchor:
            weaker.append(site)
        if main == prior and (followup or anchor > prior):
            ties.append(site)
        if anchor > prior:
            if main < prior:
                recovered.append(site)
            elif not followup or main > prior:
                unresolved.append(site)
        elif main > prior:
            regressions.append(site)
    note = ("轮区配准后，胎壁取 P10、P50、P90 对实拍的平均绝对差，轮圈取十二扇区亮度中位数对实拍"
            "的绝对差中位数。仅比较该视角的显示码值，另查几何和装配。")
    result = dict(note=note, regions=rows, missing=missing, targets=targets, unresolved=unresolved,
                  recovered=recovered, ties=ties, new_regressions=regressions, weaker_than_anchor=weaker)
    if followup:
        # The new wheel gate is preservation against prior. A tie is never an improvement.
        result.update(no_worse_than_prior=[k for k, row in rows.items() if row["delta"] <= 0],
                      weaker_than_prior=[k for k, row in rows.items() if row["delta"] > 0])
    return result


def protect(result, archive):
    """Keep every wheel site that Parade rescued after Touring lost ground."""
    targets = []
    for site in SITES:
        contour, touring, parade = (error(site, archive[k][site], archive["reference"][site])
                                    for k in ("prior", "anchor", "main"))
        if parade < contour < touring:
            targets.append(site)
    rows = result["regions"]
    result.update(protected_targets=targets,
                  protected_recovered=[s for s in targets if s in rows and rows[s]["delta"] < 0],
                  protected_unresolved=[s for s in targets if s in rows and rows[s]["delta"] >= 0])


def repair_sites(result):
    return list(dict.fromkeys(result["unresolved"] + result["new_regressions"]
                              + result.get("protected_unresolved", [])))


def summary(result):
    yield result["note"]
    if "no_worse_than_prior" in result:
        yield f'轮区不劣于基准 {len(result["no_worse_than_prior"])}/{len(SITES)}，另列较上版偏差增大的分区。'
    if "protected_targets" in result:
        yield "上版收复后仍优于基准 " + ("、".join(result["protected_recovered"]) or "无")
        yield "未保住的轮区 " + ("、".join(result["protected_unresolved"]) or "无")
    yield "轮区基准 → 上版 → 当前"
    repairs = repair_sites(result)
    for site, row in result["regions"].items():
        status = "对照"
        if site in repairs:
            status = "返工"
        elif site in result["recovered"]:
            status = "已改善"
        elif site in result["weaker_than_anchor"]:
            status = "复看"
        yield (f'[{status}] {row["title"]} {site}  {row["prior_error"]:.4f} → '
               f'{row["anchor_error"]:.4f} → {row["main_error"]:.4f}')
    for key, label in (("targets", "上版退步"), ("ties", "仅追平轮区基准"), ("unresolved", "尚未改善"),
                       ("new_regressions", "新增退步"), ("weaker_than_anchor", "较上版偏差增大"),
                       ("missing", "缺少读数")):
        yield label + " " + ("、".join(result[key]) or "无")


def add_action(action, result, fieldwork):
    fix = action["kind"] == "repair"
    sites = repair_sites(result) if fix else list(result["missing"])
    if not sites:
        return
    methods = [action["instruction"]]
    sources = list(action["sources"])
    if fix:
        for site in sites:
            row = result["regions"][site]
            methods.append(row["method"])
            if "fieldwork" in row:
                sources.extend(fieldwork[row["fieldwork"]]["source"])
    else:
        gaps = [f"{site}（{'、'.join(roles)}）" for site, roles in result["missing"].items()]
        methods.append("按原轮辋配准补测胎壁三个分位或轮圈十二扇区。" + "、".join(gaps))
    action.update(wheel_regions=sites, objects=sorted(set(action["objects"] + sites)),
                  instruction=" ".join(methods), sources=list(dict.fromkeys(sources)))
