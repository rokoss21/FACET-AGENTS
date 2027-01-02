"""Exercise the pinned CLI and Python binding, not a second policy engine."""

import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import facet_runtime as facet
from demo import APPROVAL, ROOT, TOOLS, Demo, encode

CLI = ROOT.parents[1] / "facet-compiler/target/release/facet-fct"


class StarterTests(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(TemporaryDirectory()))
        self.host = Demo(self.work)

    def test_build_and_embedded_cases(self):
        self.assertEqual(
            {p.stem for p in ROOT.glob("*.facet")}, {"analyze", "review", "support"}
        )
        for case, (name, _) in TOOLS.items():
            source = ROOT / (case + ".facet")
            subprocess.run([CLI, "build", source], cwd=self.work, check=True)
            for mode in ("--pure", "--exec"):
                with self.subTest(case=case, mode=mode):
                    report = json.loads(
                        subprocess.check_output(
                            [CLI, "test", source, mode, "--output", "json"],
                            cwd=self.work,
                        )
                    )
                    self.assertEqual(
                        report["metadata"]["facet_version"], "2.2.0-alpha.12"
                    )
                    tests = report["tests"]
                    self.assertEqual(
                        [t["name"] for t in tests], ["in scope", "outside scope"]
                    )
                    self.assertEqual([t["status"] for t in tests], ["passed", "passed"])
                    self.assertEqual(
                        [[a["actual_value"] for a in t["assertions"]] for t in tests],
                        [[name, "show"], ["denied", "outside"]],
                    )

    def session(self, case, *, permitted=True, approval=None):
        contract = self.host.compile(
            case, in_scope=True, permitted=permitted, approval=approval
        )
        return self.host.bind(case, contract)

    def expect(self, code, function, *args):
        with self.assertRaises(facet.FacetError) as error:
            function(*args)
        self.assertEqual(error.exception.args, (code,))

    def test_hidden_by_default(self):
        for case in TOOLS:
            with self.subTest(case=case):
                contract = self.host.compile(case)
                request = json.loads(contract.request_bytes())
                self.assertEqual(request["metadata"]["budget_units"], 512)
                self.assertEqual(request["tools"], [])
                self.expect("unavailable_tool", self.host.bind, case, contract)
        self.assertFalse(self.host.entries)

    def test_exposure_is_not_call_permission(self):
        for case, (name, args) in TOOLS.items():
            with self.subTest(case=case):
                session = self.session(case, permitted=False, approval=APPROVAL)
                self.expect("F454", session.guarded_invoke, name, encode(args))
                event = self.host.events[-1]
                self.assertEqual(
                    (event["op"], event["decision"]), ("tool_call", "denied")
                )
                self.assertEqual(
                    event,
                    json.loads(session.execution_bytes())["provenance"]["events"][-1],
                )
        self.assertFalse(self.host.entries)

    def test_argument_scope_and_unknown_fields(self):
        for case, wrong in [
            ("analyze", {"project": "other"}),
            ("review", {"change": "PR-18"}),
            ("support", {"ticket": "T-43", "queue": "billing"}),
            ("support", {"ticket": "T-42", "queue": "admin"}),
            ("support", {**TOOLS["support"][1], "confirmed": True}),
        ]:
            with self.subTest(args=wrong):
                session = self.session(case, approval=APPROVAL)
                self.expect(
                    "invalid_arguments",
                    session.guarded_invoke,
                    TOOLS[case][0],
                    encode(wrong),
                )
        self.assertEqual(
            (self.host.entries, self.host.events, self.host.tickets), ([], [], {})
        )

    def test_no_execution_without_acknowledgement(self):
        with patch.object(self.host, "record", return_value=False):
            for case, (name, args) in TOOLS.items():
                with self.subTest(case=case):
                    session = self.session(case, approval=APPROVAL)
                    self.expect("F455", session.guarded_invoke, name, encode(args))
        self.assertFalse(self.host.entries)

    def test_read_results_and_one_shot_limit(self):
        for case, expected in [
            ("analyze", {"modules": 2, "tests": 1}),
            (
                "review",
                {
                    "verdict": "changes",
                    "findings": [{"line": 2, "reason": "unfinished"}],
                },
            ),
        ]:
            with self.subTest(case=case):
                name, args = TOOLS[case]
                session = self.session(case)
                result = session.guarded_invoke(name, encode(args))
                self.assertEqual(json.loads(result), expected)
                self.assertEqual(self.host.events[-1]["policy_rule_id"], "invoke")
                self.expect("consumed", session.guarded_invoke, name, encode(args))
        self.assertEqual(self.host.entries, [{"project": "demo"}, {"change": "PR-17"}])

    def test_reject_out_of_bounds_finding(self):
        invalid = {
            "verdict": "changes",
            "findings": [{"line": 0, "reason": "unfinished"}],
        }
        name, args = TOOLS["review"]
        with patch.object(self.host, "review", return_value=encode(invalid)) as handler:
            self.expect(
                "invalid_result",
                self.session("review").guarded_invoke,
                name,
                encode(args),
            )
            handler.assert_called_once()

    def dispatch(self, approval):
        name, args = TOOLS["support"]
        return self.session("support", approval=approval).guarded_invoke(
            name, encode(args)
        )

    def test_user_confirmation_must_match_action(self):
        for reply in (None, "yes", "ESCALATE T-43 TO billing"):
            self.expect("F454", self.dispatch, reply)
        self.assertEqual((self.host.entries, self.host.tickets), ([], {}))

    def check_replay(self, state):
        self.expect("duplicate_operation", self.dispatch, APPROVAL)
        self.assertEqual(self.host.entries, [TOOLS["support"][1]])
        (key,) = self.host.tickets
        (attempt,) = json.loads(
            facet.ledger_attempts(
                self.host.ledger, operation_id=key, scope_hash=self.host.scope, budget=1
            )
        )
        self.assertEqual(attempt["states"][-1], state)

    def test_confirmed_write_and_replay(self):
        result = json.loads(self.dispatch(APPROVAL))
        self.assertEqual(result, {"ticket": "T-42", "status": "escalated"})
        self.check_replay("succeeded")

    def test_lost_reply_is_not_permission_to_repeat(self):
        service = self.host.escalate

        def lost_reply(raw, key):
            service(raw, key)
            raise TimeoutError

        with patch.object(self.host, "escalate", lost_reply):
            self.expect("outcome_unknown", self.dispatch, APPROVAL)
        self.check_replay("unknown")

    def test_typed_reply_without_service_evidence_is_not_success(self):
        reply = encode({"ticket": "T-42", "status": "escalated"})
        with patch.object(self.host, "escalate", return_value=reply):
            self.expect("outcome_unknown", self.dispatch, APPROVAL)
