"""Offline regression tests for a follow-up to the archived Parade comparison."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import hashlib
from io import StringIO
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent / "studies" / "phantom-parade"
API = runpy.run_path(str(HERE / "quality_graph.py"))
decide = API["graph"].invoke
LOSSES = ["草坪", "风挡中段", "风挡左上", "前侧窗", "上折线", "车顶", "格栅整体",
          "围栏", "轮拱", "前侧全景", "前灯截带 1", "前灯截带 2", "中部网孔 P95"]


def fixture():
    """Use the real historical numbers and a hand-checkable synthetic candidate."""
    body = json.loads((ARCHIVE / "exterior.json").read_text(encoding="utf-8"))
    wheels = json.loads((ARCHIVE / "readings.json").read_text(encoding="utf-8"))
    for data in (body, wheels):
        data["prior"], data["anchor"] = data["anchor"], data["main"]
        data["main"] = deepcopy(data["reference"])
    body["prior_ev"] = body["anchor_ev"]
    del body["contour"]
    row = dict(tested=1, bad=0, note="fixture")
    # Public aggregate from the sealed component catalogue. Counts alone are insufficient.
    checks = {
        "wheel": dict(tested=336, bad=0, note="wheel fixture", objects={
            "wheels": dict(tested=336, bad=0, sha256="bebe7d55b1b7b4fb58d01af8a69c1a2041e1a5b2ab8c2d224e2ae5547c074c1e")}),
        "seat_contact": dict(tested=1477, bad=0, note="interior fixture", objects={
            "cabin": dict(tested=1243, bad=0, sha256="59a450e3edb9817da608b61e4bb0b893d5bf1654deb3517046d01b06734e23e7"),
            "door_trim": dict(tested=234, bad=0, sha256="7409ca51f619757a62aee7ebf7989d83cbb906bcbb02b22f39adc6d4d4044e1c")}),
    }
    return dict(asset="car", followup=True, photo_samples=body, wheel_samples=wheels,
                observations={k: [row.copy()] for k in decide({"asset": "car"})["rules"]},
                retention=checks)


class Followup(unittest.TestCase):
    def test_followup_cannot_omit_a_region_or_move_its_history(self):
        req = fixture()
        photo = req["photo_samples"]
        for role in ("reference", "prior", "anchor", "main"):
            del photo[role]["车顶"]
        del photo["recipe"]["regions"]["车顶"]
        result = decide(req)
        self.assertEqual(result["decision"], "collect")
        self.assertEqual(result["comparison"]["targets"], LOSSES)
        self.assertNotIn("车顶", result["comparison"]["recovered"])
        self.assertIn("车顶", result["comparison"]["missing"])
        self.assertIn("车顶", result["actions"][0]["objects"])
        photo["main"]["前侧窗"] = photo["prior"]["前侧窗"]
        self.assertEqual(decide(req)["decision"], "repair")

        for role in ("reference", "prior", "anchor", "main"):
            req = fixture()
            del req["photo_samples"][role]["草坪"]
            del req["wheel_samples"][role]["centre"]
            result = decide(req)
            self.assertEqual(result["decision"], "collect")
            self.assertEqual(result["comparison"]["missing"], {"草坪": [role]})
            self.assertEqual(result["wheel_comparison"]["missing"], {"centre": [role]})

        for field, item in (("photo_samples", "车顶"), ("wheel_samples", "upper")):
            req = fixture()
            body = req[field]
            body["prior"], body["anchor"] = body["anchor"], body["prior"]
            with self.subTest(reason="swap", field=field), self.assertRaises(ValueError):
                decide(req)
            for role in ("reference", "prior", "anchor"):
                req = fixture()
                req[field][role][item][0] += 0.001
                with self.subTest(field=field, role=role), self.assertRaises(ValueError):
                    decide(req)
        for key, value in (("camera", "D2"), ("pixels", [4810, 2742])):
            req = fixture()
            req["photo_samples"]["recipe"][key] = value
            with self.subTest(change=key), self.assertRaises(ValueError):
                decide(req)
        req = fixture()
        req["photo_samples"]["recipe"]["regions"]["车顶"]["box"][0] -= 1
        with self.assertRaises(ValueError):
            decide(req)

    def test_diagnostic_paths_are_per_observation_and_follow_the_actual_error(self):
        req = fixture()
        body = req["photo_samples"]
        body["main"] = deepcopy(body["anchor"])
        result = decide(req)
        for label in LOSSES:
            with self.subTest(place=label):
                row = result["comparison"]["regions"][label]
                self.assertIn("optics", row)
                item = row["optics"]
                self.assertTrue(item["control"] and item["watch"] and item["return_view"])
                self.assertTrue(set(item["watch"]) <= set(body["main"]))
                action, = [a for a in result["actions"] if label in a.get("regions", [])]
                self.assertEqual(action["optics"][label], item)
                self.assertIn(item["control"], action["instruction"])
        regions = result["comparison"]["regions"]
        self.assertIn("Above the hedge", regions["车顶"]["optics"]["control"])
        self.assertNotEqual(regions["前灯截带 1"]["optics"]["control"],
                            regions["前灯截带 2"]["optics"]["control"])
        self.assertEqual(regions["中部网孔 P95"]["optics"]["dominant"], "P95")
        self.assertEqual(regions["前侧全景"]["optics"]["dominant"], "B")
        self.assertLess(regions["前侧全景"]["optics"]["signed"], 0)
        body["main"]["前侧全景"] = [104., 72., 79.]
        changed = decide(req)["comparison"]["regions"]["前侧全景"]["optics"]
        self.assertEqual(changed["dominant"], "R")
        self.assertEqual(changed["signed"], 29.)
        body["main"] = deepcopy(body["reference"])
        passed = decide(req)
        self.assertEqual(passed["decision"], "review")
        self.assertEqual(passed["comparison"]["regions"]["前侧全景"]["optics"]["signed"], 0.)
        self.assertFalse(passed["actions"])

    def test_targets_are_historical_and_ties_are_still_repairs(self):
        request = fixture()
        photo = request["photo_samples"]
        photo["main"] = deepcopy(photo["prior"])
        before = deepcopy(request)
        out = decide(request)
        self.assertEqual(out["decision"], "repair")
        self.assertEqual(out["comparison"]["targets"], LOSSES)
        self.assertEqual(out["comparison"]["ties"], LOSSES)
        self.assertEqual(out["comparison"]["unresolved"], LOSSES)
        self.assertEqual(out["comparison"]["recovered"], [])
        self.assertFalse(out["comparison"]["new_regressions"])
        actions = [k for a in out["actions"] for k in a.get("regions", ())]
        self.assertCountEqual(actions, LOSSES)
        self.assertEqual(request, before)

        photo["main"] = deepcopy(photo["anchor"])
        replay = decide(request)["comparison"]
        self.assertEqual(replay["unresolved"], LOSSES)
        self.assertEqual(replay["ties"], [])
        self.assertEqual(len(replay["regions"]), 34)

        photo["main"] = deepcopy(photo["reference"])
        photo["main"]["车顶"] = photo["prior"]["车顶"]
        photo["main"]["前门"] = [255, 255, 255]
        result = decide(request)["comparison"]
        self.assertEqual(result["targets"], LOSSES)
        self.assertEqual(result["unresolved"], ["车顶"])
        self.assertEqual(result["new_regressions"], ["前门"])
        self.assertEqual(result["recovered"], [label for label in LOSSES if label != "车顶"])
        for label in LOSSES:
            self.assertIn("fieldwork", result["regions"][label])
        self.assertFalse(result["pixels_checked"])

    def test_cross_version_evidence_is_separate_and_failure_takes_priority(self):
        req = fixture()
        checks = req.pop("retention")
        missing = decide(req)
        self.assertEqual(missing["decision"], "collect")
        self.assertCountEqual(missing["retention_review"]["missing"], ["wheel", "seat_contact"])
        self.assertTrue(all(a["retention"] for a in missing["actions"]))
        req["retention"] = checks
        seat = checks["seat_contact"]
        seat["tested"] = 1243
        seat["objects"]["door_trim"]["tested"] = 0
        self.assertEqual(decide(req)["missing"], ["seat_contact"])
        seat["bad"] = seat["objects"]["cabin"]["bad"] = 1
        bad = decide(req)
        self.assertEqual(bad["decision"], "repair")
        self.assertEqual(bad["retention_review"]["failed"], ["seat_contact"])
        self.assertEqual(bad["retention_review"]["missing"], ["seat_contact"])
        self.assertEqual([(a["kind"], a["objects"]) for a in bad["actions"]],
                         [("repair", ["cabin"]), ("collect", ["door_trim"])])
        self.assertIn(bad["fieldwork"]["salon"]["repair"], bad["actions"][0]["instruction"])
        self.assertIn(bad["fieldwork"]["salon"]["check"], bad["actions"][1]["instruction"])
        seat["tested"] = 1477
        seat["objects"]["door_trim"]["tested"] = 234
        seat["bad"] = seat["objects"]["cabin"]["bad"] = 0
        self.assertEqual(decide(req)["decision"], "review")
        del req["observations"]["wheel"]
        self.assertEqual(decide(req)["missing"], ["wheel"])
        del req["observations"]
        self.assertEqual(decide(req)["decision"], "collect")
        self.assertEqual(decide({"asset": "car", "followup": True})["decision"], "collect")

    def test_incomplete_or_unsigned_aggregates_do_not_establish_retention(self):
        req = fixture()
        for key in req["retention"]:
            req["retention"][key] = dict(tested=1, bad=0, note="one",
                                         objects={"one": dict(tested=1, bad=0)})
        out = decide(req)
        self.assertEqual(out["decision"], "collect")
        self.assertCountEqual(out["retention_review"]["missing"], ["wheel", "seat_contact"])
        req = fixture()
        seat = req["retention"]["seat_contact"]
        del seat["objects"]["door_trim"]["sha256"]
        self.assertEqual(decide(req)["decision"], "collect")
        seat["objects"]["door_trim"]["sha256"] = seat["objects"]["cabin"]["sha256"]
        with self.assertRaises(ValueError):
            decide(req)
        req = fixture()
        wheel = req["retention"]["wheel"]
        wheel["tested"] = wheel["objects"]["wheels"]["tested"] = 335
        self.assertEqual(decide(req)["missing"], ["wheel"])
        self.assertEqual(decide(fixture())["decision"], "review")

    def test_wheels_compare_every_site_to_both_versions(self):
        req = fixture()
        samples = req["wheel_samples"]
        samples["main"] = deepcopy(samples["prior"])
        req["wheel_pixels_checked"] = True
        out = decide(req)
        result = out["wheel_comparison"]
        protected = ["upper", "shoulder", "front_panel", "rear_lower", "centre"]
        self.assertEqual(out["decision"], "repair")
        self.assertEqual(result["protected_targets"], protected)
        self.assertEqual(result["protected_unresolved"], protected)
        self.assertFalse(result["protected_recovered"])
        self.assertEqual(out["actions"][0]["wheel_regions"], protected)
        self.assertEqual(len(result["ties"]), 20)
        self.assertCountEqual(result["no_worse_than_prior"], samples["main"])
        self.assertCountEqual(result["weaker_than_anchor"], samples["main"])
        self.assertFalse(result["pixels_checked"])
        self.assertFalse(result["recovered"] or result["weaker_than_prior"])
        for name in protected:
            samples["main"][name] = samples["anchor"][name]
        photo = req["photo_samples"]
        photo["main"]["前门"] = photo["prior"]["前门"]
        out = decide(req)
        self.assertEqual(out["decision"], "review")
        self.assertEqual(out["wheel_comparison"]["protected_recovered"], protected)
        self.assertEqual(len(out["wheel_comparison"]["ties"]), 15)
        self.assertIn("前门", out["next_step"])
        self.assertIn("bead", out["next_step"])
        samples["main"]["centre"] = [0] * 12
        out = decide(req)
        self.assertEqual(out["decision"], "repair")
        self.assertEqual(out["wheel_comparison"]["weaker_than_prior"], ["centre"])
        self.assertEqual(out["actions"][0]["wheel_regions"], ["centre"])
        self.assertIn("轮心盖", out["actions"][0]["instruction"])
        del samples["main"]["upper"]
        out = decide(req)
        self.assertEqual(out["decision"], "repair")
        self.assertEqual(out["wheel_comparison"]["missing"], {"upper": ["main"]})
        self.assertNotIn("upper", out["wheel_comparison"]["protected_recovered"])
        self.assertEqual(len(out["wheel_comparison"]["no_worse_than_prior"]), 18)


    def test_unrequested_checks_cannot_leak_between_runs(self):
        run = decide
        if hasattr(API["graph"], "builder"):
            from langgraph.checkpoint.memory import InMemorySaver

            session = API["graph"].builder.compile(checkpointer=InMemorySaver())

            def run(req):
                return session.invoke(req, {"configurable": {"thread_id": "shared-baseline"}})

        req = fixture()
        self.assertEqual(run(req)["decision"], "review")
        del req["retention"]
        self.assertCountEqual(run(req)["missing"], ["wheel", "seat_contact"])
        del req["followup"], req["wheel_samples"], req["photo_samples"]
        old = run(req)
        self.assertEqual(old["decision"], "review")
        self.assertNotIn("retention_check", old["route"])
        self.assertFalse(old["retention_review"])

    def test_malformed_checks_and_unregistered_input_cannot_be_credited(self):
        req = fixture()
        for invalid in (dict(followup=1), dict(followup=False), dict(asset="vessel"),
                        dict(retention={"wheel_fit": {}}), dict(retention=None)):
            with self.subTest(keys=list(invalid)), self.assertRaises(ValueError):
                decide(dict(req, **invalid))
        checks = req["retention"]
        checks["wheel"]["tested"] += 1  # A component cannot be counted twice.
        with self.assertRaises(ValueError):
            decide(req)
        checks["wheel"]["tested"] -= 1
        del checks["wheel"]["objects"]
        self.assertEqual(decide(req)["missing"], ["wheel"])
        req = fixture()
        del req["photo_samples"]
        self.assertEqual(decide(req)["missing"], ["registration"])
        req = fixture()
        req["photo_samples"]["prior_ev"] = 0.25
        with self.assertRaises(ValueError):
            decide(req)
        del req["photo_samples"], req["wheel_samples"]
        self.assertCountEqual(decide(req)["missing"], ["registration", "wheel"])


class Probe(unittest.TestCase):
    def test_registered_grid_is_bound_only_to_the_four_selected_frames(self):
        try:
            import numpy
        except ModuleNotFoundError:
            self.skipTest("Sampling requires NumPy")

        class Pixels:
            def __len__(self):
                return 6

            def foreach_get(self, values):
                values[:] = [0, 0, 0, 1, 1, 1]

        # A tiny frame must be refused by the real frozen grid for each selected role.
        # No actual Blender session or image decoder is used.
        image = SimpleNamespace(size=(2, 1), pixels=Pixels(), colorspace_settings=SimpleNamespace(), source="FILE")
        loaded = []

        def load(path, **kwargs):
            loaded.append(path)
            return image

        images = SimpleNamespace(load=load, remove=lambda im: None)
        fake = SimpleNamespace(app=SimpleNamespace(background=True), data=SimpleNamespace(filepath="", images=images))
        script = str(HERE / "media_probe.py")
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules, bpy=fake):
            path = Path(tmp) / "sample.png"
            path.write_bytes(b"\x89PNG\r\n\x1a\n")

            def probe(*keys):
                roles = {key: str(path) for key in keys}
                args = [script, "--", json.dumps(roles), "--registered-wheels"]
                with patch.object(sys, "argv", args), redirect_stdout(StringIO()):
                    runpy.run_path(script, run_name="__main__")

            for role in ("prior", "reference", "anchor", "main", "wheel_prior"):
                with self.subTest(role=role), self.assertRaisesRegex(ValueError, "Mismatched sample grid"):
                    probe(role)
            probe("cockpit", "alternate", "wheel")
            loaded.clear()
            with self.assertRaisesRegex(ValueError, "Mismatched sample grid"):
                probe("prior", "wheel_prior")
            self.assertEqual(len(loaded), 2)  # Legacy prior skipped the wheel masks.


class Case(unittest.TestCase):
    """Exercise the public case reader with small files and a decoder stand-in."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.case = dict(asset="car", motion=False, followup=True, track_regressions=True, files={}, reports=[])
        self.data = fixture()
        self.body = self.data["photo_samples"]
        self.files = self.case["files"]
        self.store("reference", b"photo")
        self.store("swatches", dict(self.body["recipe"], reference=self.sha("reference"), prior="d" * 64))
        for role in ("prior", "anchor", "main"):
            source = "model" if role == "main" else role + "_model"
            self.store(source, source.encode())
            self.store(role, role.encode())
            job = dict(camera=self.body["recipe"]["camera"], pixels=self.body["recipe"]["pixels"],
                       manual=dict(FL=0.0), frame=1, exposure=self.body["main_ev"],
                       samples_limit=256, threshold=0.006, depth=16, renderer_sha256="f" * 64,
                       sha256_source=self.sha(source))
            self.store(role + "_job", dict(job=job, png_sha256=self.sha(role)))
        old = dict(reference=self.files["reference"], swatches=self.files["swatches"], prior=dict(sha256="d" * 64),
                   anchor=self.files["prior"], anchor_model=self.files["prior_model"], anchor_job=self.files["prior_job"],
                   main=self.files["anchor"], model=self.files["anchor_model"], main_job=self.files["anchor_job"])
        self.store("anchor_case", dict(asset="car", track_regressions=True, files=old))
        self.pin = self.sha("anchor_case")
        # Use a small fake inventory, pinning it only for this CLI test. Never
        # write real assembly records or a real model into the public fixtures.
        helper = API["helper"]("followup")
        groups = {"wheels": 336, "cabin": 1243, "door_trim": 234, "all": 1813}
        static = dict(groups={k: dict(objects=n, fingerprints=dict(geometry=k)) for k, n in groups.items()},
                      wheels={k: dict(objects=84) for k in ("FL", "FR", "RL", "RR")},
                      cabin={str(i): [i] for i in range(25)}, doors={"FL": dict(trim=62)},
                      scenes={"D1": dict(camera="D1", frame=1, wheel_parts=336, protected=1813,
                                         protected_world_visibility_sha256="c" * 64, probes_sha256="d" * 64)})
        base = dict(capture=dict(model=dict(sha256=self.sha("anchor_model")), blender="4.5.18 LTS",
                                 observations=dict(sha256="a" * 64)), static=static)
        self.store("retention_base", base)
        self.proof = dict(status="pass", original=dict(sha256=self.sha("retention_base")),
                          original_sha256=self.sha("anchor_model"), allowed_changes=1,
                          candidate=dict(model=dict(sha256=self.sha("model")), blender="4.5.18 LTS",
                                         observations=dict(sha256="b" * 64), native=dict(returncode=0)),
                          blocked=0, unexpected=0, missing=0, static=deepcopy(static))
        catalogue = {key: {name: (groups[name], helper.digest([
            static["groups"][name], static["doors" if name == "door_trim" else name]])) for name in names}
                     for key, names in helper.GROUPS.items()}
        for key, value in (("GROUPS", catalogue), ("RETENTION_BASE", self.sha("retention_base"))):
            change = patch.object(helper, key, value)
            change.start()
            self.addCleanup(change.stop)
        self.store("retention_proof", self.proof)
        self.report = dict(inputs={k: self.sha(k) for k in
                                   ("anchor_case", "model", "anchor_model", "retention_base", "retention_proof")},
                           checks=helper.retention_checks(self.proof))
        self.store("retention", self.report)
        self.roles = []
        self.path = self.root / "case.json"

    def store(self, name, obj):
        data = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        (self.root / name).write_bytes(data)
        self.files[name] = dict(path=name, sha256=hashlib.sha256(data).hexdigest())

    def sha(self, role):
        return self.files[role]["sha256"]

    def decode(self, cmd, **kwargs):
        self.assertIn("--registered-wheels", cmd)
        roles = json.loads(cmd[cmd.index("--") + 1])
        self.roles.append(set(roles))
        decoded = {k: dict(rgb=k, pixels=self.body["recipe"]["pixels"],
                           wheel=self.data["wheel_samples"][k], stats=self.body[k]) for k in roles}
        return subprocess.CompletedProcess(cmd, 0, stdout="DECODED " + json.dumps(decoded))

    def load(self, cli=False):
        self.path.write_text(json.dumps(self.case))
        with patch.object(API["helper"]("followup"), "REGISTERED_CASE", self.pin), \
                patch.object(API["shutil"], "which", return_value="decoder"), \
                patch.object(subprocess, "run", side_effect=self.decode):
            if not cli:
                return API["load_case"](self.path)
            command = ["quality_graph.py", "--case", str(self.path), "--check", "--json",
                       "--rag", str(self.root / "absent")]
            if cli == "text":
                command.remove("--json")
            out, err = StringIO(), StringIO()
            with patch.object(sys, "argv", command), redirect_stdout(out), redirect_stderr(err):
                try:
                    status = API["main"]()
                except SystemExit as exc:
                    status = exc.code
            # Missing the general workshop evidence. The comparison itself must run.
            self.assertEqual(status, 1, err.getvalue())
            return out.getvalue() if cli == "text" else json.loads(out.getvalue())

    def test_shared_baseline_decodes_four_groups_from_the_sealed_lineage(self):
        out = self.load(cli=True)
        self.assertEqual(self.roles, [{"reference", "prior", "anchor", "main"}])
        self.assertEqual(out["decision"], "collect")
        self.assertEqual(out["retention_review"]["checks"], self.report["checks"])
        self.assertEqual(out["comparison"]["recovered"], LOSSES)
        self.assertEqual(len(out["wheel_comparison"]["no_worse_than_prior"]), 20)
        # Plain JSON, edited data and a changed model have no decoder provenance.
        req = self.load()
        for k in ("comparison", "wheel_comparison"):
            self.assertFalse(decide(json.loads(json.dumps(req)))[k]["pixels_checked"])
            self.assertFalse(decide(dict(req, model_sha256="0" * 64))[k]["pixels_checked"])
        req["photo_samples"]["main"]["车顶"] = [1, 2, 3]
        req["wheel_samples"]["main"]["centre"][0] = 0
        out = decide(req)
        self.assertFalse(out["comparison"]["pixels_checked"])
        self.assertFalse(out["wheel_comparison"]["pixels_checked"])

    def test_no_grid_on_unregistered_input_or_incomplete_old_sources(self):
        with patch.object(self, "pin", "0" * 64), self.assertRaisesRegex(ValueError, "配准"):
            self.load()
        for key in ("wheel_prior", "wheel_samples", "wheel_calibration"):
            with self.subTest(key=key), patch.dict(self.files, {key: self.files["swatches"]}), \
                    self.assertRaises(ValueError):
                self.load()
        for key in ("prior", "swatches", "reference", "anchor_model", "anchor_job"):
            with self.subTest(key=key), patch.dict(self.files, {key: self.files["main"]}), \
                    self.assertRaisesRegex(ValueError, key):
                self.load()
        self.assertFalse(self.roles)

    def test_reject_capture_drift_stale_report_and_mutation_during_decode(self):
        for key in ("model", "anchor_case", "anchor_model"):
            with self.subTest(key=key), patch.dict(self.report["inputs"], {key: "a" * 64}), \
                    self.assertRaisesRegex(ValueError, "保留"):
                self.store("retention", self.report)
                self.load()
        self.store("retention", self.report)
        with patch.dict(self.case, retention=self.report["checks"]), self.assertRaisesRegex(ValueError, "retention"):
            self.load()
        job = json.loads((self.root / "main_job").read_bytes())
        for key, value in (("exposure", 0.2), ("manual", {"FL": False}), ("samples_limit", 12), ("depth", 8)):
            with self.subTest(key=key), patch.dict(job["job"], {key: value}), self.assertRaises(ValueError):
                self.store("main_job", job)
                self.load()
        self.store("main_job", job)
        self.assertFalse(self.roles)
        decode = self.decode

        def replace_report(*args, **kwargs):
            (self.root / "retention").write_text("{}")
            return decode(*args, **kwargs)

        with patch.object(self, "decode", replace_report), self.assertRaisesRegex(ValueError, "retention"):
            self.load()

    def test_retention_requires_both_bound_sources_and_the_real_measured_groups(self):
        self.assertTrue(self.load()["retention"])
        for field in ("retention_base", "retention_proof"):
            with self.subTest(missing=field), patch.dict(self.files):
                del self.files[field]
                out = self.load(cli=True)
                self.assertCountEqual(out["retention_review"]["missing"], ["wheel", "seat_contact"])
        for source in ("retention_base", "retention_proof"):
            with self.subTest(detached=source), patch.dict(self.report["inputs"], {source: "0" * 64}), \
                    self.assertRaises(ValueError):
                self.store("retention", self.report)
                self.load()
        for path, changed in (
            (("original_sha256",), self.sha("model")), (("candidate", "model", "sha256"), self.sha("anchor_model")),
            (("original", "sha256"), "0" * 64), (("blocked",), False), (("unexpected",), 1),
            (("missing",), 1), (("status",), "fail"), (("static", "groups", "all", "objects"), 1800),
            (("static", "groups", "cabin", "objects"), 1242),
            (("static", "groups", "wheels", "fingerprints", "geometry"), "changed"),
            (("static", "wheels", "FL", "objects"), 83), (("static", "cabin", "1"), [0]),
            (("static", "doors", "FL", "trim"), 0), (("static", "scenes", "D1", "frame"), 2),
        ):
            proof = deepcopy(self.proof)
            field = proof
            for name in path[:-1]:
                field = field[name]
            field[path[-1]] = changed
            self.store("retention_proof", proof)
            self.report["inputs"]["retention_proof"] = self.sha("retention_proof")
            self.store("retention", self.report)
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.load()

    def test_a_reformatted_or_regrouped_retention_report_is_not_a_static_check(self):
        inputs = dict(self.report["inputs"], main=self.sha("main"), reference=self.sha("reference"))
        seat = self.report["checks"]["seat_contact"]
        altered = deepcopy(seat)
        del altered["scope"]
        altered["objects"]["seat backs"] = altered["objects"].pop("cabin")
        self.case["reports"] = []
        for checks in (self.report["checks"], {"seat_contact": seat}, {"seat_contact": altered}):
            copy = json.dumps(dict(inputs=inputs, checks=checks), indent=3, sort_keys=True).encode()
            self.store("copy", copy)
            self.case["reports"] = [self.files.pop("copy")]
            with self.subTest(checks=list(checks)), self.assertRaisesRegex(ValueError, "跨版"):
                self.load()
        # A regular observation may list every file as an input, including
        # the retention files, without reusing their measured groups.
        self.store("ordinary", dict(inputs=inputs, checks={
            "seat_contact": dict(tested=1, bad=0, note="stitch", objects={"piping": dict(tested=1, bad=0)})}))
        self.case["reports"] = [self.files.pop("ordinary")]
        self.assertEqual(self.load()["observations"]["seat_contact"][0]["note"], "stitch")

    def test_candidate_capture_must_be_fresh_and_well_formed(self):
        source = self.proof["candidate"]["observations"]
        for digest in ("", "a" * 64, 0):
            with self.subTest(digest=digest), patch.dict(source, sha256=digest), self.assertRaises(ValueError):
                self.store("retention_proof", self.proof)
                self.report["inputs"]["retention_proof"] = self.sha("retention_proof")
                self.store("retention", self.report)
                self.load()

    def test_retention_attachment_cannot_change_during_decode(self):
        self.store("seams", b"verified component probes")
        self.report["inputs"]["seams"] = self.sha("seams")
        self.store("retention", self.report)
        decoded = self.load()
        self.assertTrue(decoded["retention"])
        decode = self.decode

        def replace_parts(*args, **kwargs):
            (self.root / "seams").write_bytes(b"other report")
            return decode(*args, **kwargs)

        with patch.object(self, "decode", replace_parts), self.assertRaisesRegex(ValueError, "seams"):
            self.load()

    def test_missing_retention_collects_but_missing_decoded_sites_are_errors(self):
        del self.files["retention"]
        out = self.load(cli=True)
        self.assertCountEqual(out["retention_review"]["missing"], ["wheel", "seat_contact"])
        del self.data["wheel_samples"]["prior"]["upper"]
        with self.assertRaisesRegex(ValueError, "取样不完整"):
            self.load()

    def test_cli_identifies_each_unresolved_region_even_at_a_tie(self):
        self.body["main"] = deepcopy(self.body["prior"])
        text = self.load(cli="text")
        for label in LOSSES:
            self.assertIn("[返工] " + label + "  ", text)
        self.assertIn("跨版保留 轮组", text)
        self.assertIn("跨版保留 内饰", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
