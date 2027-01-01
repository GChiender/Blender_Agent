"""Replay the measured regions, keeping the new and historical readings apart."""

from pathlib import Path
import json
import importlib.util
import runpy
import unittest

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent / "studies" / "phantom-touring"
api = runpy.run_path(str(HERE / "quality_graph.py"))


class FieldReview(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((STUDY / "readings.json").read_bytes())
        self.bad = {"风挡左上", "前侧窗", "后侧窗", "机盖", "门把手邻域", "前灯截带 3"}

    def replay(self, data):
        return api["graph"].invoke({"asset": "car", "observations": {}, "photo_samples": data})

    def test_diagnose_all_six_previous_losses(self):
        self.data["main"] = self.data["anchor"]
        sample = self.replay(self.data)
        self.assertEqual(sample["decision"], "repair")
        result = sample["comparison"]
        self.assertEqual(set(result["unresolved"]), self.bad)
        actions = [a for a in sample["actions"] if a["kind"] == "repair"]
        self.assertEqual({k for a in actions for k in a.get("regions", [])}, self.bad)
        for key in self.bad:
            row = result["regions"][key]
            with self.subTest(region=key):
                self.assertIn("fieldwork", row)
                self.assertIn(key, sample["fieldwork"][row["fieldwork"]]["labels"])
                self.assertTrue(any(row["method"] in a["instruction"] for a in actions))

    def test_new_readings_are_not_complete_scene_acceptance(self):
        sample = self.replay(self.data)
        self.assertEqual(sample["decision"], "collect")
        self.assertIn("reconcile", sample["route"])
        result = sample["comparison"]
        self.assertEqual(set(result["targets"]), self.bad)
        for k in ("unresolved", "new_regressions", "ties", "weaker_than_anchor"):
            self.assertEqual(result[k], [])
        self.assertEqual(len(result["regions"]), 34)
        for key, row in result["regions"].items():
            self.assertLess(row["main_error"], min(row["prior_error"], row["anchor_error"]))
            # Every measured strip must have a single relevant repair instruction.
            methods = [
                v for v in sample["fieldwork"].values() if key in v["labels"] and v["rule"] == row["rule"]
            ]
            with self.subTest(region=key):
                self.assertEqual(len(methods), 1)

    def test_portable_grille_case_names_share_one_inspection(self):
        row = dict(
            tested=1, bad=1, detail="pantheon", note="loss", objects={"crown": {"tested": 1, "bad": 1}}
        )
        request = dict(asset="car", details=["pantheon"], observations={"material": [row]})
        result = api["graph"].invoke(request)
        self.assertEqual(result["decision"], "repair")
        self.assertEqual(result["actions"][0]["details"], ["trim_finish"])
        self.assertEqual(row["detail"], "pantheon")
        self.assertNotIn("pantheon", result["fieldwork"])
        with self.assertRaises(ValueError):
            api["graph"].invoke(dict(request, details=["trim_finish", "pantheon"]))
        with self.assertRaises(ValueError):
            api["graph"].invoke(dict(request, asset="vessel"))

    def test_a_new_loss_must_be_routed_back_to_metalwork(self):
        self.data["main"]["格栅冠部"] = [0, 0, 0]
        sample = self.replay(self.data)
        self.assertEqual(sample["decision"], "repair")
        self.assertEqual(sample["comparison"]["new_regressions"], ["格栅冠部"])
        self.assertIn("天篷", sample["actions"][0]["instruction"])


@unittest.skipUnless(importlib.util.find_spec("langgraph"), "requires LangGraph")
class Workshop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = runpy.run_path(str(HERE / "touring_workshop.py"))

    def test_actual_control_and_window_names_choose_their_own_cameras(self):
        result = self.api["examine"](
            {
                "changed": ["surface", "cabin"],
                "stages": ["measure"],
                "after": {
                    "objects": {
                        "surface": ["Side glass RL", "Head pillow FL", "Bow wing | L"],
                        "cabin": ["Wheel | rim", "Cockpit / Roller socket", "Salon / Latch eye L"],
                    }
                },
            }
        )
        tasks = {t["detail"]: t for t in result["recheck"]}
        self.assertEqual(result["stages"], ["measure", "examine"])
        self.assertEqual(tasks["rear_side"]["objects"], ["Side glass RL"])
        self.assertEqual(tasks["salon"]["objects"], ["Head pillow FL"])
        self.assertEqual(tasks["shoulder"]["objects"], ["Bow wing | L"])
        self.assertIn("cockpit", tasks["controls"]["views"])
        self.assertEqual(tasks["caps"]["objects"], ["Salon / Latch eye L"])
        self.assertNotIn("spokes", tasks)

    def test_all_recipe_parts_and_stations_are_bound(self):
        parts = self.api["manifest"]()
        self.assertEqual(len(parts["stations"]), 10)
        subjects = parts["subjects"]
        self.assertEqual(len(subjects["surface"]), 104)
        self.assertIn("Wheel | rim", subjects["cabin"])
        self.assertIn("Cross-stitch", subjects["cabin"])
        self.assertTrue({"Ignition plate", "Bookmatched fascia"} <= subjects["cabin"].keys())

    def test_concurrent_latch_and_dashboard_edits_require_both_checks(self):
        names = ["Ignition plate", "Bookmatched fascia", "Salon / Latch eye L"]
        state = dict(
            changed=["controls", "cabin"], stages=["measure"], after=dict(objects={"cabin": names})
        )
        rows = self.api["examine"](state)["recheck"]
        by_part = {row["detail"]: row["objects"] for row in rows}
        self.assertEqual(by_part["controls"], sorted(names[:2]))
        self.assertEqual(by_part["caps"], names[2:])

    def test_no_rebuilding_from_the_display_car_or_overwriting_a_directory(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as temp:
            folder = Path(temp)
            model = folder / "unknown.blend"
            model.write_bytes(b"not the predecessor")
            with self.assertRaises(ValueError):
                self.api["run"](model, folder / "build", True)
            self.assertFalse((folder / "build").exists())
            with self.assertRaises(FileExistsError):
                self.api["run"](model, folder)
            self.assertEqual(model.read_bytes(), b"not the predecessor")
            self.assertEqual(list(folder.iterdir()), [model])


if __name__ == "__main__":
    unittest.main()
