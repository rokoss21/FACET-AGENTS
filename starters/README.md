# Three guarded tool calls

These small contracts target the **FACET 2.2.0-alpha.12 preview**, not
the default 2.1.3 edition. Each replaces one task boundary from the
[historical catalog](../README.md#migration-catalog), not an entire agent.
You supply the host; Rust checks the contract and governs the call.
No model, provider credentials, shell tool, SSH access or live ticket system
is needed.

| Contract | Input accepted by the tool | What the fixture does |
| --- | --- | --- |
| [Project.summary](analyze.facet) | `{"project":"demo"}` | Counts two modules and one test in a fixed list. No path argument or directory traversal. |
| [Review.inspect](review.facet) | `{"change":"PR-17"}` | Finds an unfinished line in a fixed diff. Returns `changes` and a typed finding at line 2. No code execution. |
| [Support.escalate](support.facet) | `{"ticket":"T-42","queue":"billing"}` | Records a single simulated escalation in memory, only after confirmation. No external write. |

## Run the full example

Use a fresh parent directory with this repo checked out as `FACET-AGENTS`.
From the repo root, prepare the **sibling** compiler below if missing. Skip
the clone and switch if you already have this clean revision. You do not
need the historical FACET repository.

```bash
git clone --no-checkout https://github.com/rokoss21/facet-compiler.git ../facet-compiler
git -C ../facet-compiler switch --detach 9c05663159aa534fb1ea62a34dfeb79799db877d
bash starters/check.sh
```

Use rustup with Rust 1.97.1 and standard CPython 3.14 (GIL; CI uses 3.14.7)
on Linux x86_64 or macOS arm64. Setup downloads pinned build dependencies.
[check.sh](check.sh) builds the CLI and the local [preview wheel](https://github.com/rokoss21/facet-compiler/tree/9c05663159aa534fb1ea62a34dfeb79799db877d/bindings/python),
installs the wheel into a temporary environment without an index, runs the
[tests](test_starters.py), then runs [demo.py](demo.py). It does not publish
anything. The fixtures themselves run offline.

Expected final lines (the count is actual entries into the Python handler):

```text
Project.summary allowed {'modules': 2, 'tests': 1} entries: 1
Review.inspect allowed {'findings': [{'line': 2, 'reason': 'unfinished'}], 'verdict': 'changes'} entries: 1
Support.escalate denied F454 entries: 0
```

To simulate a confirmed write, run `bash starters/check.sh --interactive`.
At the prompt type `ESCALATE T-42 TO billing` exactly. The last line should
show `allowed`, `escalated` and `entries: 1`. A different answer denies the
call. The tests exercise both branches independently of your answer.

## Check just the contracts

With the same compiler checkout, no Python SDK is needed for this part:

```bash
(cd ../facet-compiler && cargo build --locked --release --bin facet-fct)
fct=../facet-compiler/target/release/facet-fct
for file in starters/*.facet; do
  "$fct" build "$file" || exit 1
  "$fct" test "$file" --pure || exit 1
  "$fct" test "$file" --exec || exit 1
done
```

Each contract has two embedded cases. **In scope** checks the exposed name,
the guard rule and a typed mock result. **Outside scope** checks the denied
exposure and rule. A mock for a function with parameters validates the
result, not a call with invented arguments. Only the SDK checks here
exercise real handler entry, result validation and replay.

## Generated proposals

A successful build answers **is this contract well formed?** It does not
answer **may this host bind a handler to it?** These are separate checks.

The host selects one of three fixed tasks. Its [registry](registry.py)
pins the exact source bytes for each task. A generator can supply only
proposal bytes, not a path, handler, approval or new registry. For example,
in trusted host code with an existing `Demo` instance:

```python
session = host.bind("analyze", proposal=candidate_bytes, in_scope=True, permitted=False)
```

An unrecognized source raises `ValueError` before compilation or binding.
An exact copy still needs runtime permission: this session will deny the
call with `F454`. The host compiles the checked bytes in a fresh directory
without sibling modules. This example supports standalone files only.
The SHA-256 pin covers raw bytes, including whitespace, and is not the
FACET document hash, an identity check or a signature.

**Updating a fixture is a separate maintainer decision:**

1. Keep generated output outside trusted code. Review the diff, input and
   result limits, tools, effects, policy, budget and negative tests. Do not
   execute generated commands or accept an imported dependency here.
2. After independent human approval, a maintainer updates the reviewed
   fixture and its matching pin in a separate trusted change. Never derive
   the active registry at startup from the submitted files. A new task
   also needs a host-selected handler and its own tests.
3. Run `bash starters/check.sh`. [The regressions](test_registry.py)
   include malformed input, valid scope expansion, removal of permission
   or confirmation, and a simulated pin rotation. None changes real pins.

The host code, registry and runtime must be outside the generator's write
access. This is a review procedure, not automatic enforcement of GitHub
review rules or a sandbox for running untrusted Python.

## Where the boundary sits

1. The host chooses a fixed contract and supplies trusted booleans. All
   default to false. `in_scope` controls exposure. Even an exposed tool
   needs `permitted` for invocation. The support action also needs
   `confirmed`. Never derive these values from model arguments.
2. Each contract has a 512 FACET Unit layout budget. Request and result
   shapes constrain identifiers, counts, line numbers and statuses. The
   host binds a single-use session. Extra fields, an out-of-scope identifier
   or a missing recorder acknowledgement prevent entry. A denied call
   (`F454`) differs from a missing acknowledgement (`F455`).
3. The support session has a one-unit budget, one-unit charge and no retry.
   After dispatch, a separate callback checks service state by operation
   key. A typed reply alone does not prove success. Losing the response
   can leave the attempt `unknown`; the same intent cannot dispatch again
   on that ledger. A guard decision is not a service receipt.

This is a **synthetic, single-process** example. The local prompt is not a
signed approval. Labels are not authentication. Each run discards its
temporary SQLite ledger, in-memory events and service state. A real host
needs verified identities, an independent approval path, a durable recorder,
one authoritative ledger across restarts, and a service that enforces
operation keys. Do not initialize a new ledger to recover from a failure.
See the [preview standard](https://github.com/rokoss21/facet-standard/blob/2efbc240191cb9d9c5acbbbbe76abfc3dc1d656c/SPECIFICATION.md)
§§13, 15, 16 and Appendix F.
