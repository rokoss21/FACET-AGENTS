"""A generated source is a proposal, not authority to register or call a tool."""

import hashlib
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import facet_runtime as facet
from demo import APPROVAL, TOOLS, Demo, encode
from registry import PINS, ROOT, admitted_source

CLI = ROOT.parents[1] / "facet-compiler/target/release/facet-fct"


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(TemporaryDirectory()))
        self.host = Demo(self.work)

    def rejected(self, case, proposal):
        with patch.object(facet, "compile") as compile_source:
            with self.assertRaisesRegex(ValueError, "unapproved starter source"):
                self.host.bind(
                    case,
                    proposal=proposal,
                    in_scope=True,
                    permitted=True,
                    approval=APPROVAL,
                )
            compile_source.assert_not_called()
        self.assertEqual(
            (self.host.entries, self.host.events, self.host.tickets), ([], [], {})
        )

    def build(self, source):
        path = self.work / "proposal.facet"
        path.write_bytes(source)
        return subprocess.run(
            [CLI, "build", path],
            capture_output=True,
            cwd=self.work,
            timeout=30,
            check=False,
        )

    def test_pins_cover_only_standalone_host_fixtures(self):
        self.assertEqual(PINS.keys(), TOOLS.keys())
        for case in PINS:
            self.assertNotIn(b"@import", admitted_source(case))
        with self.assertRaisesRegex(ValueError, "unregistered starter"):
            self.host.bind("../agents/facet-agent-generator")
        self.rejected("analyze", admitted_source("support"))
        self.rejected("analyze", bytearray(admitted_source("analyze")))

    def test_isolated_demo_uses_host_registry(self):
        (self.work / "registry.py").write_text("raise RuntimeError('wrong registry')")
        for flags, reply, decision, count in [
            ([], "", "denied F454", 0),
            (["--interactive"], APPROVAL + "\n", "allowed", 1),
        ]:
            with self.subTest(flags=flags):
                result = subprocess.run(
                    [sys.executable, "-IB", ROOT / "demo.py", *flags],
                    cwd=self.work,
                    text=True,
                    input=reply,
                    capture_output=True,
                    check=True,
                    timeout=30,
                )
                last = result.stdout.splitlines()[-1]
                self.assertIn(f"Support.escalate {decision}", last)
                self.assertTrue(last.endswith(f"entries: {count}"))

    def test_malformed_contract_is_never_bound(self):
        proposal = b'@user\n  content: "unterminated\n'
        result = self.build(proposal)
        self.assertEqual(result.returncode, 1)
        self.assertIn(b"F003", result.stderr)
        self.rejected("analyze", proposal)

    def test_valid_generated_changes_do_not_enroll_themselves(self):
        for case, before, after in [
            ("analyze", b'enum=["demo"]', b'enum=["demo","other"]'),
            ("analyze", b"[$in_scope, $permitted]", b"[$in_scope]"),
            ("support", b", $confirmed]", b"]"),
        ]:
            with self.subTest(case=case, before=before):
                original = admitted_source(case)
                proposal = original.replace(before, after)
                self.assertNotEqual(proposal, original)
                self.assertEqual(self.build(proposal).returncode, 0)
                self.rejected(case, proposal)
                self.assertEqual(admitted_source(case), original)

    def test_exact_copy_preserves_guard_and_host_scope(self):
        source = admitted_source("analyze")
        name, args = TOOLS["analyze"]
        denied = self.host.bind("analyze", proposal=source, in_scope=True)
        with self.assertRaisesRegex(facet.FacetError, "^F454$"):
            denied.guarded_invoke(name, encode(args))
        self.assertEqual(self.host.entries, [])
        allowed = self.host.bind(
            "analyze", proposal=source, in_scope=True, permitted=True
        )
        allowed.guarded_invoke(name, encode(args))
        self.assertEqual(self.host.entries, [args])

    def test_local_drift_is_not_auto_approved(self):
        source = admitted_source("review")
        local = self.work / "review.facet"
        candidate = source + b"\n"
        local.write_bytes(candidate)
        with patch("registry.ROOT", self.work):
            self.rejected("review", None)
            # Simulate a separate maintainer edit, not an enrollment API.
            reviewed = dict(PINS, review=hashlib.sha256(candidate).hexdigest())
            with patch("registry.PINS", reviewed):
                self.assertEqual(admitted_source("review"), candidate)
                self.rejected("review", source)
            self.rejected("review", candidate)
