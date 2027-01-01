"""Round-trip interior and tyre lessons through the same vehicle graph."""

from pathlib import Path
import runpy, unittest

MODULE = runpy.run_path(str(Path(__file__).with_name("quality_graph.py")))
verify = MODULE["graph"].invoke
EXTRA = [
    ["upper_lands", "wheel", ["upper"], ["main", "tread", "wheel"]],
    ["tread_walls", "wheel", ["shoulder"], ["main", "wheel", "tread"]],
    ["side_mould", "wheel", ["front_panel"], ["wheel", "tread"]],
    ["rear_dressing", "wheel", ["rear_lower"], ["main", "rear_wheel"]],
    ["floating_badge", "wheel", ["centre"], ["main", "hub_detail", "wheel"]],
    ["reference_class", "registration", [], ["seat", "saloon_match", "cockpit"]],
    ["cushion_form", "seat_contact", [], ["saloon_match", "upholstery", "lounge"]],
    ["fold_arm", "seat_contact", [], ["saloon_match", "armrest"]],
    ["coach_direction", "small_parts", [], ["front_door", "speaker", "opened"]],
    ["speaker_fringe", "vent_fit", [], ["speaker", "front_door"]],
    ["gauges", "small_parts", [], ["cockpit", "dials"]],
    ["registers", "small_parts", [], ["dash", "climate"]],
    ["gallery_relief", "small_parts", [], ["gallery", "clock", "dash"]],
    ["cabin_frame", "views", [], ["saloon_match", "seat", "front_door", "hub_detail"]],
]


