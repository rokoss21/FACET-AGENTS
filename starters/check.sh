#!/usr/bin/env bash
# Build the CLI and review wheel from one revision. Never install the SDK by name.
set -euo pipefail
cd "$(dirname "$0")/.."
compiler="$(cd ../facet-compiler && pwd)"
if [[ "$(git -C "$compiler" rev-parse HEAD)" != "9c05663159aa534fb1ea62a34dfeb79799db877d" ]] ||
   [[ -n "$(git -C "$compiler" status --porcelain)" ]]; then
    echo "Expected a clean sibling facet-compiler at 9c05663." >&2
    exit 1
fi

work=$(mktemp -d "${TMPDIR:-/tmp}/facet-starters.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
python3 -I -m venv "$work/builder"
(
    cd "$compiler"
    source "$work/builder/bin/activate"
    python -I -m pip --isolated install --require-hashes --only-binary=:all: --no-deps \
        -r bindings/python/build-requirements.txt
    cargo fetch --locked
    cargo build --offline --locked --release --bin facet-fct
    python -I bindings/python/build_wheel.py "$work"
)
python3 -I -m venv "$work/user"
py="$work/user/bin/python"
"$py" -I -m pip --isolated install --no-index --no-deps "$work"/facet_runtime-*.whl
"$py" -I -m pip --isolated check
"$py" -IB -m unittest discover -s starters -p 'test_*.py' -v
"$py" -IB starters/demo.py "$@"
