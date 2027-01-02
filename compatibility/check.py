"""Reproduce the legacy catalog build matrix without running any agent."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "compatibility" / "inventory.json"
LEGACY = "100079e510b919fa619540b52f8eb4a0e6ac36d7"
COMPILER = "9c05663159aa534fb1ea62a34dfeb79799db877d"
FCT = "0.2.0-alpha.12"
PREVIEW = "2.2.0-alpha.12"
TARGETS = {"legacy": "1.1-draft-r3", "stable": "2.1.3", "preview": PREVIEW}
SELECTOR = f'@meta\n  facet_version: "{PREVIEW}"\n@import "module.facet"\n'
# Use the pinned source, not a package on PATH or the template directory.
LINT = (
    "import sys; sys.path.insert(0,sys.argv.pop(1)); "
    "from facet_lang import __version__; from facet_lang.cli import main; "
    "raise SystemExit(main() if __version__ == '0.0.2' else 2)"
)


def invoke(args, cwd):
    return subprocess.run(
        args, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False
    )


def check_revision(repo, expected):
    head = invoke(["git", "rev-parse", "HEAD"], repo)
    status = invoke(["git", "status", "--porcelain"], repo)
    if (
        head.returncode
        or head.stdout.strip().decode() != expected
        or status.returncode
        or status.stdout
    ):
        raise RuntimeError(f"Expected clean {repo.name} at {expected}")


def diagnostic(process, legacy=False):
    # Compiler errors can include the entire remaining source. Never persist that text.
    if process.returncode == 0:
        marker = b"OK" if legacy else b"Build completed successfully!"
        if marker not in process.stdout:
            raise RuntimeError("Missing completion marker")
        return {"status": "pass"}
    pattern = (
        rb"^(F\d{3})(?: at (\d+):\d+)?:"
        if legacy
        else rb"^Error: (?:Parse|Resolution|Validation) error: (F\d{3}):"
    )
    match = re.search(pattern, process.stderr, re.MULTILINE)
    if process.returncode != 1 or not match:
        raise RuntimeError(f"Unexpected tool failure (exit {process.returncode})")
    result = {"status": "fail", "code": match[1].decode()}
    if legacy and match[2]:
        result["line"] = int(match[2])
    if not legacy:
        # Only trust the leading diagnostic, not matching text in a source fragment.
        prefix = process.stderr[match.end() :].split(b"fragment:", 1)[0][:200]
        line = re.search(rb"(?:at line |line: )(\d+)", prefix)
        if line:
            result["line"] = int(line[1])
    return result


def probe(source, legacy, fct):
    if re.search(rb"(?m)^[ \t]*@(?:meta|import)\b", source):
        raise ValueError("Catalog probe expects standalone templates without edition selectors")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "module.facet").write_bytes(source)
        (work / "preview.facet").write_bytes(SELECTOR.encode())
        lint = [sys.executable, "-I", "-S", "-B", "-c", LINT, legacy / "facet-lang"]
        return {
            "legacy": diagnostic(invoke([*lint, "lint", "module.facet"], work), legacy=True),
            "stable": diagnostic(invoke([fct, "build", "module.facet"], work)),
            "preview": diagnostic(invoke([fct, "build", "preview.facet"], work)),
        }


def controls(legacy, fct):
    version = invoke([fct, "--version"], ROOT)
    if version.returncode or version.stdout.strip() != f"fct {FCT}".encode():
        raise RuntimeError(f"Expected fct {FCT}")
    basic = probe(b'@system\n  content: "ok"\n', legacy, fct)
    if any(entry["status"] != "pass" for entry in basic.values()):
        raise RuntimeError("Basic document failed a control build")
    feature = b'@interface Probe\n  fn count(n: int<min=1>) -> int (effect="read")\n'
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "module.facet").write_bytes(feature)
        (work / "preview.facet").write_bytes(SELECTOR.encode())
        stable = diagnostic(invoke([fct, "build", "module.facet"], work))
        preview = diagnostic(invoke([fct, "build", "preview.facet"], work))
    if stable.get("code") != "F452" or preview["status"] != "pass":
        raise RuntimeError("Edition selection control failed")


def describe(path, source, builds):
    # Catalog-specific markers are for triage only, not a FACET parser or policy.
    header = re.match(rb'@system\n  id: "([^"\n]+)"\n  version: "([^"\n]+)"\n', source)
    if not header:
        raise ValueError(f"Review unknown template header in {path}")
    commands = re.findall(rb'(?m)^  cmd "([^"\n]+)"', source)
    if commands:
        migration = "needs_redesign"
    elif builds["stable"]["status"] == builds["preview"]["status"] == "pass":
        migration = "passes"
    else:
        migration = "syntax_migration"
    return {
        "path": path,
        "sha256": hashlib.sha256(source).hexdigest(),
        "template_id": header[1].decode(),
        "template_version": header[2].decode(),
        "host_commands": len(commands),
        "migration": migration,
        "builds": builds,
    }


def inventory(root, legacy, compiler):
    check_revision(legacy, LEGACY)
    check_revision(compiler, COMPILER)
    fct = compiler / "target/release/facet-fct"
    controls(legacy, fct)
    rows = []
    for path in [*sorted((root / "agents").rglob("*.facet")), root / "orchestrator.facet"]:
        if path.is_symlink() or path.resolve() != path or not path.is_file():
            raise ValueError(f"Expected a regular template: {path.name}")
        source = path.read_bytes()
        rows.append(describe(path.relative_to(root).as_posix(), source, probe(source, legacy, fct)))
    return {
        "tools": {
            "facet-lang": {"version": "0.0.2", "revision": LEGACY, "command": "lint"},
            "fct": {"version": FCT, "revision": COMPILER, "command": "build"},
        },
        "editions": TARGETS,
        "templates": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--legacy", type=Path, default=ROOT.parent / "FACET")
    parser.add_argument("--compiler", type=Path, default=ROOT.parent / "facet-compiler")
    parser.add_argument(
        "--json", action="store_true", help="print observations instead of comparing"
    )
    args = parser.parse_args()
    observed = inventory(ROOT, args.legacy.resolve(), args.compiler.resolve())
    if args.json:
        print(json.dumps(observed, indent=2))
        return 0
    if observed != json.loads(BASELINE.read_text(encoding="utf-8")):
        print("Catalog drift: review --json against compatibility/inventory.json", file=sys.stderr)
        return 1
    rows = observed["templates"]
    print(f"Matched {len(rows)} template records. Accepted by each tool:")
    for key, edition in TARGETS.items():
        passed = sum(row["builds"][key]["status"] == "pass" for row in rows)
        print(f"{key} ({edition}): {passed}/{len(rows)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
        sys.exit(f"Inventory unavailable: {exc}")
