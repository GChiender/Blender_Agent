"""Offline wheel decisions with hand-checkable display-code observations."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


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


class BoundReview(unittest.TestCase):
    """Use the actual case reader and a stand-in for just the media decoder."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.files = {}
        self.samples = observations()["wheel_samples"]
        self.jobs = {}
        self.store("reference", b"photo")
        for role in ("main", "prior", "anchor", "wheel_prior"):
            model = "model" if role == "main" else role + "_model"
            self.store(model, model.encode())
            self.store(role, role.encode())
            self.jobs[role] = dict(camera="D1", pixels=[12, 8], frame=1, exposure=0.42,
                                   manual={"FL": 0.0}, depth=16, samples_limit=256, threshold=0.006,
                                   renderer_sha256="f" * 64, sha256_source=self.sha(model))
        self.store("swatches", dict(reference=self.sha("reference"), prior=self.sha("prior"),
                                    pixels=[12, 8], camera="D1",
                                    regions={"前轮": dict(rule="wheel", box=[0, 0, 3, 3])}))

        def axle(names):
            sites = {k: dict(old=[2] * 3, new=[8] * 3) if k in LOSSES else dict(old=[8] * 3, new=[2] * 3)
                     for k in names}
            return dict(sites=sites, weaker=[k for k in names if k in LOSSES])

        self.stamp = dict(model=self.sha("anchor_model"), reference=self.sha("reference"),
                          tyre=dict(front=axle(FRONT), rear=axle(REAR)),
                          wheel={k: [2, 8] if k == "centre" else [8, 2] for k in METAL})
        self.pixels = [12, 8]
        self.decoded = []
        self.duplicate = False

    def store(self, name, data):
        raw = data if isinstance(data, bytes) else json.dumps(data).encode()
        (self.root / name).write_bytes(raw)
        self.files[name] = dict(path=name, sha256=hashlib.sha256(raw).hexdigest())

    def sha(self, role):
        return self.files[role]["sha256"]

    def decode(self, cmd, **kwargs):
        roles = json.loads(cmd[cmd.index("--") + 1])
        self.decoded = list(roles)
        data = {}
        for k in roles:
            rgb = "anchor" if self.duplicate and k == "wheel_prior" else k
            meta = dict(rgb=rgb, pixels=self.pixels if k == "wheel_prior" else [12, 8])
            if k != "wheel_prior":
                meta["stats"] = {"前轮": [42, 43, 44]}
            data[k] = meta
        return subprocess.CompletedProcess(cmd, 0, stdout="DECODED " + json.dumps(data))

    def load(self, *, change_inputs=None, omit=None, historical=None, raw=None):
        for role, job in self.jobs.items():
            self.store(role + "_job", dict(job=job, png_sha256=self.sha(role)))
        old = {k: self.files[k] for k in ("reference", "prior", "prior_model", "prior_job", "swatches")}
        old.update(model=self.files["anchor_model"], main=self.files["anchor"], main_job=self.files["anchor_job"],
                   anchor=self.files["wheel_prior"], anchor_job=self.files["wheel_prior_job"],
                   anchor_model=self.files["wheel_prior_model"])
        old.update(historical or {})
        self.store("anchor_case", dict(asset="car", track_regressions=True, files=old))
        self.store("wheel_calibration", self.stamp)
        keys = ("model", "reference", "main", "wheel_prior", "wheel_prior_model", "anchor", "anchor_model",
                "swatches", "main_job", "wheel_prior_job", "anchor_job", "anchor_case", "wheel_calibration")
        inputs = {k: self.sha(k) for k in keys}
        inputs.update(change_inputs or {})
        self.store("wheel_samples", raw or dict(inputs=inputs, samples=self.samples))
        files = {k: v for k, v in self.files.items() if k != omit}
        case = dict(asset="car", motion=False, track_regressions=True, files=files, reports=[])
        path = self.root / "case.json"
        path.write_text(json.dumps(case))
        with patch.object(api["shutil"], "which", return_value="decoder"), \
                patch.object(subprocess, "run", side_effect=self.decode):
            return api["load_case"](path)

    def test_case_reads_both_baselines_and_decodes_contour_independently(self):
        request = self.load()
        self.assertIn("wheel_samples", request)
        self.assertIn("wheel_prior", self.decoded)
        self.assertEqual(request["wheel_samples"], self.samples)
        out = decide(request)
        self.assertEqual(out["route"][-4:], ["compare", "reconcile", "wheel_review", "collect"])
        self.assertEqual(out["comparison"]["targets"], [])
        self.assertEqual(out["wheel_comparison"]["targets"], LOSSES)
        del self.samples["main"]["upper"]
        partial = decide(self.load())
        self.assertEqual(partial["wheel_comparison"]["missing"], {"upper": ["main"]})

    def test_independent_calibration_catches_label_swaps_and_offsetting_changes(self):
        prior, anchor = self.samples["prior"], self.samples["anchor"]
        self.samples.update(prior=anchor, anchor=prior)
        with self.assertRaises(ValueError):
            self.load()
        self.samples.update(prior=prior, anchor=anchor)
        prior["upper"] = [11, 52, 93]  # Same mean absolute error as [12,52,92].
        with self.assertRaises(ValueError):
            self.load()
        prior["upper"] = [12, 52, 92]
        self.stamp["wheel"]["centre"].reverse()
        with self.assertRaises(ValueError):
            self.load()
        self.stamp["wheel"]["centre"].reverse()
        self.stamp["tyre"]["front"]["weaker"] = []
        with self.assertRaises(ValueError):
            self.load()
        self.stamp["tyre"]["front"]["weaker"] = LOSSES[:3]
        self.stamp["model"] = self.sha("wheel_prior_model")
        with self.assertRaises(ValueError):
            self.load()

    def test_reject_detached_files_reused_frame_or_camera_drift(self):
        with self.assertRaisesRegex(ValueError, "重复"):
            self.load(raw=b'{"inputs":{},"samples":{"main":{},"main":{}}}')
        with self.assertRaises(ValueError):
            self.load(historical={"anchor": self.files["prior"]})
        for key in ("wheel_samples", "wheel_prior", "wheel_prior_model", "wheel_prior_job", "wheel_calibration"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.load(omit=key)
        for key in ("anchor", "wheel_prior", "main_job", "wheel_calibration", "swatches", "anchor_case"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.load(change_inputs={key: self.sha("prior")})
        self.duplicate = True
        with self.assertRaisesRegex(ValueError, "像素"):
            self.load()
        self.duplicate = False
        self.pixels = [6, 4]
        with self.assertRaises(ValueError):
            self.load()
        self.pixels = [12, 8]
        changes = dict(camera="D2", frame=2, exposure=0.4, pixels=[6, 4], manual={"FL": 1},
                       threshold=0.5, sha256_source=self.sha("prior_model"), renderer_sha256="a" * 64)
        for key, value in changes.items():
            with self.subTest(key=key), patch.dict(self.jobs["wheel_prior"], {key: value}), \
                    self.assertRaises(ValueError):
                self.load()

    def test_cli_shows_five_separate_errors_without_awarding_a_scene_pass(self):
        self.load()
        command = ["quality_graph.py", "--case", str(self.root / "case.json"), "--check",
                   "--rag", str(self.root / "none")]
        output = io.StringIO()
        with patch.object(sys, "argv", command), patch.object(api["shutil"], "which", return_value="decoder"), \
                patch.object(subprocess, "run", side_effect=self.decode), redirect_stdout(output):
            status = api["main"]()
        self.assertEqual(status, 1)  # No general observations.
        for site in LOSSES:
            self.assertIn(site, output.getvalue())
        self.assertEqual(output.getvalue().count("2.0000 → 8.0000 → 1.0000"), 5)

    def test_missing_settings_and_invalid_pose_must_not_look_equal(self):
        # False == 0.0 and 16.0 == 16 in Python. Both break the job schema.
        for key, value in (("manual", {"FL": False}), ("depth", 16.0), ("pixels", [12.0, 8])):
            with self.subTest(key=key), patch.dict(self.jobs["wheel_prior"], {key: value}), \
                    self.assertRaises(ValueError):
                self.load()
        for job in self.jobs.values():
            del job["renderer_sha256"]
        with self.assertRaises(ValueError):
            self.load()

    def test_calibration_mean_cannot_contradict_the_saved_sites(self):
        self.stamp["tyre"]["rear"]["mean_abs"] = [0, 0]
        with self.assertRaises(ValueError):
            self.load()
        self.stamp["tyre"]["rear"]["mean_abs"] = [6.5, 3.5]
        self.assertEqual(self.load()["wheel_samples"], self.samples)

    def test_cli_cannot_silently_ignore_unbound_samples(self):
        self.load()
        path = self.root / "case.json"
        data = json.loads(path.read_text())
        data["files"] = {k: v for k, v in data["files"].items() if not k.startswith("wheel_")}
        data["wheel_samples"] = self.samples
        path.write_text(json.dumps(data))
        with patch.object(api["shutil"], "which", return_value="decoder"), \
                patch.object(subprocess, "run", side_effect=self.decode), self.assertRaisesRegex(ValueError, "wheel_samples"):
            api["load_case"](path)

    def test_rewritten_wheel_report_during_media_check_is_rejected(self):
        decode = self.decode

        def rewrite(cmd, **kwargs):
            output = decode(cmd, **kwargs)
            (self.root / "wheel_samples").write_text("{}")
            return output

        self.decode = rewrite
        with self.assertRaisesRegex(ValueError, "wheel_samples"):
            self.load()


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
