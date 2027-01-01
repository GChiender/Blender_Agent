"""Replay 34 exterior sites and 20 registered wheel sites without source photos."""
from pathlib import Path
import argparse
import json
import runpy
import sys

HERE = Path(__file__).resolve().parent
EARLIER = HERE.parent / "phantom-parade"
API = runpy.run_path(str(HERE.parents[1] / "modeling" / "quality_graph.py"))


def run(previous=False, *, repeat=False):
    if previous and repeat:
        raise ValueError("请选择上版或复渲")
    report = {} if previous else API["read_json"](HERE / "measurements.json")
    if repeat:
        capture = API["read_json"](HERE / "controls.json")["repeat"]
        report = dict(exterior=capture["exterior"], wheels=capture["wheels"], retention=report["retention"])
    body = API["read_json"](EARLIER / "exterior.json")
    wheels = API["read_json"](EARLIER / "readings.json")
    del body["contour"]
    for data, key in ((body, "exterior"), (wheels, "wheels")):
        data["prior"], data["anchor"] = data["anchor"], data["main"]
        data["main"] = data["anchor"] if previous else report[key]
    body["prior_ev"] = body["anchor_ev"]
    # No measurements for the other inspection groups are implied by a replay.
    return API["graph"].invoke(dict(
        asset="car", motion=True, followup=True, photo_samples=body,
        wheel_samples=wheels, retention=report["retention"] if not previous else {},
    ))


def lighting_control(wheel):
    """Keep the relit vehicle separate from both production renders."""
    controls = API["read_json"](HERE / "controls.json")
    rows = wheel["regions"]
    tools = API["wheel_tools"]()
    if wheel["missing"] or set(rows) != set(tools.SITES):
        raise ValueError("轮组缺项，不能作布光比较")
    extra = {"parade_repeat": controls["parade_repeat"], "repeat": controls["repeat"]["wheels"],
             "old_light": controls["old_light"]}
    for name, values in extra.items():
        tools.validate({"main": values})
        if set(values) != set(tools.SITES):
            raise ValueError(f"布光对照不完整 {name}")
    out = {}
    for name, row in rows.items():
        scores = {key: tools.error(name, values[name], row["reference"])
                  for key, values in extra.items()}
        out[name] = dict(**scores, parade=row["anchor_error"], heritage=row["main_error"],
                         control_change=scores["old_light"] - row["anchor_error"])
    return out


def main():
    p = argparse.ArgumentParser(description="对照实拍复算车身和轮组，列出光源、材质和联查机位。")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--repeat", action="store_true", help="用第二次重开渲染的全部 54 区独立复算")
    mode.add_argument("--lighting", action="store_true", help="另列 20 处轮区换回旧环境的独立对照")
    mode.add_argument("--previous", action="store_true", help="识别 Parade 比 Touring 退步的区域")
    p.add_argument("--all", action="store_true", help="列出全部 54 个区域")
    p.add_argument("--detail", action="store_true", help="显示反射路径和对应工序")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    try:
        result = run(args.previous, repeat=args.repeat)
        if args.lighting:
            result['lighting_control'] = lighting_control(result['wheel_comparison'])
    except (OSError, TypeError, KeyError, ValueError) as exc:
        print("读数复核中断。", exc, file=sys.stderr)
        return 2
    body, wheel = result["comparison"], result["wheel_comparison"]
    keep = result["retention_review"]
    gaps = {"车身及场地": body["missing"], "轮组": wheel["missing"]}
    if not args.previous:
        gaps["保留检查"] = keep["missing"]
    incomplete = any(gaps.values())
    repairs = (body["unresolved"] + body["new_regressions"]
               + API["wheel_tools"]().repair_sites(wheel))
    # The historical command is a diagnostic, so its 13 known defects are expected.
    failed = not args.previous and (repairs or keep["failed"])
    status = 2 if incomplete else 1 if failed else 0
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return status
    print(" → ".join(result["route"]))
    for label, absent in gaps.items():
        if absent:
            print(label, "缺少读数", "、".join(absent))
    if not args.previous and keep["failed"]:
        print("保留检查失败", "、".join(keep["failed"]))
    print("同机位偏差，数值越低越接近照片。每项按同一种度量比较。")
    print("测区      Touring   Parade   " + ("Parade 回放" if args.previous else "Heritage 复渲" if args.repeat else "Heritage"))
    for name, row in body["regions"].items():
        target = name in body["targets"]
        if args.all or target or name in body["new_regressions"]:
            if name in repairs:
                label = "返工"
            elif name in body["recovered"]:
                label = "改善"
            else:
                label = "复看" if name in body["weaker_than_anchor"] else "对照"
            print(f'[{label}] {name}   {row["prior_error"]:.5f}  {row["anchor_error"]:.5f}'
                  f'  {row["main_error"]:.5f}   {row["metric"]}')
            if args.detail and "optics" in row:
                advice = row["optics"]
                print("    " + row["method"])
                print(f'    主偏差 {advice["dominant"]} {advice["signed"]:+.4f}  ·  复拍 {advice["return_view"]}')
    if incomplete:
        print("测量不完整，无法判定所有区域。以下轮区计数仅包括已有读数。")
    else:
        print("严格改善", len(body["recovered"]), "/", len(body["targets"]),
              "  车身及场地新增退步", len(body["new_regressions"]))
    print("轮胎及轮圈保持 Touring 或更好", len(wheel["no_worse_than_prior"]), "/ 20")
    print("受保护的 5 项中仍优于 Touring", len(wheel["protected_recovered"]), "/ 5")
    for kind, review in (("车身及场地", body), ("轮组", wheel)):
        print(kind, "相对 Parade 偏差增加", "、".join(review["weaker_than_anchor"]) or "无")
    if not args.all and API["wheel_tools"]().repair_sites(wheel):
        print("轮组返工", "、".join(API["wheel_tools"]().repair_sites(wheel)))
    if args.all:
        for line in API["wheel_tools"]().summary(wheel):
            print(line)
    if args.lighting:
        print("轮区偏差    Parade    上版复渲    新车旧光   Heritage   新版复渲")
        for name, row in result["lighting_control"].items():
            columns = ("parade", "parade_repeat", "old_light", "heritage", "repeat")
            print(f"{name:12}", " ".join(f"{row[k]:9.5f}" for k in columns))
        print("新车旧光保持新版车体，只换回旧版室外光源和场地。此列仅用于诊断，不参与交付判定。")
    print("离线复算仅使用统计值，仍需原图、模型和逐帧证据才能进行完整验收。")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
