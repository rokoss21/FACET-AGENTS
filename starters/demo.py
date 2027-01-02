"""Offline host: fixed inputs, one tool per turn, no shell or provider."""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import facet_runtime as facet

if __name__ == "__main__" and sys.flags.isolated:
    # -I drops the script directory. Add only this host directory, never the caller's cwd.
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from registry import admitted_source

TOOLS = {
    "analyze": ("Project.summary", {"project": "demo"}),
    "review": ("Review.inspect", {"change": "PR-17"}),
    "support": ("Support.escalate", {"ticket": "T-42", "queue": "billing"}),
}
APPROVAL = "ESCALATE T-42 TO billing"
PROJECTS = {"demo": ("app.py", "storage.py", "test_storage.py")}
CHANGES = {"PR-17": ("def validate(item):", "    pass  # TODO")}


def digest(label):
    return "sha256:" + hashlib.sha256(label.encode()).hexdigest()


def encode(value):
    return json.dumps(value).encode()


class Demo:
    """One isolated fixture. Never initialize a fresh ledger to retry a real write."""

    def __init__(self, directory):
        self.inputs = directory / "host.json"
        self.events = []
        self.entries = []
        self.tickets = {}
        self.ledger = directory / "ledger.db"
        self.scope = digest("demo-workspace")
        facet.create_ledger(self.ledger, scope_hash=self.scope, budget=1)

    def compile(
        self, case, *, proposal=None, in_scope=False, permitted=False, approval=None
    ):
        source = admitted_source(case, proposal)
        # Trusted host state, never copied from tool arguments.
        inputs = {"in_scope": in_scope, "permitted": permitted}
        if case == "support":
            inputs["confirmed"] = approval == APPROVAL
        self.inputs.write_bytes(encode(inputs))
        # Compile exactly the checked bytes, never reopen a proposal or its directory.
        with TemporaryDirectory() as work:
            snapshot = Path(work) / "starter.facet"
            snapshot.write_bytes(source)
            return facet.compile(snapshot, runtime_input=self.inputs, mode="exec")

    def record(self, raw):
        self.events.append(json.loads(raw))
        return True

    def analyze(self, raw):
        args = json.loads(raw)
        self.entries.append(args)
        files = PROJECTS[args["project"]]
        tests = sum(name.startswith("test_") for name in files)
        return encode({"modules": len(files) - tests, "tests": tests})

    def review(self, raw):
        args = json.loads(raw)
        self.entries.append(args)
        lines = CHANGES[args["change"]]
        findings = [
            {"line": i, "reason": "unfinished"}
            for i, line in enumerate(lines, 1)
            if "TODO" in line
        ]
        return encode(
            {"verdict": "changes" if findings else "approve", "findings": findings}
        )

    def escalate(self, raw, key):
        args = json.loads(raw)
        self.entries.append(args)
        stored = self.tickets.setdefault(key, args)
        if stored != args:
            raise ValueError("operation key reused for a different action")
        return encode({"ticket": stored["ticket"], "status": "escalated"})

    def confirm(self, key, attempt):
        # Inspect the synthetic service state, not the handler's return value.
        return (
            "succeeded" if self.tickets.get(key) == TOOLS["support"][1] else "unknown"
        )

    def bind(
        self, case, *, proposal=None, in_scope=False, permitted=False, approval=None
    ):
        contract = self.compile(
            case,
            proposal=proposal,
            in_scope=in_scope,
            permitted=permitted,
            approval=approval,
        )
        name, _ = TOOLS[case]
        scope = {
            "scope_hash": self.scope,
            "actor_hash": digest("operator"),
            "intent_hash": digest("one-demo-turn:" + name),
            "record": self.record,
        }
        if case == "support":
            return contract.bind_keyed_write(
                name,
                self.escalate,
                ledger=self.ledger,
                service="support",
                budget=1,
                charge=1,
                max_calls=1,
                confirm=self.confirm,
                **scope,
            )
        handler = {"analyze": self.analyze, "review": self.review}[case]
        return contract.bind_read(name, handler, max_reads=1, **scope)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--interactive", action="store_true", help="prompt for the synthetic write"
    )
    options = parser.parse_args()
    with TemporaryDirectory() as work:
        host = Demo(Path(work))
        for case, (name, args) in TOOLS.items():
            reply = None
            if case == "support" and options.interactive:
                reply = input(f"Simulated action only. Type '{APPROVAL}' to confirm: ")
            session = host.bind(case, in_scope=True, permitted=True, approval=reply)
            before = len(host.entries)
            try:
                result = json.loads(session.guarded_invoke(name, encode(args)))
            except facet.FacetError as error:
                if case != "support" or reply == APPROVAL or error.args != ("F454",):
                    raise
                result = "F454"
            print(
                name,
                host.events[-1]["decision"],
                result,
                "entries:",
                len(host.entries) - before,
            )


if __name__ == "__main__":
    main()
