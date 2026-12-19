import base64
import json
import tempfile
import unittest
from pathlib import Path

import cv2 as cv
import numpy as np

from shotplot.gui.bridge import READ_ERROR, WebBridge
from shotplot.gui.controls import SLIDERS
from shotplot.gui.steps import INSTR_CORNERS
from shotplot.presets import PresetStore
from tests.synth import make_scene

DOTS = [(100, 100), (150, 110), (130, 160), (200, 120)]


def png_bytes(image) -> bytes:
    return cv.imencode(".png", image)[1].tobytes()


class BridgeCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.b = WebBridge(work_dir=str(Path(self._tmp.name) / "work"))
        image, self.corners = make_scene(dots_mm=DOTS)
        self.data = png_bytes(image)
        self.logs = []

    def tearDown(self):
        self._tmp.cleanup()

    def call(self, method, *args):
        st = json.loads(getattr(self.b, method)(*args))
        self.logs.extend(st["logs"])
        return st

    def errors(self):
        return [t for t, lvl in self.logs if lvl == "error"]

    def click_corners(self, st, corners, input_scale=1.0):
        """corners in original-photo px; input_scale = analysed px per original px."""
        for x, y in corners:
            k = input_scale / st["preview_scale"]
            st = self.call("click", x * k, y * k)
        return st

    def finish(self, name="scene.png", data=None, corners=None, input_scale=1.0):
        st = self.call("load_image", name, self.data if data is None else data)
        st = self.click_corners(st, self.corners if corners is None else corners, input_scale)
        self.call("set_target", "400", "300", "mm", "", "ft", False)
        for _ in range(5):
            st = self.call("run_next")
        return st


