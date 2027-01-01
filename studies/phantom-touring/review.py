"""Replay the three daylight render measurements. No photos, .blend files or network needed."""

from pathlib import Path
import argparse
import json
import runpy

HERE = Path(__file__).resolve().parent
api = runpy.run_path(str(HERE.parents[1] / "modeling" / "quality_graph.py"))


def run(previous=False):
    # Do not manufacture pass observations for the parts that need physical
    # inspection. The graph should say "collect" once all losses are resolved.
    data = api["read_json"](HERE / "readings.json")
    if previous:
        data["main"] = data["anchor"]
    return api["graph"].invoke(dict(asset="car", motion=True, observations={}, photo_samples=data))


def main():
    parser = argparse.ArgumentParser(description="按旧版固定的区域复算三版与同一张实拍的差异。")
    parser.add_argument("--previous", action="store_true", help="回放上次退步，显示逐项返工建议")
    parser.add_argument("--all", action="store_true", help="打印全部 34 处")
    parser.add_argument("--json", action="store_true", help="输出完整的图状态")
    a = parser.parse_args()
    result = run(a.previous)
    if a.json:
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
        return
    q = result["comparison"]
    name = "Contour（回放）" if a.previous else "Touring"
    print(" → ".join(result["route"]))
    print("区域     Daylight     Contour    " + name + "    统计量")
    units = {
        "median_rgb": "RGB 中位数的欧氏距离",
        "luma_percentile": "亮度分位数绝对差",
        "bright_fraction": "高亮占比绝对差",
    }
    for k, row in q["regions"].items():
        if a.all or k in q["targets"] or k in q["new_regressions"]:
            print(
                f"{k:<11} {row['prior_error']:8.4f}  {row['anchor_error']:8.4f}  {row['main_error']:8.4f}    {units[row['metric']]}"
            )
            if k in q["unresolved"] or k in q["new_regressions"]:
                print("    " + row["method"])
    recovered = len(q["targets"]) - len(q["unresolved"])
    print(
        f"原退步项已恢复 {recovered}/{len(q['targets'])}，含持平 {len(q['ties'])}，新增退步 {len(q['new_regressions'])}。"
    )
    print(f"相对上版偏差增大的区域 {len(q['weaker_than_anchor'])}/{len(q['regions'])}。")
    print("只复算已留存的开发图统计值。整车结构、动画和视觉质量需要另外检查。")


if __name__ == "__main__":
    main()
