# FACET Agents

Try [three runnable starter contracts](starters/README.md) with the Rust
compiler and its Python binding. Analyze a project snapshot, validate a
structured review, or see a synthetic ticket escalation denied until you
confirm the exact action. No model or API keys required.

The starters opt into the **FACET 2.2.0-alpha.12 preview**. The separate
historical catalog (13 specialists, one generator and one orchestrator)
documents an earlier host. Those 15 files are **not runnable v2 contracts**.

[Compatibility matrix](compatibility/inventory.json) · [Reproduce the checks](#reproduce-the-checks) · [Original guide](LEGACY.md) · [License](LICENSE)

## Where to start

- **Trying the preview?** Follow the [setup](starters/README.md#run-the-full-example)
  and run `bash starters/check.sh`. Compare the guard decision to actual
  handler entries in [the host](starters/demo.py).
- **Targeting stable FACET 2.1.3?** Start with the [Rust compiler](https://github.com/rokoss21/facet-compiler#first-request)
  and the [production language](https://github.com/rokoss21/facet-standard/blob/main/archive/facet-v2.1.3.md).
  Keep your existing agent loop. Define typed inputs and messages first.
  Let the host register a specific tool, check permission and validate its result.
- **Migrating a template?** Use the [catalog](#migration-catalog) below.
  Treat command bodies as design notes. Do not copy them into a tool
  registry or treat environment settings as permissions.
- **Maintaining the historical integration?** The [original guide](LEGACY.md)
  preserves the earlier workflows. Its commands, autonomous behavior and
  performance claims are not verified features of the current compiler.

## Compatibility

The [machine-readable inventory](compatibility/inventory.json) records each
source SHA-256, template ID and version, target editions, tool revisions,
first error and location where available. A template's `@system.version`
is not a FACET edition selector.

| Check | Input | Accepted | First rejection counts |
| --- | --- | ---: | --- |
| [facet-lang 0.0.2](https://github.com/rokoss21/FACET/tree/100079e510b919fa619540b52f8eb4a0e6ac36d7/facet-lang), v1.1 draft r3 | Original bytes, historical lint | 0/15 | F001: 11, F002: 4 |
| [fct 0.2.0-alpha.12](https://github.com/rokoss21/facet-compiler/tree/9c05663159aa534fb1ea62a34dfeb79799db877d), FACET 2.1.3 | Original bytes, default build | 0/15 | F003: 11, F001: 3, F452: 1 |
| Same compiler, [FACET 2.2.0-alpha.12](https://github.com/rokoss21/facet-standard/blob/2efbc240191cb9d9c5acbbbbe76abfc3dc1d656c/SPECIFICATION.md) | Preview entry imports an unchanged copy | 0/15 | F003: 11, F001: 3, F452: 1 |

A matching inventory means **the observations were reproduced**, not that
the templates compiled. Legacy lint calls the historical canonicalizer;
it is not a full implementation of the draft. Error numbers are local to
each generation. A first error is not an exhaustive diagnosis.

## Migration catalog

**Legacy only: all 15 files below.** None is enrolled in the
[starter registry](starters/registry.py). All need **host redesign**. Across
them, the checker finds 184 two-space `cmd` declarations. Sections such
as `@env`, `@fs`, `@tools` and `@intents` describe work outside the
portable language. See [the analyzer](starters/analyze.facet) for the
bounded read. Writing documentation is a separate operation.

| Template | First boundary to separate from request construction |
| --- | --- |
| [Project analysis and docs](agents/agent-project-analyzer-docs.facet) | Supply a read-only project summary; keep file writes separate. |
| [Project audit](agents/agent-project-audit-refactor.facet) | See [structured review](starters/review.facet) for typed findings, not linter or report execution. |
| [Architecture](agents/agent-architect-solution.facet) | Produce a design proposal before workspace creation or Git commits. |
| [Product management](agents/agent-product-manager.facet) | Separate prioritization from delegation and repository writes. |
| [Software engineering](agents/agent-engineer-software.facet) | Propose a change without applying it or starting CI. |
| [QA](agents/agent-qa-tester.facet) | Separate a test plan from emitting files and running coverage tools. |
| [Refactoring](agents/agent-refactor-architect.facet) | Review a plan before renames, dependency changes or pushes. |
| [Git](agents/agent-git.facet) | Replace generic command access with narrowly scoped operations. Keep credentials in the host. |
| [SSH](agents/agent-ssh.facet) | Do not expose a remote shell. Select hosts and authorize transfers outside the model. |
| [CI/CD](agents/agent-cicd-conductor.facet) | Keep publication, tagging and deployment behind independent approval. |
| [Security review](agents/agent-security-sentinel.facet) | Accept sanitized findings; keep scanner execution and raw reports in the host. |
| [Observability](agents/agent-sre-observability.facet) | Separate read-only queries from dashboard and alert changes. |
| [Wasp](agents/agent-wasp.facet) | Separate project planning from installation, migrations and deployment. |
| [Generator](agents/facet-agent-generator.facet) | [Proposals need independent review](starters/README.md#generated-proposals). No self-enrollment. |
| [Orchestrator](orchestrator.facet) | Keep discovery, budgets and delegated permissions in the host. |

The checker labels templates with host commands `needs_redesign` even if a
parser accepts them. Without these markers, a rejection by either v2 build
is flagged for `syntax_migration`; `passes` requires both builds. These are
catalog triage labels, not a safety assessment or proof of behavior.

## Reproduce the checks

Use a fresh parent directory with this checkout named `FACET-AGENTS`.
The [CI job](.github/workflows/compatibility.yml) uses Linux, Python 3.14.7
and Rust 1.97.1. From this checkout, prepare **new** sibling directories
with Git and rustup installed. Do not switch an existing working tree.

```bash
git clone --no-checkout https://github.com/rokoss21/FACET.git ../FACET
git -C ../FACET switch --detach 100079e510b919fa619540b52f8eb4a0e6ac36d7
git clone --no-checkout https://github.com/rokoss21/facet-compiler.git ../facet-compiler
git -C ../facet-compiler switch --detach 9c05663159aa534fb1ea62a34dfeb79799db877d
```

With the pinned clean checkouts already present, start here:

```bash
(cd ../facet-compiler && cargo build --locked --release --bin facet-fct)
python3 -B -m unittest discover -s compatibility -p 'test_*.py' -v
python3 -IB compatibility/check.py
```

Use `--legacy PATH` and `--compiler PATH` for alternative checkout roots.
The [checker](compatibility/check.py) runs the pinned Python source in
isolated mode and expects a fresh local build at
`target/release/facet-fct`. It checks Git revisions, clean trees, CLI
version and a positive control before comparing the catalog. A constrained
interface must fail with F452 in stable and build in preview. The preview
probe uses an entry file with a version selector and one relative import
([edition selection, section 2.3](https://github.com/rokoss21/facet-standard/blob/2efbc240191cb9d9c5acbbbbe76abfc3dc1d656c/SPECIFICATION.md)).
No template is rewritten or executed. No provider, API key or live service
is needed for the checks.

Exit status is nonzero for unexpected tool errors, failed controls,
changed inputs or results. To review a change, write a candidate outside
the checkout and compare it. Do not blindly refresh the baseline.

```bash
python3 -IB compatibility/check.py --json > ../observed.json
diff -u compatibility/inventory.json ../observed.json
```

The inventory covers `agents/**/*.facet` and `orchestrator.facet` only.
Put new portable examples outside that historical set. The compatibility
probe refuses edition selectors or imports in legacy templates instead
of silently changing their meaning.
