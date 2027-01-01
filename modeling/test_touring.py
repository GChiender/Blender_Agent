"""Follow-up comparisons and close-up checks using synthetic observations."""

import copy
import hashlib
import json
import os
import shutil
from pathlib import Path
import runpy
import tempfile
import unittest

api = runpy.run_path(str(Path(__file__).with_name("quality_graph.py")))
decide = api["graph"].invoke


media_tests = unittest.skipUnless(
    os.environ.get("BLENDER_MEDIA_TESTS") == "1" and shutil.which("blender"),
    "Set BLENDER_MEDIA_TESTS=1 to run the optional Blender decoder checks",
)


def examples():
    # The previous version improved the lights but lost the recess. The new
    # handle has only partly recovered. Do not average these together.
    swatches = {
        "门把手邻域": dict(rule="small_parts", box=[0, 0, 5, 4]),
        "灯罩边缘": dict(rule="inlet", box=[5, 0, 9, 4]),
        "前侧窗": dict(rule="glass", box=[9, 0, 13, 4]),
    }

    def colors(a, b, c):
        return {k: [80 + v, 80, 80] for k, v in zip(swatches, (a, b, c))}

    stamps = dict(
        recipe=dict(camera="D1", pixels=[13, 4], regions=swatches),
        main_ev=0.4,
        prior_ev=0.35,
        anchor_ev=0.4,
        prior=colors(2, 45, 5),
        anchor=colors(20, 14, 8),
        main=colors(4, 5, 3),
        reference=colors(0, 0, 0),
    )
    observations = {k: [dict(tested=1, bad=0, note="fixture")] for k in decide({"asset": "car"})["rules"]}
    return dict(asset="car", observations=observations, photo_samples=stamps)


class FollowUp(unittest.TestCase):
    def test_partial_recovery_routes_back_to_specific_work(self):
        req = examples()
        out = decide(req)
        self.assertEqual(out["decision"], "repair")
        self.assertIn("reconcile", out["route"])
        self.assertEqual(out["route"][-2], "repair_assembly")
        self.assertEqual(out["failed"], ["small_parts"])
        self.assertEqual(out["comparison"]["targets"], ["门把手邻域", "前侧窗"])
        self.assertEqual(out["comparison"]["unresolved"], ["门把手邻域"])
        (action,) = out["actions"]
        self.assertEqual(action["objects"], ["门把手邻域"])
        self.assertIn("凹槽", action["instruction"])
        self.assertEqual(out["comparison"]["regions"]["门把手邻域"]["change_from_anchor"], -16.0)
        self.assertEqual(out["comparison"]["regions"]["前侧窗"]["change_from_anchor"], -5.0)

    def test_old_triplet_is_informational_and_new_set_cannot_hide_a_loss(self):
        req = examples()
        p = req["photo_samples"]
        p["main"]["门把手邻域"] = [81, 80, 80]
        p["main"]["灯罩边缘"] = [130, 80, 80]
        out = decide(req)
        self.assertEqual(out["comparison"]["unresolved"], [])
        self.assertEqual(out["comparison"]["new_regressions"], ["灯罩边缘"])
        self.assertIn("灯罩", out["actions"][0]["instruction"])
        self.assertEqual(out["decision"], "repair")
        for key in ("anchor", "anchor_ev"):
            del p[key]
        self.assertEqual(decide(req)["decision"], "review")

    def test_nominal_recovery_does_not_overrule_physical_defect_or_missing_input(self):
        req = examples()
        req["photo_samples"]["main"]["门把手邻域"] = [81, 80, 80]
        self.assertEqual(decide(req)["decision"], "review")
        del req["observations"]["glass"]
        self.assertEqual(decide(req)["decision"], "collect")
        req["observations"]["surface"][0]["bad"] = 1
        self.assertEqual(decide(req)["route"][-2], "repair_geometry")
        for data in (
            dict(anchor_ev=False),
            dict(anchor_ev=0.42),
            dict(anchor={}),
            dict(anchor={**req["photo_samples"]["anchor"], "前侧窗": [False] * 3}),
        ):
            with self.subTest(data=data), self.assertRaises(ValueError):
                decide(dict(req, photo_samples={**req["photo_samples"], **data}))


def bars(v):
    import struct
    import zlib

    def chunk(key, content):
        return (
            struct.pack(">I", len(content)) + key + content + struct.pack(">I", zlib.crc32(key + content))
        )

    pixels = b"".join(b"\0" + bytes([v, 80, 79 + y]) * 13 for y in range(4))
    header = struct.pack(">IIBBBBB", 13, 4, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(pixels))
        + chunk(b"IEND", b"")
    )


