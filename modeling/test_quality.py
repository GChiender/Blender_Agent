"""Synthetic tests for quality decisions and the local evidence reader."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest

api = runpy.run_path(str(Path(__file__).with_name("quality_graph.py")))
decide = api["graph"].invoke
load_case = api["load_case"]


media_tests = unittest.skipUnless(
    os.environ.get("BLENDER_MEDIA_TESTS") == "1" and shutil.which("blender"),
    "Set BLENDER_MEDIA_TESTS=1 to run the optional Blender decoder checks",
)


def observation(bad=0, tested=1):
    return {"tested": tested, "bad": bad, "note": "模拟观测，单测专用"}


class Decisions(unittest.TestCase):
    def setUp(self):
        self.request = {"asset": "car", "motion": True}
        rules = decide(self.request)["rules"]
        self.request["observations"] = {key: [observation()] for key in rules}

    def test_highlight_and_shadow_are_independent(self):
        # The median improves even when the narrow highlight is lost completely.
        regions = {k: dict(rule="inlet", box=[1,1,9,7], percentile=n)
                   for k,n in (("dark",50), ("rim",95))}
        samples = dict(recipe=dict(camera="D1", pixels=[12,8], regions=regions),
                       main_ev=.4, prior_ev=.4, main=dict(dark=8, rim=8),
                       prior=dict(dark=29,rim=42), reference=dict(dark=8,rim=45))
        out = decide(dict(self.request, photo_samples=samples))
        self.assertEqual(out["comparison"]["attention"], ["rim"])
        self.assertEqual(out["comparison"]["regions"]["dark"]["metric"],"luma_percentile")
        self.assertEqual(out["comparison"]["regions"]["dark"]["main_error"],0.)
        self.assertEqual(out["comparison"]["regions"]["rim"]["main_error"],37.)
        self.assertIn("rim",out["next_step"])
        for v in (True, -1., 256., float("nan"), [1,1,1]):
            with self.subTest(value=v), self.assertRaises(ValueError):
                decide(dict(self.request, photo_samples=dict(samples,main=dict(dark=v, rim=8))))
        for item in (dict(percentile=40,above=12),dict(percentile=False),dict(percentile=-1),
                     dict(percentile=101),dict(percentile=[]),dict(percentile=float("nan"))):
            with self.subTest(invalid=item), self.assertRaises(ValueError):
                old=regions["rim"]
                regions["rim"]=dict(old,**item)
                try:
                    decide(dict(self.request, photo_samples=samples))
                finally:
                    regions["rim"]=old

    def test_bent_bore_and_missed_wall_take_different_paths(self):
        for key, hits, count in [("blocked_paths","100001",1), ("missed_ribs","000000",1),
                                  ("wrong_openings","000001",2), ("unframed_paths","000001",1)]:
            obj = dict(tested=8,bad=1,openings=count,neighbours=[],contacts={},overlaps=0,defective_web=0,
                       bore_hits=[hits],bore_axis="X",probe_sha256="a"*64,
                       blocked_paths=0,missed_ribs=0,wrong_openings=0,unframed_paths=0,
                       bore_groups=[[-1 if hits[0]=="1" else int(key!="unframed_paths"),1,1,1,1]])
            obj[key] = 1
            row = dict(tested=8,bad=1,note="wall",objects={"aperture":obj})
            self.request["observations"]["vent_fit"]=[row]
            out=decide(self.request)
            self.assertEqual((out["decision"],out["stage"]),("repair","assembly"))
            self.assertEqual([p["metric"] for p in out["diagnosis"]],[key])
            for change in (dict(bore_hits=[]),dict(bore_hits=["00000X"]),dict(bore_hits=["0000"]),
                           dict(bore_groups=[[True]*5]),dict(bore_groups=[[-1,0,1,1,0]]),dict(bore_groups=[]),
                           dict(bore_hits=["000001","000001"]),dict(bore_axis="W"),{key:True}):
                row["objects"]["aperture"] = dict(obj, **change)
                with self.subTest(key=key,change=change), self.assertRaises(ValueError):
                    decide(self.request)

    def test_ridge_row_direction(self):
        cfg = dict(shape=[5,4], rows=[2,5], cols=[1,3], walk="rows", along="+X", rise="-Z")
        spec = dict(mesh="air blade", ridge=cfg)
        curves = [dict(index=i, u_mm=[1.,2.,3.], height_mm=z, reverse_mm=loss)
                  for i,z,loss in [(1,[3.,3.,4.],0.), (2,[1.,3.,2.],1.)]]
        obj = dict(spec, tested=2,bad=1,ridge_drop=1,profiles=curves)
        row = dict(tested=2,bad=1,objects={"joint":obj},note="matched control rows")
        api["verify_optical_report"]({"joint":spec}, {"specular":row})
        self.request["observations"]["specular"]=[row]
        out=decide(self.request)
        self.assertEqual(out["diagnosis"][0]["metric"],"ridge_drop")
        self.assertEqual(out["stage"],"geometry")
        self.assertEqual(out["decision"],"repair")
        obj.update(tested=0, bad=0, profiles=[],ridge_drop=0)
        row.update(tested=0,bad=0)
        self.assertEqual(decide(self.request)["decision"],"collect")

    def test_direct_ridge_claims_need_their_station_values(self):
        config = dict(shape=[3,2], rows=[0,3], cols=[0,2], walk="rows", along="+Y", rise="+Z")
        line = dict(u_mm=[1.,2.,3.], height_mm=[1.,1.,1.], reverse_mm=0.)
        curves = [dict(index=i, **line) for i in range(2)]
        obj = dict(mesh="front", ridge=config, tested=2, bad=0, ridge_drop=0, profiles=curves)
        row = dict(tested=2, bad=0, objects={"opening":obj}, note="two real strips")
        self.request["observations"]["specular"] = [row]
        self.assertEqual(decide(self.request)["decision"], "review")
        for change in [dict(profiles=curves[:1]),dict(profiles=[]),dict(ridge=None),
                       dict(mesh=None),dict(ridge_drop=True)]:
            row["objects"]["opening"] = dict(obj, **change)
            with self.subTest(change=change),self.assertRaises(ValueError):
                decide(self.request)
        for key in ("profiles", "ridge", "ridge_drop"):
            row["objects"]["opening"]={k:v for k,v in obj.items() if k!=key}
            with self.subTest(drop=key), self.assertRaises(ValueError):
                decide(self.request)

    def test_livery_only_required_for_declared_work(self):
        rows = self.request["observations"]
        self.assertIn("livery", rows)  # A new plan asks whether the vehicle carries a band.
        del rows["livery"]
        plain = decide(self.request)
        self.assertEqual(plain["decision"], "review")
        self.assertEqual(plain["rules"], decide({"asset":"car","motion":True})["rules"])
        self.assertEqual(plain["unrequested"], ["livery"])
        self.assertNotIn("livery", plain["findings"])
        rows["livery"] = []
        self.assertEqual(decide(self.request)["missing"], ["livery"])
        rows["livery"] = [observation(bad=1)]
        self.assertEqual(decide(self.request)["route"][-2:], ["repair_material", "repair"])

    def test_car_without_declared_line_can_request_a_photo_check(self):
        del self.request["observations"]["livery"]
        self.request["photo_samples"] = dict(
            recipe=dict(regions={"pinstripe":dict(rule="livery", box=[0, 0, 1, 1])},
                        pixels=[1, 1], camera="test"),
            main_ev=0, prior_ev=0, **{k:{"pinstripe":[1,2,3]} for k in ("main","prior","reference")})
        out = decide(self.request)
        self.assertIn("pinstripe", out["comparison"]["regions"])
        self.assertEqual(out["missing"], ["livery"])
        self.assertEqual(out["decision"], "collect")

    def test_plan_starts_with_no_previous_observations(self):
        self.assertEqual(decide(dict(self.request, model_sha256="a"*64))["decision"], "review")
        out = decide({"asset": "coin"})
        self.assertEqual(out["decision"], "plan")
        self.assertEqual(out["source"], "")
        self.assertEqual(out["findings"], {})
        self.assertNotIn("temporal", out["rules"])
        self.assertNotIn("wheel", out["rules"])

    @unittest.skipUnless(api["StateGraph"] is not None, "requires LangGraph checkpoints")
    def test_scans_do_not_leak_between_invocations(self):
        from langgraph.checkpoint.memory import InMemorySaver
        session = api["graph"].builder.compile(checkpointer=InMemorySaver())
        cfg = {"configurable": {"thread_id": "review"}}
        self.assertEqual(session.invoke(dict(self.request, model_sha256="a"*64), cfg)["decision"], "review")
        out = session.invoke({"asset": "car", "model_sha256": "b"*64}, cfg)
        self.assertEqual(out["decision"], "plan")
        self.assertEqual(out["findings"], {})
        self.assertEqual(out["source"], "b"*64)
        self.assertNotIn("temporal", out["rules"])
        coin = session.invoke({"asset": "coin", "observations": {}}, cfg)
        self.assertEqual(coin["source"], "")
        self.assertNotIn("wheel", coin["rules"])

    @unittest.skipUnless(api["StateGraph"] is not None, "requires LangGraph")
    def test_local_and_graph_routes_agree(self):
        local = api["LocalReview"]()
        for request in (self.request, {"asset": "vessel"}, {"asset": "object", "observations": {}},
                        {"asset": "car", "observations": {"surface": [observation(1)]}}):
            with self.subTest(asset=request["asset"]):
                self.assertEqual(local.invoke(request), decide(request))

    def test_photo_comparisons_are_not_votes_for_acceptance(self):
        recipe = dict(camera="D1", pixels=[12, 8], regions={
            "trim": dict(rule="material", box=[0,0,4,8]),
            "front": dict(rule="glass", box=[5,0,8,8]),
            "grille": dict(rule="material", box=[9,0,12,8], above=237)})
        samples = dict(recipe=recipe, main_ev=1, prior_ev=0,
                       main=dict(trim=[120,70,45], front=[1,2,3], grille=.21),
                       reference=dict(trim=[120,70,45], front=[10,10,10], grille=.11),
                       prior=dict(trim=[140,75,55], front=[10,10,10], grille=.24))
        result = decide(dict(self.request, photo_samples=samples))
        self.assertEqual(result["decision"], "review")
        self.assertEqual(result["comparison"]["attention"], ["front"])
        self.assertIn("front", result["next_step"])
        self.assertEqual(result["route"][-2:], ["compare","review"])
        self.request["observations"]["surface"] = [observation(1)]
        result = decide(dict(self.request, photo_samples=samples))
        self.assertEqual(result["route"][-3:], ["compare","repair_geometry","repair"])
        result = decide(dict(asset="coin", observations={}))
        self.assertEqual(result["decision"], "collect")
        self.assertNotIn("compare", result["route"])
        self.assertEqual(result["comparison"], {})

    def test_repair_and_collect_for_different_parts(self):
        row = self.request["observations"]["surface"][0]
        row.update(tested=1, bad=1, objects={"wing": observation(1), "door": observation(0, 0)})
        actions = decide(self.request)["actions"]
        self.assertEqual([(v["kind"], v["objects"]) for v in actions],
                         [("repair", ["wing"]), ("collect", ["door"])])

    def test_other_disciplines_are_background_only(self):
        face = {"surface.human": json.dumps({"title": "眼睑", "method": "排眼睑线"})}
        result = decide({"asset": "car", "cards": face})
        self.assertEqual(result["guidance"]["surface"], [])
        self.assertIn("surface.human", result["background"]["surface"])
        self.assertEqual(result["decision"], "plan")

    def test_curated_knowledge_is_in_the_graph_but_never_counts_as_measurement(self):
        observations = {"surface": [observation(1)]}
        code = "surface.car"
        cards = {code: json.dumps({"title": "曲面", "method": "移动窄条灯检查反射带", "limit": "复核反射"})}
        result = decide({"asset": "car", "observations": observations, "cards": cards})
        self.assertEqual(result["decision"], "repair")
        self.assertIn(code, result.get("reading", {}).get("surface", []))
        self.assertEqual(result["guidance"]["surface"][0]["method"], "移动窄条灯检查反射带")
        self.assertEqual(result["actions"][0]["reading"], result["reading"]["surface"])
        self.assertIn("views", result["missing"])
        self.assertEqual(result["library"]["selected"], 1)
        empty = decide({"asset": "car", "observations": observations})
        self.assertEqual(empty["decision"], "repair")
        self.assertEqual(empty["guidance"]["surface"], [])
        self.assertEqual(empty["library"]["status"], "absent")

    def test_rule_scope_for_every_asset_and_motion_mode(self):
        for asset in api["ASSETS"]:
            for motion in (False, True):
                with self.subTest(asset=asset, motion=motion):
                    req = dict(asset=asset, motion=motion, focus=list(api["FOCUS"]))
                    plan = decide(req)
                    self.assertEqual(plan["decision"], "plan")
                    self.assertEqual("motion" in plan["pipeline"], motion)
                    self.assertEqual(plan["unavailable"], [])
                    req["observations"] = {k: [observation()] for k in plan["rules"]}
                    result = decide(req)
                    self.assertEqual(result["route"], ["catalogue", *plan["pipeline"], "review"])

    def test_stages_and_priority(self):
        obs = self.request["observations"]
        self.assertEqual(decide(self.request)["decision"], "review")
        obs["views"] = []
        self.assertEqual(decide(self.request)["decision"], "collect")
        obs["temporal"].append(observation(1))
        obs["surface"].append(observation(1))
        out = decide(self.request)
        self.assertEqual((out["decision"], out["stage"]), ("repair", "geometry"))
        self.assertEqual(out["failed"], ["surface", "temporal"])
        self.assertEqual([a["key"] for a in out["actions"]], ["surface", "temporal", "views"])
        self.assertEqual(decide({"asset": "coin"})["decision"], "plan")
        self.assertNotIn("wheel", decide({"asset": "coin"})["rules"])

    def test_conflicting_object_counts_rejected(self):
        row = self.request["observations"]["surface"][0]
        for detail in ({"wing": observation(1)}, {"wing": observation(0, 2)}, {},
                       {"wing": observation(0, True)}, {"wing": observation(-1, 1)}):
            with self.subTest(detail=detail), self.assertRaises(ValueError):
                row["objects"] = detail
                decide(self.request)

    def test_unmeasured_component_is_not_approved(self):
        row = self.request["observations"]["surface"][0]
        row["objects"] = {"wing": observation(), "lamp": observation(0, 0)}
        out = decide(self.request)
        self.assertEqual(out["decision"], "collect")
        self.assertEqual(out["actions"][0]["objects"], ["lamp"])

    def test_direct_to_repair_workshop(self):
        obs = self.request["observations"]
        obs["surface"] = [dict(observation(2, 2), objects={
            "flange": dict(observation(1), collapsed=1),
            "lens": dict(observation(1), opposed=1)})]
        obs["seat_contact"] = [dict(observation(1),objects={
            "seam":dict(observation(1), thread_errors=1)})]
        first = decide(self.request)
        self.assertEqual(first["route"][-2:], ["repair_geometry", "repair"])
        self.assertEqual([d["metric"] for d in first["diagnosis"]], ["collapsed","opposed"])
        self.assertIn("flange", first["next_step"])
        obs["surface"] = [observation()]
        second = decide(self.request)
        self.assertEqual(second["route"][-2:], ["repair_assembly", "repair"])
        self.assertEqual(second["diagnosis"][0]["metric"], "thread_errors")
        self.assertIn("seam", second["next_step"])
        obs["seat_contact"] = [observation()]
        obs["temporal"] = [observation(1)]
        self.assertEqual(decide(self.request)["route"][-2], "repair_motion")

    def test_invalid_observations(self):
        for row in [observation(0, 0.1), observation(1, 0), observation(True), observation(-1), dict(observation(),note=" ")]:
            self.request["observations"]["views"] = [row]
            with self.subTest(row=row), self.assertRaises(ValueError):
                decide(self.request)

    def test_no_cross_asset_observations(self):
        with self.assertRaises(ValueError):
            decide({"asset": "vessel", "observations": {"wheel": [observation()]}})


class Evidence(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.files = {"model": self.store("model.blend", b"mock")}
        self.case = {"asset": "car", "motion": True, "files": self.files}

    def store(self, name, obj):
        data = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        (self.folder/name).write_bytes(data)
        return {"path": name, "sha256": hashlib.sha256(data).hexdigest()}

    def read(self, checks, **extra):
        report = dict(checks=checks, inputs={key: v["sha256"] for key,v in self.files.items() if key!="profile"}, **extra)
        self.case["reports"] = [self.store("observation.json", report)]
        self.store("case.json", self.case)
        return load_case(self.folder/"case.json")

    def test_interpolated_line_evidence(self):
        spec = {"attribute":"stripe", "width_mm":1.25}
        profile = self.store("job.json", {"painted_bands":{"F":spec}})
        self.files["profile"] = profile
        self.assertIn("livery", decide(self.read({}))["missing"])
        part = dict(**spec, tested=1, bad=0, missing_paint=0, crossings=8, measured_max_mm=1.25)
        readings = {"livery":dict(observation(), objects={"F":part})}
        def run(version):
            return decide(self.read(readings, profile_sha256=profile["sha256"],
                                    capabilities={"livery":"surface-chart-v"+str(version)}))
        self.assertIn("livery", run(1)["missing"])
        for value in (None, True, 0, 9):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "彩绘"):
                part["full_width_samples"] = value
                run(2)
        part["full_width_samples"] = 3
        self.assertNotIn("livery", run(2)["missing"])

    def test_bore_stations_bound_to_object(self):
        plan = dict(axis="X", rays_mm=[[0,0,0,1,0,-1,1,0,-1,0,6,0]])
        profile = dict(perforated_inserts={"web":[]}, bore_probes={"web":plan})
        good = dict(tested=8, bad=0, openings=1, contacts={}, neighbours=[], overlaps=0, defective_web=0,
                    blocked_paths=0, missed_ribs=0, wrong_openings=0, bore_hits=["000001"], bore_axis="X",
                    components=1, solid=True, self_contact=0, bore_groups=[[1]*5], unframed_paths=0,
                    probe_sha256=hashlib.sha256(json.dumps(plan,sort_keys=True).encode()).hexdigest())

        def run(part, spec=profile):
            self.files["profile"] = self.store("profile.json", spec)
            record = dict(tested=part["tested"], bad=part["bad"], note="aperture", objects={"web":part})
            return decide(self.read({"vent_fit":record}, profile_sha256=self.files["profile"]["sha256"]))

        self.assertNotIn("vent_fit", run(good)["missing"])
        with self.assertRaises(ValueError):
            run({k:v for k,v in good.items() if k not in ("self_contact","solid","components")})
        unbound = dict(tested=8, bad=0, note="unbound", objects={"web":good})
        with self.assertRaises(ValueError):
            self.read({"vent_fit":unbound})
        blank = self.store("other.json", dict(asset="car", surfaces=["Hood"]))
        self.files["profile"] = blank
        with self.assertRaises(ValueError):
            self.read({"surface":dict(tested=1,bad=0,objects={"Hood":dict(tested=1,bad=0)},note="test"),
                       "vent_fit":unbound}, profile_sha256=blank["sha256"])
        for change in (dict(bore_hits=["001001"]), dict(bore_axis="Z"), dict(probe_sha256="a"*64),
                       dict(bore_hits=[]), dict(tested=1), dict(missed_ribs=False), dict(openings=0),
                       dict(solid=False), dict(components=2), dict(self_contact=3), dict(bore_groups=[[1,1,1,2,2]]),
                       dict(bore_groups=[[0]*5]), dict(bore_groups=[[-1]*5]), dict(bore_groups=[[2]*5])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                run(dict(good, **change))
        legacy = {k:good[k] for k in ("contacts","overlaps","neighbours","openings","defective_web")}
        legacy.update(tested=1, bad=0)
        with self.assertRaises(ValueError):
            run(legacy)
        skipped = dict(neighbours=[],tested=0,bad=0,missing=["web"])
        self.assertIn("vent_fit",run(skipped)["missing"])
        self.assertNotIn("vent_fit",run(legacy,dict(perforated_inserts={"web":[]}))["missing"])
        row = plan["rays_mm"][0]
        for patch in [dict(axis="+X"),dict(rays_mm=[]),dict(rays_mm=[row,row]),
                      dict(rays_mm=[row[:-1]]),dict(rays_mm=[row[:-1]+[True]]),
                      dict(rays_mm=[row[:-2]+row[:2]]),dict(rays_mm=[row, row[:2]+[v+2 for v in row[2:]]])]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                run(good, dict(profile,bore_probes={"web":dict(plan,**patch)}))
        with self.assertRaises(ValueError):
            run(good,dict(profile,bore_probes={"other":plan}))

    def test_stale_source_and_unmeasured_case(self):
        self.assertEqual(decide(self.read({}))["decision"], "collect")
        (self.folder/"model.blend").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            load_case(self.folder/"case.json")

    def test_report_may_not_be_duplicated(self):
        self.read({"seat_contact":observation(1)})
        self.case["reports"] *= 2
        self.store("case.json", self.case)
        with self.assertRaises(ValueError):
            load_case(self.folder/"case.json")

    def test_no_detached_or_wrong_profile(self):
        info = self.store("profile.json", {"asset":"car","motion":True, "surfaces":["wing"]})
        with self.assertRaises(ValueError):
            self.read({"surface":observation()}, profile_sha256=info["sha256"])
        self.files["profile"] = info
        self.case["motion"] = False
        with self.assertRaises(ValueError):
            self.read({"surface":observation()},profile_sha256=info["sha256"])

    def test_picture_claims_require_picture_evidence(self):
        for key in ["silhouette", "light", "glass", "views", "temporal", "registration"]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.read({key:observation()})

    @media_tests
    def test_documents_cannot_act_as_images(self):
        self.files["main"] = self.store("one.png", b"a")
        self.files["alternate"] = self.store("two.png", b"b")
        self.files["main_job"] = self.store("one.json", {})
        self.files["alternate_job"] = self.store("two.json", {})
        with self.assertRaisesRegex(ValueError, "媒体解码失败"):
            self.read({"views": observation()})

    @media_tests
    def test_jpeg_is_a_reference_only(self):
        # Nonuniform test pattern, encoded by Blender itself. Suffixes alone
        # cannot distinguish a lossy file renamed by the user.
        script = """import bpy
