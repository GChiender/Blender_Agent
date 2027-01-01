"""Compare registered tyre quantiles and front-wheel sector medians in display codes.

The broad image swatches have their own baseline. Never pool them with these
measurements or substitute a good wheel reading for physical assembly evidence.
"""
import math
from statistics import median


FRONT = ("bead", "mark", "bar", "upper", "shoulder", "equator", "front_panel",
         "low_front", "low_size", "low_side", "trailing", "return")
REAR = ("rear_top", "rear_side", "rear_bottom", "rear_lower")
METAL = ("key", "spoke", "bevel", "centre")
SITES = FRONT + REAR + METAL
ROLES = ("reference", "prior", "anchor", "main")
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


def error(site, measured, reference):
    diff = deviations(measured, reference)
    if site in METAL:
        return median(diff)
    # Preserve the three-term sum across Python versions for strict ties.
    low, middle, high = diff
    return (low + middle + high) / 3


def compare(samples, fieldwork):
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
        if anchor > prior:
            (recovered if main < prior else unresolved).append(site)
            if main == prior:
                ties.append(site)
        elif main > prior:
            regressions.append(site)
    note = ("轮区配准后，胎壁取 P10、P50、P90 对实拍的平均绝对差，轮圈取十二扇区亮度中位数对实拍"
            "的绝对差中位数。仅比较该视角的显示码值，另查几何和装配。")
    return dict(note=note, regions=rows, missing=missing, targets=targets, unresolved=unresolved, recovered=recovered,
                ties=ties, new_regressions=regressions, weaker_than_anchor=weaker)


def summary(result):
    yield result["note"]
    yield "轮区基准 → 上版 → 当前"
    for site, row in result["regions"].items():
        status = "对照"
        if site in result["unresolved"] or site in result["new_regressions"]:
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
    sites = result["unresolved"] + result["new_regressions"] if fix else list(result["missing"])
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