class Lineage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.case = dict(asset="car", motion=False, reports=[], files={}, track_regressions=True)
        self.f = self.case["files"]
        self.store("reference", bars(80))
        for k, s, v in (
            ("prior", "prior_model", 82),
            ("anchor", "anchor_model", 99),
            ("main", "model", 81),
        ):
            self.store(s, s.encode())
            self.store(k, bars(v))
            self.job(k, s)
        self.store(
            "swatches",
            dict(
                examples()["photo_samples"]["recipe"],
                reference=self.f["reference"]["sha256"],
                prior=self.f["prior"]["sha256"],
            ),
        )
        old = {
            key.replace("anchor_model", "model").replace("anchor", "main"): self.f[key]
            for key in (
                "anchor",
                "anchor_job",
                "anchor_model",
                "prior",
                "prior_job",
                "prior_model",
                "swatches",
                "reference",
            )
        }
        self.store("anchor_case", dict(files=old, asset="car", motion=False))

    def job(self, k, s, ev=0.4):
        self.store(
            k + "_job",
            dict(
                png_sha256=self.f[k]["sha256"],
                job=dict(
                    sha256_source=self.f[s]["sha256"], pixels=[13, 4], camera="D1", frame=1, exposure=ev
                ),
            ),
        )

    def store(self, k, x):
        data = x if isinstance(x, bytes) else json.dumps(x).encode()
        (self.folder / k).write_bytes(data)
        self.f[k] = dict(path=k, sha256=hashlib.sha256(data).hexdigest())

    def load(self):
        path = self.folder / "case.json"
        path.write_text(json.dumps(self.case))
        return api["load_case"](path)

    @media_tests
    def test_replay_decodes_preceding_delivery_and_freezes_its_swatches(self):
        data = self.load()
        out = decide(data)
        self.assertIn("reconcile", out["route"])
        self.assertEqual(len(out["comparison"]["targets"]), 3)
        self.assertEqual(out["comparison"]["unresolved"], [])
        self.assertEqual(out["decision"], "collect")
        self.assertEqual(out["comparison"]["regions"]["门把手邻域"]["anchor_error"], 19.0)
        recipe = json.loads((self.folder / "swatches").read_bytes())
        recipe["regions"].pop("门把手邻域")
        self.store("swatches", recipe)
        with self.assertRaisesRegex(ValueError, "swatches"):
            self.load()


class CloseUps(unittest.TestCase):
    def test_general_wheel_pass_does_not_replace_the_fitted_tyre_or_upholstery(self):
        request = examples()
        request.pop("photo_samples")
        request["details"] = ["tyre", "salon"]
        out = decide(request)
        self.assertEqual(out["decision"], "collect")
        self.assertEqual(set(out["missing"]), {"wheel", "seat_contact"})
        self.assertIn("closeups", out["route"])
        self.assertEqual({part for a in out["actions"] for part in a["details"]}, {"tyre", "salon"})
        rows = request["observations"]
        item = dict(tested=1, bad=0, note="fixture", objects={"rubber": dict(tested=1, bad=0)})
        rows["wheel"].append(dict(item, detail="tyre"))
        rows["seat_contact"].append(
            dict(item, detail="salon", tested=1, bad=1, objects={"bolster": dict(tested=1, bad=1)})
        )
        out = decide(request)
        self.assertEqual(out["decision"], "repair")
        self.assertEqual(out["actions"][0]["details"], ["salon"])
        self.assertIn("肩部", out["actions"][0]["instruction"])
        self.assertIn("bolster", out["actions"][0]["objects"])
        rows["seat_contact"][-1] = dict(item, detail="salon")
        self.assertEqual(decide(request)["decision"], "review")
        rows["seat_contact"] = [rows["seat_contact"][-1]]
        self.assertIn("seat_contact", decide(request)["missing"])

    def test_unknown_detail_wrong_assignment_and_repeat_are_invalid(self):
        request = examples()
        request.pop("photo_samples")
        for details in (["unknown"], ["tyre", "tyre"], ["salon", 123], "tyre"):
            with self.subTest(details=details), self.assertRaises(ValueError):
                decide(dict(request, details=details))
        item = dict(tested=1, bad=0, note="fixture", objects={"ring": dict(tested=1, bad=0)}, detail="tyre")
        for k, rows in (
            ("wheel_fit", [item]),
            ("wheel", [item, item]),
            ("wheel", [dict(item, objects={})]),
        ):
            with self.subTest(key=k), self.assertRaises(ValueError):
                obs = copy.deepcopy(request["observations"])
                obs[k].extend(rows)
                decide(dict(request, details=["tyre"], observations=obs))

    @media_tests
    def test_new_evidence_roles_are_not_inferred_from_an_old_wide_shot(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)

            def save(k, x):
                data = x if isinstance(x, bytes) else json.dumps(x).encode()
                (root / k).write_bytes(data)
                return dict(path=k, sha256=hashlib.sha256(data).hexdigest())

            files = {"model": save("car", b"portable fixture")}
            record = dict(asset="car", motion=False, files=files, reports=[], details=["salon"])

            def check():
                save("case", record)
                return decide(api["load_case"](root / "case"))

            def attach(k, v, cam):
                files[k] = save(k, bars(v))
                job = dict(pixels=[13, 4], camera=cam, sha256_source=files["model"]["sha256"])
                files[k + "_job"] = save(k + "_job", dict(job=job, png_sha256=files[k]["sha256"]))

            def report():
                inputs = {k: f["sha256"] for k, f in files.items()}
                item = dict(
                    tested=1,
                    bad=0,
                    note="fixture",
                    detail="salon",
                    objects={"seams": dict(tested=1, bad=0)},
                )
                record["reports"] = [save("seam_check", dict(inputs=inputs, checks={"seat_contact": item}))]

            missing = check()
            self.assertIn("closeups", missing["route"])
            attach("seat", 82, "D7")
            report()
            with self.assertRaisesRegex(ValueError, "upholstery"):
                check()
            attach("upholstery", 81, "D9")
            with self.assertRaisesRegex(ValueError, "upholstery"):
                check()
            report()
            self.assertEqual(check()["decision"], "collect")
            for v, c in [(82, "D9"), (81, "D7")]:
                with self.subTest(view=c), self.assertRaises(ValueError):
                    attach("upholstery", v, c)
                    report()
                    check()


