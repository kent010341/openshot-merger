import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from osp_merge.core import (MergeError, align_up_to_frame, check_compat, merge,
                            rebase_path, resolve_osp, write_project)
from osp_merge.cli import run
from osp_merge.export import parse_size, resolve_profile


def make_proj(file_id="F1", clip_id="C1", path="../media/a.mp4", dur=2.5, **over):
    p = {"id": "P", "fps": {"num": 30, "den": 1}, "width": 1280, "height": 720,
         "sample_rate": 48000, "channels": 2, "layers": [{"number": 5000000}],
         "markers": [], "effects": [], "history": {"undo": [1], "redo": []},
         "files": [{"id": file_id, "path": path, "image": "X_assets/thumbnail/t.png"}],
         "clips": [{"id": clip_id, "file_id": file_id, "position": 0.0, "duration": dur,
                    "layer": 5000000, "image": "X_assets/thumbnail/t.png",
                    "reader": {"path": path}, "effects": [], "parentObjectId": ""}]}
    p.update(over)
    return p


class T(unittest.TestCase):
    def test_align(self):
        self.assertAlmostEqual(align_up_to_frame(23.4258676, 30), 703 / 30)
        self.assertAlmostEqual(align_up_to_frame(2.5, 30), 2.5)

    def test_offset_and_dedupe(self):
        a, b = make_proj(), make_proj(clip_id="C2", dur=1.0)
        out, _ = merge([(Path("/p/a/a.osp"), a), (Path("/p/b/b.osp"), b)], Path("/p/c/c.osp"), warn=lambda m: None)
        self.assertEqual(len(out["files"]), 1)  # 同素材去重
        self.assertEqual([c["id"] for c in out["clips"]], ["C1", "C2"])
        self.assertAlmostEqual(out["clips"][1]["position"], 2.5)
        self.assertEqual(out["history"], {"undo": [], "redo": []})
        self.assertAlmostEqual(out["duration"], 3.5)

    def test_id_collision_rewrites(self):
        a = make_proj(path="../media/a.mp4")
        b = make_proj(path="../media/b.mp4")  # 同 id 不同素材、同 clip id
        out, _ = merge([(Path("/p/a/a.osp"), a), (Path("/p/b/b.osp"), b)], Path("/p/c/c.osp"), random.Random(1), lambda m: None)
        self.assertEqual(len(out["files"]), 2)
        c2 = out["clips"][1]
        self.assertNotEqual(c2["id"], "C1")
        self.assertNotEqual(c2["file_id"], "F1")
        self.assertEqual(c2["file_id"], out["files"][1]["id"])

    def test_rebase(self):
        self.assertEqual(rebase_path("../media/a.mp4", "/p/a", "/p/c"), "../media/a.mp4")
        self.assertEqual(rebase_path("../media/a.mp4", "/p/a", "/p/x/c"), "../../media/a.mp4")
        self.assertEqual(rebase_path("C:/abs/a.mp4", "/p/a", "/p/c"), "C:/abs/a.mp4")

    def test_thumbnail_remap(self):
        a = make_proj()
        out, copies = merge([(Path("/p/a/X.osp"), a)], Path("/p/c/c.osp"), warn=lambda m: None)
        self.assertEqual(out["clips"][0]["image"], "c_assets/thumbnail/t.png")

    def test_compat(self):
        with self.assertRaises(MergeError):
            check_compat(make_proj(), make_proj(width=1920), "x")

    def test_resolve_and_cli(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            for n in ("foo", "bar"):
                (t / n / f"{n}_assets").mkdir(parents=True)
                (t / n / f"{n}_assets" / "k.txt").write_text("x")
                (t / n / f"{n}.osp").write_text(json.dumps(make_proj(clip_id=n)))
            self.assertEqual(resolve_osp(t / "foo").name, "foo.osp")
            cfg = t / "cfg" / "m.json"
            cfg.parent.mkdir()
            cfg.write_text(json.dumps({"output": "../out", "inputs": ["../foo", "../bar"]}))
            self.assertEqual(run(["-c", str(cfg)]), 0)
            out = json.loads((t / "out" / "out.osp").read_text())
            self.assertEqual(len(out["clips"]), 2)
            self.assertTrue((t / "out" / "out_assets" / "k.txt").exists())
            with self.assertRaises(MergeError):
                run(["-c", str(cfg)])  # 不覆蓋
            self.assertEqual(run(["-c", str(cfg), "--overwrite"]), 0)


def prof(w, h, fps, pr=(1, 1), prog=True):
    n, d = {29.97: (30000, 1001)}.get(fps, (int(fps), 1))
    return {"id": f"p{w}x{h}@{fps}", "width": w, "height": h, "fps": {"num": n, "den": d},
            "pixel_ratio": {"num": pr[0], "den": pr[1]}, "progressive": prog}


class ExportOpts(unittest.TestCase):
    P = [prof(1280, 720, 30), prof(1280, 720, 29.97), prof(720, 1280, 30), prof(1920, 1080, 30),
         prof(960, 720, 30, (4, 3))]

    def test_parse(self):
        self.assertEqual(parse_size("720p"), (None, 720))
        self.assertEqual(parse_size("1280x720"), (1280, 720))
        with self.assertRaises(MergeError):
            parse_size("hd")

    def test_resolve(self):
        self.assertEqual(resolve_profile(self.P, "720p", 30), "p1280x720@30")
        self.assertEqual(resolve_profile(self.P, "720p", 29.97), "p1280x720@29.97")  # 排除直式、優先方形像素
        self.assertEqual(resolve_profile(self.P, "1080p", 30), "p1920x1080@30")
        proj = {"width": 1280, "height": 720, "fps": {"num": 30, "den": 1}}
        self.assertEqual(resolve_profile(self.P, None, None, proj), "p1280x720@30")  # 沿用專案
        self.assertEqual(resolve_profile(self.P, "1080p", None, proj), "p1920x1080@30")
        with self.assertRaises(MergeError):
            resolve_profile(self.P, "720p", 60)


if __name__ == "__main__":
    unittest.main()
