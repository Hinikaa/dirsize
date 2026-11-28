"""Unit tests for dirsize. Run with: python3 -m unittest discover -v"""

import contextlib
import io
import json
import os
import tempfile
import unittest

import dirsize


def _make_tree(root: str, spec: dict) -> None:
    """Create directories and files inside root from a nested dict spec."""
    for name, content in spec.items():
        path = os.path.join(root, name)
        if isinstance(content, dict):
            os.makedirs(path, exist_ok=True)
            _make_tree(path, content)
        elif isinstance(content, bytes):
            with open(path, "wb") as f:
                f.write(content)
        elif isinstance(content, int):
            with open(path, "wb") as f:
                f.write(b"x" * content)
        else:
            raise TypeError(f"Unsupported spec value for {name}: {type(content)}")


class TestDirsizeCore(unittest.TestCase):
    def test_human_units(self):
        self.assertEqual(dirsize.human(0), "0B")
        self.assertEqual(dirsize.human(500), "500B")
        self.assertEqual(dirsize.human(1536), "1.5K")
        self.assertEqual(dirsize.human(1024 * 1024 * 3), "3.0M")
        self.assertEqual(dirsize.human(1024 ** 3 * 2), "2.0G")

    def test_dir_size_sums_nested_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_tree(tmp, {"a.txt": 100, "sub": {"b.txt": 200}})
            self.assertEqual(dirsize.dir_size(tmp), 300)

    def test_dir_size_skips_symlinks_and_loops(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as real:
            _make_tree(real, {"big.bin": 10_000})
            os.symlink(real, os.path.join(tmp, "link-to-elsewhere"))
            os.symlink(tmp, os.path.join(tmp, "self-loop"))
            os.symlink(os.path.join(tmp, "missing-target"), os.path.join(tmp, "broken"))
            self.assertEqual(dirsize.dir_size(tmp), 0)

            total, files, dirs, _, entries = dirsize.scan_directory(tmp)
            self.assertEqual(total, 0)
            self.assertEqual(files, 0)
            self.assertEqual(dirs, 0)
            self.assertEqual(len(entries), 3)
            self.assertTrue(all(e.kind == "symlink" and e.size == 0 for e in entries))


class TestScanAndFiltering(unittest.TestCase):
    def test_dotfiles_excluded_by_default_and_included_with_all(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_tree(
                tmp,
                {
                    "visible.txt": 100,
                    ".hidden": 500,
                    ".git": {"objects": {"pack": 2000}},
                },
            )
            total_def, files_def, dirs_def, _, entries_def = dirsize.scan_directory(tmp)
            self.assertEqual(total_def, 100)
            self.assertEqual(files_def, 1)
            self.assertEqual(dirs_def, 0)
            self.assertEqual([e.name for e in entries_def], ["visible.txt"])

            total_all, files_all, dirs_all, _, entries_all = dirsize.scan_directory(
                tmp, include_all=True
            )
            self.assertEqual(total_all, 2600)
            self.assertEqual(files_all, 3)
            self.assertEqual(dirs_all, 2)
            self.assertEqual({e.name for e in entries_all}, {".git", ".hidden", "visible.txt"})

    def test_exclude_globs_repeatable_and_recursive(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_tree(
                tmp,
                {
                    "app.py": 400,
                    "debug.log": 900,
                    "__pycache__": {"app.cpython.pyc": 1200},
                    "sub": {"keep.txt": 100, "trace.log": 500},
                },
            )
            total, files, dirs, _, entries = dirsize.scan_directory(
                tmp,
                depth=2,
                excludes=["*.log", "__pycache__"],
            )
            self.assertEqual(total, 500)
            self.assertEqual(files, 2)
            self.assertEqual(dirs, 1)
            self.assertEqual([e.name for e in entries], ["app.py", "sub"])
            sub = entries[1]
            self.assertEqual([c.name for c in sub.children], ["keep.txt"])

    def test_sorting_size_name_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_tree(
                tmp,
                {
                    "big.bin": 1000,
                    "many": {"a": 10, "b": 10, "c": 10, "sub": {"d": 10}},
                    "alpha.txt": 50,
                },
            )
            _, _, _, _, by_size = dirsize.scan_directory(tmp, sort_mode="size")
            self.assertEqual([e.name for e in by_size], ["big.bin", "alpha.txt", "many"])

            _, _, _, _, by_name = dirsize.scan_directory(tmp, sort_mode="name")
            self.assertEqual([e.name for e in by_name], ["alpha.txt", "big.bin", "many"])

            _, _, _, _, by_count = dirsize.scan_directory(tmp, sort_mode="count")
            self.assertEqual([e.name for e in by_count], ["many", "big.bin", "alpha.txt"])

    def test_depth_and_top_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_tree(
                tmp,
                {
                    "a": {"x": {"deep.bin": 500}, "y": 200},
                    "b": 300,
                    "c": 100,
                },
            )
            _, _, _, total_entries, entries_d1 = dirsize.scan_directory(tmp, depth=1, top=2)
            self.assertEqual(total_entries, 3)
            self.assertEqual([e.name for e in entries_d1], ["a", "b"])
            self.assertEqual(entries_d1[0].children, [])

            _, _, _, _, entries_d3 = dirsize.scan_directory(tmp, depth=3)
            a_node = entries_d3[0]
            self.assertEqual([c.name for c in a_node.children], ["x", "y"])
            self.assertEqual([c.name for c in a_node.children[0].children], ["deep.bin"])


class TestFormattingAndCLI(unittest.TestCase):
    def _run_cli(self, argv: list[str], env_override: dict[str, str] | None = None) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        old_env = os.environ.copy()
        try:
            if env_override:
                os.environ.update(env_override)
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = dirsize.main(argv)
        finally:
            os.environ.clear()
            os.environ.update(old_env)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_render_bar_bounds(self):
        self.assertEqual(dirsize.render_bar(0.0), ("", "░" * 16))
        self.assertEqual(dirsize.render_bar(1.0), ("█" * 16, ""))
        filled, empty = dirsize.render_bar(0.5)
        self.assertEqual(len(filled) + len(empty), 16)
        self.assertEqual(filled, "█" * 8)

    def test_human_formatting_tree_bars_and_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_tree(
                tmp,
                {
                    "src": {"main.py": 800, "util.py": 200},
                    "README.md": 500,
                },
            )
            code, out, err = self._run_cli([tmp, "-d", "2", "--no-color"])
            self.assertEqual(code, 0)
            self.assertEqual(err, "")
            self.assertIn("src/", out)
            self.assertIn("├─ main.py", out)
            self.assertIn("└─ util.py", out)
            self.assertIn("(2 files)", out)
            self.assertIn("█", out)
            self.assertIn("░", out)
            self.assertIn("total  1.5K  (3 files, 1 dir)", out)

    def test_bytes_and_top_flags_and_legacy_dash_n(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_tree(tmp, {"one": 400, "two": 200, "three": 100})
            code1, out1, _ = self._run_cli([tmp, "-n", "2", "--bytes", "--no-color"])
            code2, out2, _ = self._run_cli([tmp, "--top", "2", "--bytes", "--no-color"])
            self.assertEqual(code1, 0)
            self.assertEqual(out1, out2)
            self.assertIn("400", out1)
            self.assertIn("200", out1)
            self.assertNotIn("three", out1)
            self.assertIn("[top 2 of 3]", out1)

    def test_json_output_schema_and_nested_children(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_tree(
                tmp,
                {
                    "pkg": {"mod.py": 600, "sub": {"helper.py": 400}},
                    "notes.txt": 250,
                },
            )
            code, out, err = self._run_cli([tmp, "--depth", "3", "--json"])
            self.assertEqual(code, 0)
            self.assertEqual(err, "")
            payload = json.loads(out)
            self.assertEqual(payload["path"], tmp)
            self.assertEqual(payload["total_bytes"], 1250)
            self.assertEqual(payload["total_files"], 3)
            self.assertEqual(payload["total_dirs"], 2)
            self.assertEqual(payload["depth"], 3)
            self.assertEqual(payload["entries"][0]["name"], "pkg")
            self.assertEqual(payload["entries"][0]["files"], 2)
            self.assertEqual(payload["entries"][0]["dirs"], 1)
            self.assertEqual(payload["entries"][0]["children"][0]["name"], "mod.py")
            self.assertEqual(
                payload["entries"][0]["children"][1]["children"][0]["name"],
                "helper.py",
            )

    def test_no_color_env_and_force_color(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_tree(tmp, {"file.txt": 100})
            _, out_no_color, _ = self._run_cli(
                [tmp], env_override={"NO_COLOR": "1", "FORCE_COLOR": "1", "TERM": "xterm-256color"}
            )
            self.assertNotIn("\x1b[", out_no_color)

            _, out_forced, _ = self._run_cli(
                [tmp], env_override={"NO_COLOR": "", "FORCE_COLOR": "1", "TERM": "xterm-256color"}
            )
            self.assertIn("\x1b[", out_forced)

            _, out_flag, _ = self._run_cli(
                [tmp, "--no-color"], env_override={"FORCE_COLOR": "1", "TERM": "xterm-256color"}
            )
            self.assertNotIn("\x1b[", out_flag)

    def test_error_cases_and_help_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = os.path.join(tmp, "does-not-exist")
            code, _, err = self._run_cli([missing])
            self.assertEqual(code, 1)
            self.assertIn("is not a directory", err)

        with self.assertRaises(SystemExit) as ctx_ver:
            self._run_cli(["--version"])
        self.assertEqual(ctx_ver.exception.code, 0)

        with self.assertRaises(SystemExit) as ctx_help:
            self._run_cli(["--help"])
        self.assertEqual(ctx_help.exception.code, 0)

        with self.assertRaises(SystemExit) as ctx_bad_depth:
            self._run_cli([".", "--depth", "0"])
        self.assertEqual(ctx_bad_depth.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