class Protections(unittest.TestCase):
    def test_local_file_lineage_and_measurement_recipe(self):
        case = Lineage("test_replay_decodes_preceding_delivery_and_freezes_its_swatches")
        case.setUp()
        self.addCleanup(case.doCleanups)
        bound = {key: entry["sha256"] for key, entry in case.f.items()}
        paths = {key: case.folder / entry["path"] for key, entry in case.f.items()}
        api["verify_lineage"](case.case, bound, paths)
        sample = api["photo_spec"](bound, paths)
        self.assertEqual(sample["main_ev"], sample["anchor_ev"])
        self.assertEqual(sample["recipe"]["pixels"], [13, 4])
        bound["swatches"] = "f"*64
        with self.assertRaisesRegex(ValueError, "swatches"):
            api["verify_lineage"](case.case, bound, paths)

    def test_reject_detached_history_or_exposure_change(self):
        def trial():
            case = Lineage("test_replay_decodes_preceding_delivery_and_freezes_its_swatches")
            case.setUp()
            self.addCleanup(case.doCleanups)
            return case

        for k in ("anchor", "anchor_model", "anchor_job", "anchor_case"):
            case = trial()
            del case.f[k]
            with self.subTest(role=k), self.assertRaises(ValueError):
                case.load()
        case = trial()
        case.job("main", "model", 0.41)
        with self.assertRaisesRegex(ValueError, "exposure"):
            case.load()
        case = trial()
        case.case["track_regressions"] = False
        with self.assertRaisesRegex(ValueError, "track_regressions"):
            case.load()

    def test_car_lessons_do_not_leak_into_a_ceramic_or_human_plan(self):
        car = decide({"asset": "car"})
        for name, data in car["fieldwork"].items():
            with self.subTest(part=name):
                self.assertTrue(set(data["source"]) <= set(api["BOOK"]["resources"]))
                self.assertIn(data["rule"], car["rules"])
                self.assertGreaterEqual(len(set(data["views"])), 2)
        for asset in ("human", "vessel", "robot"):
            self.assertFalse(decide({"asset": asset})["fieldwork"])
            with self.assertRaises(ValueError):
                decide({"asset": asset, "details": ["salon"]})