a=bpy.data.images.new('bars', 16, 8)
a.pixels[:] = [0.,0.,0.,1.]*64+[1.,1.,1.,1.]*64
a.file_format='JPEG'
a.filepath_raw=%r
a.save()""" % str(self.folder/"test.jpg")
        subprocess.run(["blender", "-b", "--factory-startup", "--offline-mode", "-t", "2", "-Y",
                        "--python-exit-code", "1", "--python-expr", script],
                       check=True, capture_output=True, timeout=60)
        src = (self.folder/"test.jpg").read_bytes()
        self.assertTrue(src.startswith(bytes.fromhex("ffd8ff")))
        self.files["reference"] = self.store("ref.jpg", src)
        self.read({})
        del self.files["reference"]
        self.files["main"] = self.store("sample.png", src)
        record = dict(png_sha256=self.files["main"]["sha256"], job=dict(
            sha256_source=self.files["model"]["sha256"], pixels=[16, 8], camera="front"))
        self.files["main_job"] = self.store("sample.json", record)
        with self.assertRaisesRegex(ValueError, "媒体解码失败"):
            self.read({})

    def test_duplicate_keys_rejected(self):
        self.store("case.json", b'{"asset":"car","asset":"coin"}')
        with self.assertRaises(ValueError):
            load_case(self.folder/"case.json")


if __name__ == "__main__":
    unittest.main(verbosity=2)
