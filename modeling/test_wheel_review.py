"""In-memory wheel comparisons. All observations are synthetic."""
import json
from pathlib import Path
import runpy
import unittest


api = runpy.run_path(str(Path(__file__).with_name("quality_graph.py")))
decide = api["graph"].invoke
FRONT = "bead mark bar upper shoulder equator front_panel low_front low_size low_side trailing return".split()
REAR = "rear_top rear_side rear_bottom rear_lower".split()
METAL = "key spoke bevel centre".split()
LOSSES = ["upper", "shoulder", "front_panel", "rear_lower", "centre"]


def observations():
    def readings(role):
        result = {}
        for site in FRONT + REAR + METAL:
            # Prior -> anchor error went from 2 to 8 at five sites, 8 to 2 elsewhere.
            prior, anchor = (2, 8) if site in LOSSES else (8, 2)
            error = dict(reference=0, prior=prior, anchor=anchor, main=1)[role]
            values = [120] * 12 if site in METAL else [10, 50, 90]
            result[site] = [v + error for v in values]
        return result

    samples = {role: readings(role) for role in ("reference", "prior", "anchor", "main")}
    rows = {k: [dict(tested=1, bad=0, note="fixture")] for k in decide({"asset": "car"})["rules"]}
    return dict(asset="car", observations=rows, wheel_samples=samples)


class WheelReview(unittest.TestCase):
    def test_replaying_old_render_requires_all_five_repairs(self):
        req = observations()
        req["wheel_samples"]["main"] = req["wheel_samples"]["anchor"]
        out = decide(req)
        self.assertEqual(out["decision"], "repair")
        self.assertEqual(out["route"][-3:], ["wheel_review", "repair_assembly", "repair"])
        self.assertEqual(out["failed"], ["wheel"])
        result = out["wheel_comparison"]
        self.assertEqual(result["targets"], LOSSES)
        self.assertEqual(result["unresolved"], LOSSES)
        self.assertEqual(len(result["regions"]), 20)
        (action,) = out["actions"]
        self.assertEqual(action["wheel_regions"], LOSSES)
        self.assertCountEqual(action["objects"], LOSSES)
        self.assertIn("轮心盖", out["next_step"])
        for site in LOSSES:
            self.assertIn(result["regions"][site]["method"], action["instruction"])

    def test_each_tie_stays_open_and_a_new_worst_result_needs_repair(self):
        req = observations()
        main = req["wheel_samples"]["main"]
        # For tyres, average the three absolute errors, not their signed sum.
        main["upper"] = [8, 51, 93]
        # For metal, take the median of the twelve absolute sector errors.
        main["centre"] = [119, 121] * 3 + [117, 123] * 2 + [100, 180]
        main["bead"] = [1, 59, 99]         # 9 > both 2 and 8
        main["spoke"] = [128] * 12          # 8 == worse baseline, keep visible
        main["bar"] = [15, 45, 95]         # 5 is worse than 2 alone
        out = decide(req)
        (action,) = out["actions"]
        self.assertCountEqual(action["objects"], ["upper", "centre", "bead"])
        result = out["wheel_comparison"]
        self.assertEqual(result["ties"], ["upper", "centre"])
        self.assertEqual(result["unresolved"], ["upper", "centre"])
        self.assertEqual(result["new_regressions"], ["bead"])
        self.assertEqual(result["weaker_than_anchor"], ["bead", "bar", "spoke"])
        self.assertEqual(result["recovered"], ["shoulder", "front_panel", "rear_lower"])
        self.assertEqual(result["regions"]["centre"]["main_error"], 2)
        self.assertEqual(result["regions"]["upper"]["main_error"], 2)
        fixed = observations()["wheel_samples"]["main"]
        main.update({k: fixed[k] for k in ("bead", "upper", "centre")})
        out = decide(req)
        self.assertEqual(out["decision"], "review")
        self.assertEqual(out["wheel_comparison"]["recovered"], LOSSES)
        self.assertEqual(out["wheel_comparison"]["weaker_than_anchor"], ["bar", "spoke"])
        self.assertIn("bar", out["next_step"])

    def test_missing_samples_do_not_hide_failures_or_fake_inspection(self):
        self.assertEqual(decide({"asset": "car", "wheel_samples": {}})["decision"], "collect")
        req = observations()
        samples = req["wheel_samples"]
        self.assertEqual(decide({"asset": "car", "wheel_samples": samples})["decision"], "collect")
        self.assertEqual(decide(dict(req, wheel_samples={}))["decision"], "collect")
        del samples["main"]["upper"]
        del samples["prior"]["bar"]
        out = decide(req)
        self.assertEqual(out["decision"], "collect")
        self.assertEqual(out["missing"], ["wheel"])
        self.assertEqual(out["wheel_comparison"]["missing"], {"upper": ["main"], "bar": ["prior"]})
        self.assertIn("upper", out["wheel_comparison"]["targets"])
        self.assertNotIn("upper", out["wheel_comparison"]["recovered"])
        self.assertIn("upper", out["next_step"])
        self.assertIn("prior", out["next_step"])
        samples["main"]["centre"] = samples["anchor"]["centre"]
        out = decide(req)
        self.assertEqual(out["decision"], "repair")
        self.assertEqual([(a["kind"], a["wheel_regions"]) for a in out["actions"]],
                         [("repair", ["centre"]), ("collect", ["bar", "upper"])])
        del samples["anchor"]
        self.assertEqual(decide(req)["decision"], "collect")

    def test_sample_labels_shapes_ranges_and_asset_are_strict(self):
        req = observations()
        samples = req["wheel_samples"]
        with self.assertRaises(ValueError):
            decide(dict(req, wheel_samples={**samples, "candidate": samples["main"]}))
        with self.assertRaises(ValueError):
            decide({"asset": "coin", "wheel_samples": samples})
        for value in (None, False, [], {"main": None}, {"prior": {"beads": [1, 2, 3]}}):
            with self.subTest(payload=value), self.assertRaises(ValueError):
                decide(dict(req, wheel_samples=value))
        for site, value in (
            ("bar", [1, 3, 2]), ("bar", [True, 2, 3]), ("upper", [1, 2, 3, 4]),
            ("mark", [1, 2]), ("return", [1, 2, float("nan")]), ("rear_bottom", [-1, 2, 3]),
            ("centre", [0] * 11), ("centre", [256] * 12), ("spoke", [float("inf")] * 12),
            ("spoke", ["2"] * 12), ("bevel", [2] * 13), ("rear_top", {}),
        ):
            with self.subTest(site=site, value=value), self.assertRaises(ValueError):
                # Malformed supplied measurements are errors even when other roles are absent.
                decide(dict(req, wheel_samples={"anchor": {site: value}}))

    def test_simultaneous_wide_frame_closeup_and_wheel_findings_remain_distinct(self):
        req = observations()
        req["observations"]["surface"][0]["bad"] = 1
        req["details"] = ["tyre"]
        req["observations"]["wheel"].append(
            dict(detail="tyre", tested=1, bad=1, note="fixture", objects={"rim": dict(tested=1, bad=1)}))
        req["photo_samples"] = dict(
            recipe=dict(camera="D1", pixels=[10, 8], regions={"前轮": dict(rule="wheel", box=[0, 0, 2, 2])}),
            main_ev=0, anchor_ev=0, prior_ev=0, main={"前轮": [90] * 3}, prior={"前轮": [81] * 3},
            anchor={"前轮": [85] * 3}, reference={"前轮": [80] * 3})
        req["wheel_samples"]["main"]["centre"] = [122] * 12
        current = json.dumps(req)
        out = decide(req)
        self.assertEqual(json.dumps(req), current)
        self.assertEqual(out["route"][-4:], ["reconcile", "wheel_review", "repair_geometry", "repair"])
        self.assertEqual(out["failed"], ["surface", "wheel"])
        wheel = out["actions"][1]
        self.assertEqual(wheel["wheel_regions"], ["centre"])
        self.assertEqual(wheel["regions"], ["前轮"])
        self.assertEqual(wheel["details"], ["tyre"])
        self.assertCountEqual(wheel["objects"], ["前轮", "rim", "centre"])
        self.assertEqual(out["comparison"]["unresolved"], ["前轮"])
        self.assertEqual(out["wheel_comparison"]["unresolved"], ["centre"])

    def test_old_case_does_not_inherit_the_previous_wheel_review(self):
        run = decide
        if hasattr(api["graph"], "builder"):
            from langgraph.checkpoint.memory import InMemorySaver

            session = api["graph"].builder.compile(checkpointer=InMemorySaver())

            def run(request):
                return session.invoke(request, {"configurable": {"thread_id": "wheel"}})
        req = observations()
        req["wheel_samples"]["main"] = req["wheel_samples"]["anchor"]
        self.assertEqual(run(req)["decision"], "repair")
        del req["wheel_samples"]
        out = run(req)
        self.assertEqual(out["decision"], "review")
        self.assertNotIn("wheel_review", out["route"])
        self.assertFalse(out.get("wheel_comparison"))
        self.assertEqual(run({"asset": "coin"})["decision"], "plan")

    def test_numeric_input_does_not_verify_the_image(self):
        request = dict(observations(), wheel_pixels_checked=True)
        self.assertIs(decide(request)["wheel_comparison"]["pixels_checked"], False)


