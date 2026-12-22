import importlib.util
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("web_build", ROOT / "web" / "build.py")
web_build = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(web_build)

TK_MODULES = ("shotplot/gui/app.py", "shotplot/gui/image_view.py",
              "shotplot/gui/theme.py", "shotplot/gui/__main__.py")


class TestBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.site = web_build.build(Path(cls._tmp.name) / "site")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def zip_names(self):
        with zipfile.ZipFile(self.site / "shotplot.zip") as zf:
            return zf.namelist()

    def test_site_files_present(self):
        for name in ("index.html", "app.js", "style.css", ".nojekyll", "shotplot.zip"):
            self.assertTrue((self.site / name).is_file(), name)

    def test_zip_has_core_not_tk(self):
        names = self.zip_names()
        self.assertIn("shotplot/gui/session.py", names)
        self.assertIn("shotplot/pipeline.py", names)
        for tk_mod in TK_MODULES:
            self.assertNotIn(tk_mod, names)
        self.assertFalse(any("__pycache__" in n for n in names))
        self.assertTrue(all(n.startswith("shotplot/") and n.endswith(".py") for n in names))

    def test_zip_imports_without_tkinter(self):
        modules = [n[:-3].replace("/", ".").removesuffix(".__init__") for n in self.zip_names()]
        code = (
            "import importlib, sys\n"
            "sys.modules['tkinter'] = None\n"
            f"sys.path.insert(0, {str(self.site / 'shotplot.zip')!r})\n"
            f"for m in {modules!r}:\n"
            "    importlib.import_module(m)\n"
        )
        proc = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_index_pins_pyodide(self):
        html = (self.site / "index.html").read_text(encoding="utf-8")
        self.assertIn(f"cdn.jsdelivr.net/pyodide/v{web_build.PYODIDE_VERSION}/full/pyodide.js", html)
        self.assertNotRegex(html, r"pyodide/(latest|dev)/")

    def test_app_js_uses_same_pyodide_version(self):
        js = (self.site / "app.js").read_text(encoding="utf-8")
        self.assertIn(f"pyodide/v{web_build.PYODIDE_VERSION}/full/", js)

    def test_page_has_controls(self):
        html = (self.site / "index.html").read_text(encoding="utf-8")
        for needle in ('id="file"', 'id="run"', 'id="undo"', 'id="console"', 'id="view"',
                       'id="instruction"', 'id="units-in"', 'id="units-mm"', 'id="results"',
                       'id="outputs"', "Your photo never leaves your computer"):
            self.assertIn(needle, html)

    def test_guard_rejects_repo_and_parents(self):
        # Checks the guard only: never call build() on a real folder here.
        for path in (web_build.ROOT, web_build.ROOT.parent, web_build.ROOT / "web"):
            with self.assertRaises(ValueError, msg=str(path)):
                web_build.check_out_dir(path)
        web_build.check_out_dir(web_build.ROOT / "_site_never_created_by_tests")

    def test_refuses_to_empty_unrelated_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "photo.jpg").write_bytes(b"precious")
            with self.assertRaises(ValueError):
                web_build.build(tmp)
            self.assertTrue((Path(tmp) / "photo.jpg").exists())

    def test_page_files_carry_version_tag(self):
        # Every build tags the files the page loads, so a browser never pairs a
        # page with a stale copy of app.js, style.css or shotplot.zip.
        v = web_build.version()
        self.assertRegex(v, r"^[0-9a-f]{10}$")
        html = (self.site / "index.html").read_text(encoding="utf-8")
        js = (self.site / "app.js").read_text(encoding="utf-8")
        self.assertIn(f'href="style.css?v={v}"', html)
        self.assertIn(f'src="app.js?v={v}"', html)
        self.assertIn(f'fetch("shotplot.zip?v={v}")', js)
        self.assertNotIn('"style.css"', html)
        self.assertNotIn('"app.js"', html)
        self.assertNotIn('fetch("shotplot.zip")', js)

    def test_version_follows_content_only(self):
        self.assertEqual(web_build.version(), web_build.version())  # stable between builds
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            for name in web_build.PAGE_FILES:
                (web / name).write_bytes((web_build.WEB / name).read_bytes())
            self.assertEqual(web_build.version(web), web_build.version())
            (web / "style.css").write_text("body{}", encoding="utf-8")
            self.assertNotEqual(web_build.version(web), web_build.version())

    def test_page_is_named_flyplot(self):
        html = (self.site / "index.html").read_text(encoding="utf-8")
        self.assertIn("<title>flyplot</title>", html)
        self.assertIn("<h1>flyplot</h1>", html)

    def test_rebuild_removes_stale_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = web_build.build(Path(tmp) / "site")  # an earlier build
            (out / "junk.txt").write_text("x")
            (out / "old").mkdir()
            (out / "old" / "f.txt").write_text("x")
            web_build.build(out)
            self.assertFalse((out / "junk.txt").exists())
            self.assertFalse((out / "old").exists())
            self.assertTrue((out / "index.html").exists())


if __name__ == "__main__":
    unittest.main()