class TestBridge(BridgeCase):
    def test_sliders_match_controls(self):
        sliders = json.loads(self.b.sliders())
        self.assertEqual([s["key"] for s in sliders], [s.key for s in SLIDERS])
        self.assertEqual(set(sliders[0]), {"key", "label", "group", "min", "max", "step", "value"})

    def test_load_returns_state(self):
        st = self.call("load_image", "scene.png", self.data)
        self.assertEqual(st["instruction"], INSTR_CORNERS)
        self.assertTrue(st["preview"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(st["step"], -1)
        self.assertEqual(st["run_label"], "Run next")
        self.assertEqual(st["preview_size"], [1000, 800])
        self.assertEqual(st["preview_scale"], 1.0)

    def test_not_an_image_logs_error(self):
        st = self.call("load_image", "x.heic", b"not an image")
        self.assertEqual(self.errors(), [READ_ERROR])
        self.assertEqual(READ_ERROR, "Couldn't read this image. Export it as JPEG or PNG and try again.")
        self.assertEqual(st["step"], -1)

    def test_bad_upload_keeps_previous_image(self):
        self.call("load_image", "scene.png", self.data)
        self.call("click", 100, 80)
        st = self.call("load_image", "x.heic", b"junk")
        self.assertEqual(st["corners"], [[100.0, 80.0]])

    def test_large_image_downscaled(self):
        big = np.full((6000, 4000, 3), 200, np.uint8)
        st = self.call("load_image", "big.jpg", png_bytes(big))
        self.assertIn(("Resized from 4000×6000 to 2731×4096 px.", "info"), [tuple(l) for l in self.logs])
        # While placing corners the page gets the photo at full analysed size, for zooming.
        self.assertEqual(st["preview_size"], [2731, 4096])
        self.assertEqual(st["preview_scale"], 1.0)

    def test_click_maps_preview_to_image(self):
        st = self.call("load_image", "wide.png", png_bytes(np.full((1600, 3200, 3), 200, np.uint8)))
        self.assertEqual(st["preview_size"], [3200, 1600])
        st = self.call("click", 100.5, 50.25)
        self.assertEqual(self.b.session.corners[0], (100.5, 50.25))
        self.assertEqual(st["corners"], [[100.5, 50.25]])

    def test_step_previews_stay_small(self):
        big, corners = make_scene(dots_mm=DOTS, px_per_mm=10, canvas=(5000, 4000),
                                  camera_corners=[(x * 5, y * 5) for x, y in self.corners])
        st = self.call("load_image", "big.png", png_bytes(big))
        k = 4096 / 5000  # the photo was resized to 4096 px wide
        self.click_corners(st, [(x * k, y * k) for x, y in corners])
        self.call("set_target", "400", "300", "mm", "", "ft", False)
        st = self.call("run_next")  # straightened target: a step preview
        self.assertLessEqual(max(st["preview_size"]), 1600)
        self.assertGreater(st["preview_scale"], 1.0)

    def test_uploads_do_not_pile_up(self):
        self.call("load_image", "first.png", self.data)
        self.call("load_image", "second.png", self.data)
        stored = [p for p in self.b.work_dir.rglob("*") if p.is_file()]
        self.assertEqual([p.name for p in stored], ["second.png"])

    def test_upload_named_like_internal_file(self):
        self.finish(name="_record.json")
        rec = json.loads(self.b.export("record"))
        self.assertTrue(rec["ok"])
        self.assertEqual(json.loads(base64.b64decode(rec["base64"]))["image_path"], "_record.json")

    def test_preview_only_when_changed(self):
        self.call("load_image", "scene.png", self.data)
        st = self.call("undo")
        self.assertIsNone(st["preview"])

    def test_full_walkthrough(self):
        st = self.finish()
        self.assertTrue(st["finished"])
        self.assertEqual(st["run_label"], "Finished")
        self.assertEqual(st["corners"], [])
        self.assertTrue(any("Shots: 4" in t for t, lvl in self.logs if lvl == "result"))
        self.assertEqual(self.errors(), [])

    def test_second_upload_resets_keeps_sliders(self):
        self.call("set_slider", "hue_min", 90)
        st = self.call("load_image", "scene.png", self.data)
        self.click_corners(st, self.corners)
        self.call("set_target", "400", "300", "mm", "", "ft", False)
        self.call("run_next")
        self.call("run_next")
        st = self.call("load_image", "scene.png", self.data)
        self.assertEqual(st["step"], -1)
        self.assertEqual(st["corners"], [])
        self.assertIsNotNone(st["preview"])
        self.assertEqual(json.loads(self.b.sliders())[0]["value"], 90)

    def test_color_presets_list(self):
        presets = json.loads(self.b.color_presets())
        self.assertEqual([p["key"] for p in presets],
                         ["blue", "red", "green", "magenta", "cyan", "custom"])
        self.assertEqual(presets[-1]["label"], "Custom")

    def test_state_reports_preset_and_slider_values(self):
        st = self.call("undo")
        self.assertEqual(st["color_preset"], "blue")
        self.assertEqual(st["sliders"]["hue_min"], 100)
        st = self.call("set_slider", "sat_min", 81)
        self.assertEqual(st["color_preset"], "custom")

    def test_set_color_preset_finds_red_dots(self):
        image, _ = make_scene(dots_mm=DOTS, dot_bgr=(0, 0, 255))
        self.data = png_bytes(image)
        st = self.call("set_color_preset", "red")
        self.assertEqual(st["color_preset"], "red")
        self.assertEqual(st["sliders"]["hue_min"], 170)
        self.finish()
        self.assertTrue(any("Shots: 4" in t for t, lvl in self.logs if lvl == "result"))

    def test_unknown_preset_logged(self):
        st = self.call("set_color_preset", "plaid")
        self.assertEqual(self.errors(), ["Unknown colour preset: plaid"])
        self.assertEqual(st["color_preset"], "blue")

    def test_bad_target_logged(self):
        self.call("set_target", "abc", "300", "mm", "", "ft", False)
        self.assertEqual(self.errors(), ["Target width must be a number"])

    def test_quiet_target_incomplete(self):
        self.call("set_target", "400", "", "mm", "", "ft", True)
        self.assertEqual(self.logs, [])

    def test_inches_toggle(self):
        self.finish()
        self.logs.clear()
        self.call("set_inches", False)
        self.assertEqual(self.b.session.report_units, "mm")
        self.assertTrue(any(lvl == "result" for _, lvl in self.logs))


class TestPageState(BridgeCase):
    def test_steps_track_progress(self):
        st = self.call("load_image", "scene.png", self.data)
        self.assertEqual([s["title"] for s in st["steps"]][:2], ["Corners", "Straighten target"])
        self.assertEqual([s["state"] for s in st["steps"]],
                         ["current"] + ["pending"] * 5)
        st = self.click_corners(st, self.corners[:2])
        self.assertEqual(st["corner_count"], 2)
        st = self.finish()
        self.assertEqual([s["state"] for s in st["steps"]], ["done"] * 5 + ["current"])

    def test_step_previews_are_lossless_png(self):
        st = self.call("load_image", "scene.png", self.data)
        self.click_corners(st, self.corners)
        self.call("set_target", "400", "300", "mm", "", "ft", False)
        st = self.call("run_next")
        self.assertTrue(st["preview"].startswith("data:image/png;base64,"))
        raw = base64.b64decode(st["preview"].split(",", 1)[1])
        sent = cv.imdecode(np.frombuffer(raw, np.uint8), cv.IMREAD_COLOR)
        self.assertTrue(np.array_equal(sent, self.b.session.preview))

    def test_results_only_when_finished(self):
        st = self.call("load_image", "scene.png", self.data)
        self.assertIsNone(st["results"])
        self.assertIsNone(st["outputs"])

    def test_results_lead_with_spreads(self):
        st = self.finish()
        r = st["results"]
        self.assertEqual(r["shots"], 4)
        self.assertEqual(r["units"], "in")
        self.assertEqual([h["key"] for h in r["headline"]],
                         ["horizontal_spread", "vertical_spread"])
        metrics = self.b.session.pipeline.current_result().metrics
        h_mm = metrics["horizontal_spread"].value
        self.assertAlmostEqual(r["headline"][0]["value"], round(h_mm / 25.4, 2))
        self.assertEqual(r["headline"][0]["unit"], "in")
        self.assertEqual(r["headline"][0]["text"], f"{h_mm / 25.4:.2f}")
        self.assertEqual(st["instruction"], "Done. Move a slider to re-run from that step, or save the record.")
        cep = next(s for s in r["stats"] if s["key"] == "cep")
        self.assertEqual(cep["label"], "CEP (50%)")
        mrad = next(s for s in r["stats"] if s["key"] == "cep_mrad")
        self.assertIsNone(mrad["value"])  # no range entered
        self.assertEqual(mrad["text"], "n/a")
        st = self.call("set_inches", False)
        self.assertAlmostEqual(st["results"]["headline"][0]["value"], round(h_mm, 2))
        self.assertEqual(st["results"]["headline"][0]["unit"], "mm")

    def test_outputs_sent_once_per_result(self):
        st = self.finish()
        self.assertEqual([o["role"] for o in st["outputs"]],
                         ["rectify", "segment", "blobs", "count", "shots"])
        self.assertTrue(all(o["image"].startswith("data:image/png;base64,")
                            for o in st["outputs"]))
        self.assertIsNone(self.call("set_color_preset", "custom")["outputs"])  # no change
        st = self.call("set_slider", "min_area_px", 5)
        self.assertEqual(len(st["outputs"]), 5)  # re-run: a new result


class TestExport(BridgeCase):
    def export(self, kind):
        out = json.loads(self.b.export(kind))
        self.logs.extend(out.pop("logs", []))
        return out

    def test_exports_before_ready(self):
        self.assertEqual(self.export("record"), {"ok": False})
        self.call("load_image", "scene.png", self.data)
        self.assertEqual(self.export("csv"), {"ok": False})
        self.assertEqual(self.errors(), ["Run the analysis before saving.", "Finish all steps first."])

    def test_export_names_non_ascii(self):
        self.finish(name="tëst shot.png")
        rec = self.export("record")
        self.assertEqual(rec["filename"], "tëst shot.json")
        self.assertEqual(rec["mime"], "application/json")
        record = json.loads(base64.b64decode(rec["base64"]).decode("utf-8"))
        self.assertEqual(record["image_path"], "tëst shot.png")
        csv = self.export("csv")
        self.assertEqual(csv["filename"], "tëst shot_shots.csv")
        rows = base64.b64decode(csv["base64"]).decode("utf-8").splitlines()
        self.assertEqual(rows[0], "shot_id,blob_id,x_mm,y_mm")
        self.assertEqual(len(rows), 5)
        overlay = self.export("overlay")
        self.assertEqual(overlay["filename"], "tëst shot_overlay.png")
        img = cv.imdecode(np.frombuffer(base64.b64decode(overlay["base64"]), np.uint8), cv.IMREAD_COLOR)
        self.assertEqual(img.shape, self.b.session.preview.shape)

    def write_export(self, name, data):
        rec = self.export("record")
        folder = Path(self._tmp.name) / "user"
        folder.mkdir()
        (folder / rec["filename"]).write_bytes(base64.b64decode(rec["base64"]))
        (folder / name).write_bytes(data)
        return folder / rec["filename"]

    def test_record_runs_with_cli_loader(self):
        self.finish()
        path = self.write_export("scene.png", self.data)
        self.assertEqual(PresetStore(path.parent).load_path(path)[1].result().group.n, 4)

    def test_record_includes_results(self):
        self.finish()
        record = json.loads(self.write_export("scene.png", self.data).read_text(encoding="utf-8"))
        self.assertEqual(record["results"]["shots"], 4)
        self.assertIn("extreme_spread", record["results"]["metrics"])

    def test_downscaled_record_maps_to_original(self):
        corners = [(x * 5, y * 5) for x, y in self.corners]
        image, corners = make_scene(dots_mm=DOTS, px_per_mm=10, canvas=(5000, 4000),
                                    camera_corners=corners)
        data = png_bytes(image)
        st = self.finish(name="big.png", data=data, corners=corners, input_scale=4096 / 5000)
        self.assertTrue(st["finished"])
        path = self.write_export("big.png", data)
        record = json.loads(path.read_text(encoding="utf-8"))
        params = record["pipeline"]["corners"]["params"]
        for i, (x, y) in enumerate(corners):
            self.assertAlmostEqual(params[f"corner_{i}"][0], x, delta=1)
            self.assertAlmostEqual(params[f"corner_{i}"][1], y, delta=1)
        self.assertEqual(PresetStore(path.parent).load_path(path)[1].result().group.n, 4)


if __name__ == "__main__":
    unittest.main()