class Sampling(unittest.TestCase):
    def setUp(self):
        # Graph comparisons use the standard library. Pixel sampling is optional.
        try:
            import numpy
        except ModuleNotFoundError as exc:
            if exc.name != "numpy":
                raise
            raise unittest.SkipTest("Pixel sampling requires NumPy") from exc
        except ImportError as exc:
            if "libblas.so.3: cannot open shared object file" not in str(exc):
                raise
            raise unittest.SkipTest("Pixel sampling requires the NumPy BLAS runtime") from exc

    def test_quantiles_and_sectors_use_distinct_statistics(self):
        measure_wheel = runpy.run_path(str(Path(__file__).with_name("media_probe.py")))["measure_wheel"]
        import numpy as np
        test = np.arange(12).reshape(3, 4)
        image = np.repeat((test / 255.)[..., None], 3, axis=2)
        mask = {"upper": [([0, 1, 2], [0, 1, 2])],
                "centre": [([j//4], [j%4]) for j in range(12)]}
        rows = measure_wheel(image, [3, 4], mask)
        np.testing.assert_allclose(rows["upper"], [1., 5., 9.], atol=1e-6)
        np.testing.assert_allclose(rows["centre"], np.arange(12), atol=1e-6)

    def test_indices_cannot_wrap_or_cross_frames(self):
        measure_wheel = runpy.run_path(str(Path(__file__).with_name("media_probe.py")))["measure_wheel"]
        import numpy as np
        img = np.zeros((3, 4, 3))
        for site in [([-1], [0]), ([0], [4]), ([0.], [0]), ([], []), ([0], [1, 2])]:
            with self.assertRaises(ValueError):
                measure_wheel(img, (3, 4), {"bead": [site]})
        with self.assertRaises(ValueError):
            measure_wheel(img, (4, 3), {"bead": [([0], [0])]})
        img[0, 0, 2] = np.nan
        with self.assertRaises(ValueError):
            measure_wheel(img, (3, 4), {"bead": [([0], [0])]})
