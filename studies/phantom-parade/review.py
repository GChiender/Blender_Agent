"""Replay the archived wheel and exterior readings without the original photos or Blender."""
from pathlib import Path
import argparse
import json
import runpy

HERE = Path(__file__).resolve().parent
api = runpy.run_path(str(HERE.parents[1] / "modeling" / "quality_graph.py"))


def run(previous=False):
    # Only numerical observations are included in this replay. Other
    # evidence, such as the four door sweeps, has to be measured separately.
    samples = api["read_json"](HERE / "readings.json")
    if previous:
        samples["main"] = samples["anchor"]
    return api["graph"].invoke(dict(asset="car", motion=True, observations={}, wheel_samples=samples))


def exterior():
    data = api["read_json"](HERE / "exterior.json")
    # The wheel study starts at Contour, the broader patches at Daylight.
    # Carry both forward so that a deterioration since Touring stays visible.
    contour = data.pop("contour")
    earlier = dict(data, anchor=contour)
    old = api["graph"].invoke(dict(asset="car", motion=True, observations={}, photo_samples=earlier))
    wheel = api["read_json"](HERE / "readings.json")
    out = api["graph"].invoke(dict(asset="car", motion=True, observations={},
                                   photo_samples=data, wheel_samples=wheel))
    out["contour_errors"] = {k: v["anchor_error"] for k, v in old["comparison"]["regions"].items()}
    return out


def show_exterior(result):
    table = result["comparison"]
    print("测区        Daylight    Contour     Touring     Parade       相对 Touring")
    for name, row in table["regions"].items():
        delta = row["change_from_anchor"]
        old = result["contour_errors"][name]
        values = (row["prior_error"], old, row["anchor_error"], row["main_error"])
        print(name, "  ".join(f"{v:9.5f}" for v in values), f"{delta:+.5f}", row["metric"])
    print("较 Touring 偏差增加", len(table["weaker_than_anchor"]), "处。")
    print("按各区域自己的计算方法对照，数值不能跨单位合并。")


def main():
    parser = argparse.ArgumentParser(description="按同一实拍机位的测量值复算前后胎及轮圈亮度偏差。")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--body", action="store_true", help="另查车身与环境 34 处，包括相对上版偏差增加的位置")
    group.add_argument("--previous", action="store_true", help="回放 Touring 的退步并列出对应的修复方法")
    parser.add_argument("--all", action="store_true", help="显示所有 20 处读数")
    parser.add_argument("--json", action="store_true", help="显示完整图状态")
    args = parser.parse_args()
    result = exterior() if args.body else run(args.previous)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
        return
    comparison = result["wheel_comparison"]
    print(" → ".join(result["route"]))
    if args.body:
        show_exterior(result)
    print(comparison["note"])
    print("位置       Contour  Touring  " + ("Touring 回放" if args.previous else "Parade"))
    attention = set(comparison["unresolved"] + comparison["new_regressions"])
    for name, part in comparison["regions"].items():
        if args.all or name in comparison["targets"] or name in attention:
            values = (part[key] for key in ("prior_error", "anchor_error", "main_error"))
            print(part["title"], "  ".join(f"{value:8.4f}" for value in values))
            if name in attention:
                print("  " + part["method"])
                detail = part.get("fieldwork")
                if detail:
                    item = result["fieldwork"][detail]
                    print("  复查机位 " + " · ".join(item["views"]))
    print("恢复", len(comparison["recovered"]), "项，待修正", len(attention), "项。")
    print("与 Touring 比较，偏差增加", len(comparison["weaker_than_anchor"]), "项。")
    print("公开数据只复算读数。原图、整车结构和动作证据不在此回放中。")


if __name__ == "__main__":
    main()
