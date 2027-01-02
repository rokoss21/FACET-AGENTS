"""Host-owned pins for the three standalone fixtures. No auto-enrollment."""

import hashlib
from pathlib import Path
from types import MappingProxyType

ROOT = Path(__file__).resolve().parent
PINS = MappingProxyType(
    {
        "analyze": "5b0e3369305212f5924669c6938a90b361ffaec6ad8678186ea2956551c3393f",
        "review": "d5a41b4a32f512a5f089c6b02ee133dc9177d51a2b55136915ddefc55f5350f6",
        "support": "af22574a4bbc71fa2932adacf6fc049300d0b210036c301aaea4a8bbe0e4f1b8",
    }
)


def admitted_source(case, proposal=None):
    """Only the host selects the case. A proposal is data, never a path or policy override."""
    if case not in PINS:
        raise ValueError("unregistered starter")
    source = (ROOT / f"{case}.facet").read_bytes() if proposal is None else proposal
    if type(source) is not bytes or hashlib.sha256(source).hexdigest() != PINS[case]:
        raise ValueError("unapproved starter source")
    return source