class Lessons(unittest.TestCase):
    def test_extra_inspections_return_to_their_workstation(self):
        plan = verify({"asset": "car", "motion": True})
        for tag, rule, labels, views in EXTRA:
            with self.subTest(station=tag):
                self.assertTrue(tag in plan["fieldwork"], tag)
                lesson = plan["fieldwork"][tag]
                self.assertEqual((lesson["rule"], lesson["labels"], lesson["views"]), (rule, labels, views))
                base = {k: [dict(tested=1, bad=0, note="fixture")] for k in plan["rules"]}
                req = dict(asset="car", motion=True, observations=base, details=[tag])
                missing = verify(req)
                self.assertEqual(missing["decision"], "collect")
                self.assertEqual(missing["missing"], [rule])
                base[rule].append(
                    dict(
                        tested=1,
                        bad=1,
                        note="fixture",
                        detail=tag,
                        objects={"one panel": dict(tested=1, bad=1)},
                    )
                )
                out = verify(req)
                self.assertEqual(out["decision"], "repair")
                self.assertEqual(out["failed"], [rule])
                self.assertIn(lesson["repair"], out["actions"][0]["instruction"])
                self.assertEqual(out["actions"][0]["details"], [tag])
                if tag == "cabin_frame":
                    self.assertIn("侧窗", out["actions"][0]["instruction"])
                    self.assertIn("玻璃材质", out["actions"][0]["instruction"])
                base[rule][-1]["objects"]["one panel"]["bad"] = base[rule][-1]["bad"] = 0
                self.assertEqual(verify(req)["decision"], "review")
        self.assertFalse(verify({"asset": "vessel"})["fieldwork"])


    def test_observation_replay_and_old_regressions(self):
        from contextlib import redirect_stdout
        import io
        import sys
        from unittest.mock import patch

        path = Path(__file__).resolve().parents[1] / "studies" / "phantom-parade"
        replay = runpy.run_path(str(path / "review.py"))
        jobs = ("upper", "shoulder", "front_panel", "rear_lower", "centre")
        previous = replay["run"](True)
        self.assertEqual(previous["decision"], "repair")
        self.assertEqual(previous["wheel_comparison"]["unresolved"], list(jobs))
        current = replay["run"]()
        self.assertEqual(current["decision"], "collect")
        result = current["wheel_comparison"]
        self.assertEqual(result["recovered"], list(jobs))
        self.assertEqual(len(result["regions"]), 20)
        self.assertFalse(result["pixels_checked"])
        self.assertFalse(result["missing"] or result["ties"] or result["weaker_than_anchor"])
        # Check against the archived independent measurements. Code values
        # were rounded to four decimal places for the printed comparison.
        for name, value in zip(jobs, (8.7822, 2.7048, 0.6208, 4.6781, 2.2038)):
            row = result["regions"][name]
            self.assertAlmostEqual(row["main_error"], value, places=4)
            self.assertLess(row["main_error"], min(row["prior_error"], row["anchor_error"]))
        with redirect_stdout(io.StringIO()) as capture, patch.object(sys, "argv", ["review", "--previous"]):
            replay["main"]()
        self.assertEqual(capture.getvalue().count("复查机位"), 5)

    def test_vehicle_readings_keep_both_baselines_and_all_losses_visible(self):
        path = Path(__file__).resolve().parents[1] / "studies" / "phantom-parade"
        replay = runpy.run_path(str(path / "review.py"))
        self.assertIn("exterior", replay, "Body measurements are needed for an independent comparison")
        v = replay["exterior"]()
        wide = v["comparison"]
        self.assertEqual(v["decision"], "collect")
        self.assertEqual(len(wide["regions"]), 34)
        self.assertEqual(len(wide["weaker_than_anchor"]), 13)
        self.assertIn("围栏", wide["weaker_than_anchor"])
        self.assertAlmostEqual(wide["regions"]["围栏"]["change_from_anchor"], 0.08334, places=5)
        for label, row in wide["regions"].items():
            with self.subTest(region=label):
                self.assertLess(row["main_error"], row["prior_error"])
                self.assertLess(row["main_error"], v["contour_errors"][label])
        self.assertEqual(v["wheel_comparison"]["targets"], v["wheel_comparison"]["recovered"])

    @unittest.skipUnless(MODULE.get("StateGraph"), "The Blender workshop uses LangGraph")
    def test_wrong_model_or_existing_destination_cannot_overwrite(self):
        import tempfile
        shop = runpy.run_path(str(Path(__file__).with_name("parade_workshop.py")))
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            unverified = folder / "other.blend"
            unverified.write_bytes(b"BLENDER")
            dst = folder / "untouched"
            with self.assertRaisesRegex(ValueError, "Touring"):
                shop["run"](unverified, dst, build=True)
            self.assertFalse(dst.exists())
            with self.assertRaises(FileExistsError):
                shop["run"](unverified, folder)
            self.assertEqual(unverified.read_bytes(), b"BLENDER")
        self.assertEqual(set(shop["VIEWS"].values()), set(shop["CAMERA_REVIEW"]))
        self.assertEqual(shop["manifest"]()["objects"]["cameras"].keys() & shop["VIEWS"].keys(),
                         shop["VIEWS"].keys())

    def test_optional_views_always_need_their_render_receipt(self):
        # Missing optional files are allowed. A supplied orphan file never is.
        self.assertEqual(MODULE["verify_media"]({}, {}), {})
        for name in ("fascia", "folds", "hub_detail", "rear_wheel", "sidewall"):
            for key in (name, name + "_job"):
                with self.subTest(role=key):
                    with self.assertRaisesRegex(ValueError, name):
                        MODULE["verify_media"]({}, {key: Path("not-an-image")})

    @unittest.skipUnless(MODULE.get("StateGraph"), "The Blender workshop uses LangGraph")
    def test_repair_advice_respects_real_collections_and_cameras(self):
        shop = runpy.run_path(str(Path(__file__).with_name("parade_workshop.py")))
        groups = shop["manifest"]()["objects"]
        fixtures = [
            ("02", "Seat position dial", "coach_direction", "front_door", "gauges"),
            ("09", "Console / Dial L", "fold_arm", "armrest", "gauges"),
            ("11", "Driver / LCD grille", "gauges", "dials", "audio"),
            ("11", "Demister grille", "registers", "climate", "audio"),
            ("12", "Driver / Lamp selector", "controls", "cockpit", "fold_arm"),
            ("13", "Climate dial", "registers", "climate", "gauges"),
            ("05", "Tyre RL", "rear_dressing", "rear_wheel", "gauges"),
            ("05", "Hub FL | bezel", "floating_badge", "hub_detail", "gauges"),
            ("cameras", "P8 ", "rear_dressing", "rear_wheel", "cabin_frame"),
            ("cameras", "P9 ", "registers", "fascia", "tyre"),
            ("cameras", "P10 ", "gallery_relief", "folds", "tyre"),
        ]
        for prefix, target, expected, shot, unrelated in fixtures:
            with self.subTest(part=target):
                group, part = next(
                    (k, n) for k, names in groups.items() for n in names
                    if k.startswith(prefix) and (n == target or n.startswith(target + " "))
                )
                rows = shop["examine"](dict(route=[], gaps={group: [part]}))["review"]
                by_name = {x["topic"]: x for x in rows}
                self.assertIn(expected, by_name)
                self.assertNotIn(unrelated, by_name)
                self.assertIn(shot, by_name[expected]["views"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
