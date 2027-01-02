"""Regression checks for the compatibility inventory, not agent execution."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import check

HEADER = b'@system\n  id: "example"\n  version: "9.0"\n'
OK = subprocess.CompletedProcess([], 0, b"Build completed successfully!", b"")


class InventoryTests(unittest.TestCase):
    def test_every_legacy_template_has_a_migration_note(self):
        guide = (check.ROOT / "README.md").read_text(encoding="utf-8")
        catalog = guide.split("## Migration catalog", 1)[1].split("\n## ", 1)[0]
        for row in json.loads(check.BASELINE.read_bytes())["templates"]:
            suffix = f"]({row['path']}) | "
            notes = [
                line.split(suffix, 1)[1].strip(" |")
                for line in catalog.splitlines()
                if suffix in line
            ]
            self.assertEqual(len(notes), 1, row["path"])
            self.assertTrue(notes[0], row["path"])

    def test_inventory_covers_every_original_template_once(self):
        manifest = json.loads(check.BASELINE.read_bytes())
        rows = manifest["templates"]
        paths = [row["path"] for row in rows]
        expected = [
            str(p.relative_to(check.ROOT).as_posix())
            for p in (check.ROOT / "agents").rglob("*.facet")
        ]
        self.assertCountEqual(paths, [*expected, "orchestrator.facet"])
        self.assertEqual(len(set(paths)), 15)
        self.assertEqual(manifest["editions"], check.TARGETS)
        for row in rows:
            self.assertEqual(row["builds"].keys(), check.TARGETS.keys())
            source = (check.ROOT / row["path"]).read_bytes()
            self.assertEqual(row, check.describe(row["path"], source, row["builds"]))

    def test_unmodified_source_and_preview_wrapper(self):
        source = HEADER + b'@tools\n  cmd "example"\n'
        calls = []

        def observe(args, cwd):
            self.assertEqual((cwd / "module.facet").read_bytes(), source)
            self.assertEqual(
                (cwd / "preview.facet").read_text(),
                '@meta\n  facet_version: "2.2.0-alpha.12"\n@import "module.facet"\n',
            )
            calls.append(args[-2:])
            if args[-2] == "lint":
                return subprocess.CompletedProcess(args, 0, b"OK\n", b"")
            return OK

        with patch.object(check, "invoke", side_effect=observe):
            results = check.probe(source, Path("legacy"), Path("fct"))
        self.assertEqual(
            calls, [["lint", "module.facet"], ["build", "module.facet"], ["build", "preview.facet"]]
        )
        self.assertEqual([x["status"] for x in results.values()], ["pass"] * 3)

    def test_no_silent_retargeting_or_imports(self):
        with patch.object(check, "invoke") as invoke:
            for directive in (b'@meta\n  facet_version: "2.1.3"', b'@import "other.facet"'):
                with self.assertRaises(ValueError):
                    check.probe(HEADER + directive, Path("legacy"), Path("fct"))
            invoke.assert_not_called()

    def test_diagnostics_never_copy_source_or_invent_locations(self):
        failure = subprocess.CompletedProcess(
            [], 1, b"", b'Error: Parse error: F003: bad fragment: "private line: 42"'
        )
        self.assertEqual(check.diagnostic(failure), {"status": "fail", "code": "F003"})
        legacy = subprocess.CompletedProcess([], 1, b"", b"F001 at 29:16: private")
        self.assertEqual(
            check.diagnostic(legacy, legacy=True), {"status": "fail", "code": "F001", "line": 29}
        )

    def test_crashes_missing_controls_and_invocation_errors_are_not_rejections(self):
        for status in (0, 1, 2, -9):
            with self.assertRaises(RuntimeError):
                check.diagnostic(subprocess.CompletedProcess([], status, b"", b"failed"))
        with (
            patch.object(check, "invoke", return_value=OK),
            self.assertRaisesRegex(RuntimeError, "Expected fct"),
        ):
            check.controls(Path("legacy"), Path("fct"))

    def test_preview_must_not_silently_run_stable_twice(self):
        version = subprocess.CompletedProcess([], 0, f"fct {check.FCT}".encode(), b"")
        denied = subprocess.CompletedProcess([], 1, b"", b"Error: Validation error: F452:")
        basic = {key: {"status": "pass"} for key in check.TARGETS}
        with (
            patch.object(check, "probe", return_value=basic),
            patch.object(check, "invoke", side_effect=[version, denied, denied]),
            self.assertRaisesRegex(RuntimeError, "Edition selection"),
        ):
            check.controls(Path("legacy"), Path("fct"))

    def test_same_code_different_content_is_drift(self):
        builds = {key: {"status": "fail", "code": "F001"} for key in check.TARGETS}
        row = check.describe("template.facet", HEADER, builds)
        self.assertEqual(row["migration"], "syntax_migration")
        self.assertNotEqual(
            row["sha256"], check.describe("template.facet", HEADER + b"\n", builds)["sha256"]
        )
        self.assertEqual(row["template_version"], "9.0")
        passed = {key: {"status": "pass"} for key in check.TARGETS}
        self.assertEqual(check.describe("template.facet", HEADER, passed)["migration"], "passes")
        host = HEADER + b'@tools\n  cmd "host":\n'
        self.assertEqual(
            check.describe("template.facet", host, passed)["migration"], "needs_redesign"
        )

    def test_stale_manifest_causes_nonzero_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            baseline = Path(tmp) / "inventory.json"
            baseline.write_text('{"templates": []}')
            with (
                patch.object(check, "BASELINE", baseline),
                patch.object(check, "inventory", return_value={"templates": [{}]}),
                patch("sys.argv", ["check.py"]),
                patch("sys.stderr"),
            ):
                self.assertEqual(check.main(), 1)