class Delivery(unittest.TestCase):
    def test_equal_to_baseline_is_recovered_but_visible_as_tie(self):
        req = examples()
        sample = req["photo_samples"]
        sample["main"]["门把手邻域"] = list(sample["prior"]["门把手邻域"])
        decision = decide(req)
        self.assertEqual(decision["comparison"]["unresolved"], [])
        self.assertEqual(decision["comparison"]["ties"], ["门把手邻域"])
        self.assertEqual(decision["decision"], "review")
        sample["main"]["门把手邻域"][0] += 1
        self.assertEqual(decide(req)["comparison"]["unresolved"], ["门把手邻域"])

    def test_detail_sources_are_resolved_for_the_right_asset(self):
        plan = decide({"asset": "car"})
        for feature in plan["fieldwork"].values():
            for key in feature["source"]:
                self.assertIn(key, plan["reading"][feature["rule"]])
                self.assertIn(key, plan["references"])
        self.assertFalse(decide({"asset": "coin"})["fieldwork"])


class Supplemental(unittest.TestCase):
    @media_tests
    def test_optional_stills_must_still_belong_to_the_car(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            files = {}

            def store(k, data):
                if isinstance(data, dict):
                    data = json.dumps(data).encode()
                (root / k).write_bytes(data)
                files[k] = dict(path=k, sha256=hashlib.sha256(data).hexdigest())

            def inspect():
                path = root / "case"
                path.write_text(json.dumps(dict(asset="car", motion=False, reports=[], files=files)))
                return decide(api["load_case"](path))

            store("model", b"current")
            self.assertEqual(inspect()["decision"], "collect")
            store("wheel", bars(82))
            job = dict(pixels=[13, 4], camera="Rim", sha256_source=hashlib.sha256(b"old").hexdigest())
            store("wheel_job", dict(job=job, png_sha256=files["wheel"]["sha256"]))
            with self.assertRaisesRegex(ValueError, "实渲"):
                inspect()
            job["sha256_source"] = files["model"]["sha256"]
            store("wheel_job", dict(job=job, png_sha256=files["wheel"]["sha256"]))
            self.assertEqual(inspect()["decision"], "collect")
            del files["wheel"]
            with self.assertRaisesRegex(ValueError, "wheel"):
                inspect()


class Readout(unittest.TestCase):
    def test_cli_plan_identifies_details_and_required_views(self):
        import sys, subprocess

        tool = Path(__file__).with_name("quality_graph.py")
        result = subprocess.run(
            [sys.executable, "-IB", tool, "--asset", "car"], capture_output=True, text=True, check=True
        )
        for term in ("tyre", "speaker", "门把手邻域", "upholstery"):
            self.assertIn(term, result.stdout)
        # The detailed plan now exceeds the old tail window. Check the full
        # interface and require every component with its own ordered views.
        lines = result.stdout.splitlines()
        for name, details in api["BOOK"]["fieldwork"].items():
            label = "、".join(details["labels"]) or details["rule"]
            header = f'[{name}] {label}  需核对 {"、".join(details["views"])}'
            self.assertEqual(lines.count(header), 1, name)


class WorkshopLessons(unittest.TestCase):
    def test_cockpit_obstruction_and_new_losses_go_to_the_actual_craft(self):
        req = examples()
        req.pop("photo_samples")
        req["details"] = ["controls"]
        plan = decide({"asset": "car"})
        self.assertIn("controls", plan["fieldwork"])
        out = decide(req)
        self.assertEqual(out["decision"], "collect")
        self.assertIn("首个", out["actions"][0]["instruction"])
        req["observations"]["small_parts"].append(
            dict(
                detail="controls",
                tested=1,
                bad=1,
                note="fixture",
                objects={"wheel switch": dict(tested=1, bad=1)},
            )
        )
        result = decide(req)
        self.assertIn("滚轮", result["actions"][0]["instruction"])
        self.assertEqual(result["decision"], "repair")
        for label, key, topic in (
            ("下围", "material", "漆"),
            ("围栏", "light", "草"),
            ("上部网孔 P95", "inlet", "孔"),
            ("格栅上沿", "material", "金属"),
            ("上折线", "material", "曲率"),
            ("前侧全景", "views", "透视"),
        ):
            with self.subTest(zone=label):
                row = examples()
                z = row["photo_samples"]
                old = "灯罩边缘"
                z["recipe"]["regions"][label] = dict(z["recipe"]["regions"].pop(old), rule=key)
                for k in ("reference", "prior", "main", "anchor"):
                    z[k][label] = z[k].pop(old)
                z["main"][label] = [144, 80, 80]
                d = decide(row)
                self.assertEqual(d["comparison"]["new_regressions"], [label])
                r = d["comparison"]["regions"][label]
                self.assertIn("fieldwork", r)
                self.assertIn(topic, r["method"])
                self.assertTrue(any(r["method"] in a["instruction"] for a in d["actions"]))


class CameraInputs(unittest.TestCase):
    def test_pose_validation_precedes_blender_import(self):
        validate = runpy.run_path(str(Path(__file__).parent / "touring/cameras.py"))["validate"]
        pose = dict(name="detail", position=[0, -4, 0], aim=[0, 0, 0], sensor_mm=32,
                    near_m=0.1, far_m=20, lens_mm=50, focus_m=4, f_stop=8)
        self.assertEqual(validate({"detail": pose}), {"detail"})
        for change in [dict(aim=pose["position"]), dict(f_stop=False), dict(focus_m=20),
                       dict(position=[0, float("nan"), 0]), dict(near_m=0), dict(lens_mm=-1)]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate({"detail": dict(pose, **change)})
        with self.assertRaises(ValueError):
            validate({"main": pose, "alternate": pose})

    def test_focus_and_projection_change_the_record(self):
        from types import SimpleNamespace

        optics = runpy.run_path(str(Path(__file__).parent / "touring/measure.py"))["optics"]
        dof = SimpleNamespace(use_dof=True, focus_distance=4, focus_object=None,
                              aperture_fstop=8, aperture_blades=0)
        data = SimpleNamespace(type="PERSP", sensor_fit="AUTO", clip_start=0.1, clip_end=20,
                               lens=50, sensor_width=32, shift_x=0, shift_y=0, dof=dof)
        camera = SimpleNamespace(type="CAMERA", data=data,
                                 matrix_world=[[float(i == j) for i in range(4)] for j in range(4)])
        original = optics(camera)
        dof.focus_distance = 5
        self.assertNotEqual(original, optics(camera))
        dof.focus_distance = 4
        data.clip_end = 25
        self.assertNotEqual(original, optics(camera))
        dof.focus_object = object()
        with self.assertRaises(ValueError):
            optics(camera)


class ComplementaryCameras(unittest.TestCase):
    def test_every_closeup_requires_its_own_picture(self):
        plan = {view for item in api["BOOK"]["fieldwork"].values() for view in item["views"]}
        for key in plan:
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError, key):
                    api["verify_media"]({}, {key + "_job": Path("unpaired")})

    @media_tests
    def test_accessories_use_the_same_vehicle(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            picture = bars(146)
            job = dict(
                pixels=[13, 4], camera="Detail", sha256_source=hashlib.sha256(b"previous").hexdigest()
            )
            for key in ["belt", "armrest", "dash"]:
                files = {}
                for name, data in (
                    ("model", b"current"),
                    (key, picture),
                    (
                        key + "_job",
                        json.dumps(dict(job=job, png_sha256=hashlib.sha256(picture).hexdigest())).encode(),
                    ),
                ):
                    (root / name).write_bytes(data)
                    files[name] = dict(path=name, sha256=hashlib.sha256(data).hexdigest())
                path = root / "case"
                path.write_text(json.dumps(dict(asset="car", motion=False, reports=[], files=files)))
                with self.subTest(key=key), self.assertRaisesRegex(ValueError, "实渲"):
                    decide(api["load_case"](path))


class ReviewFindings(unittest.TestCase):
    def test_hidden_fit_defects_block_even_when_the_full_car_is_clean(self):
        for detail, station, topic in (
            ("wiper", "glass", "胶唇"),
            ("key_seat", "wheel_fit", "支承"),
            ("caps", "surface", "封口"),
            ("spokes", "surface", "倒角"),
            ("glass_lot", "glass", "共享"),
            ("optical_gate", "views", "裁剪"),
        ):
            with self.subTest(detail=detail):
                r = examples()
                del r["photo_samples"]
                self.assertIn(detail, decide(r)["fieldwork"])
                r["details"] = [detail]
                self.assertIn(station, decide(r)["missing"])
                r["observations"][station].append(
                    dict(
                        detail=detail,
                        tested=4,
                        bad=1,
                        note="fixture",
                        objects={"real observation": dict(tested=4, bad=1)},
                    )
                )
                d = decide(r)
                self.assertEqual(d["decision"], "repair")
                self.assertEqual(d["failed"], [station])
                self.assertIn(topic, d["actions"][0]["instruction"])
                row = r["observations"][station][-1]
                row["bad"] = row["objects"]["real observation"]["bad"] = 0
                self.assertEqual(decide(r)["decision"], "review")

    def test_the_closeup_list_covers_the_expected_roles(self):
        views = {"main", "alternate", "opened", "wheel", "tread", "lamp", "speaker", "upholstery", "seat"}
        planned = {
            shot for detail in decide({"asset": "car"})["fieldwork"].values() for shot in detail["views"]
        }
        self.assertEqual(set(views) - planned, set())


if __name__ == "__main__":
    unittest.main()
