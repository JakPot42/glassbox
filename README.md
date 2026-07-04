# Glassbox

Framework and reference implementation for auditable human-in-the-loop AI
decision systems.

Every project in the JakPot42 portfolio that calls an LLM to help make a
consequential decision independently reinvented the same four disciplines:
the LLM proposes, deterministic code decides, a human confirms before
anything happens, and the system's own limitations are disclosed, not
hidden. Glassbox is what's left when you distill that pattern out of ~70
separate builds into one importable library, a machine-checkable
specification for what "glassbox" means, and a conformance checker that
verifies a given codebase actually satisfies it -- not just claims to.

See `docs/REFERENCE_IMPLEMENTATIONS.md` for the real, cited code each
piece of this library generalizes, including the one piece
(bounded repair/retry on structured extraction) that is **not** an
extraction of existing portfolio code -- a targeted search found no
project that re-prompts Claude on a failed extraction; every one raises
immediately. That gap is disclosed, not papered over.

## The four pieces

| Module | What it does | Modeled on |
|---|---|---|
| `glassbox.extraction` | LLM output -> pydantic schema, with bounded repair/retry on validation failure | ghosttrace/claude_extractor.py, cfius_screener/claude_intake.py (repair loop is new) |
| `glassbox.confirmation` | `Proposed[T]` / `Confirmed[T]` -- a structural barrier between an AI proposal and any consequential action | cfius_screener/main.py's real `/intake` -> `/intake/confirm` flow |
| `glassbox.rules_engine` | `assert_deterministic()` statically proves a decision module has zero LLM-SDK imports | cfius_screener/jurisdiction_engine.py |
| `glassbox.limitations` | `LimitationsReport` that cannot omit confidence/sources/caveats; overclaiming text scanner | media_provenance's fixed disclaimer strings, content_signal_analyzer/framing_guard.py |

## Specification + conformance checker

`spec/glassbox-spec.json` (same format as carta-spec.json, P13) defines 12
machine-checkable criteria across four weighted categories. `glassbox
check <manifest.yaml>` runs static analysis (AST-based import scanning,
dataclass field introspection, call-graph inspection -- never imports or
executes target code) against a real codebase and produces a scored,
tiered report.

```
glassbox check manifests/cfius_screener.yaml
```

`manifests/` contains four REAL manifests run against real, pre-existing
portfolio projects (cfius_screener, ghosttrace, content_signal_analyzer,
facility_risk_indicator) -- not synthetic fixtures. None of those four
were modified to score better; every WARN, FAIL, and PASS reflects what
the checker actually found reading their real source. All four score in
the 55-70/100 "Mostly Glassbox" / "Prompted, Not Enforced" range, not a
perfect 100 -- an honest result, since none of them were built against
this spec. See `docs/REFERENCE_IMPLEMENTATIONS.md` for what each result
means and why.

## Install

```
py -m pip install -e .
py -m pytest
```

## Module map

| File | Purpose |
|---|---|
| `glassbox/config.py` | Tunable constants -- no logic |
| `glassbox/schema.py` | Renders a pydantic model into a reusable extraction prompt fragment |
| `glassbox/extraction.py` | `extract_structured()` -- the repair/retry loop |
| `glassbox/confirmation.py` | `Proposed`, `Confirmed`, `confirm()`, `require_confirmed()` |
| `glassbox/rules_engine.py` | `assert_deterministic()`, `Finding`/`Determination` |
| `glassbox/limitations.py` | `LimitationsReport`, `require_limitations()`, overclaiming scanner |
| `glassbox/conformance/` | Manifest schema, 12 static checks, scoring/tiering, CLI |
| `spec/glassbox-spec.json` | The specification itself |
| `manifests/` | Real manifests against real portfolio projects |
| `docs/REFERENCE_IMPLEMENTATIONS.md` | File/line citations for every pattern this library generalizes |

## Test suite

79 tests, all passing. Run with `py -m pytest`. No test makes a network
call or imports another portfolio project's package (the conformance
checks read those projects' source as text via `ast.parse`, never `import`
them). Includes real integration tests (`tests/test_real_manifests.py`)
that run the checker against the actual sibling project directories on
disk and assert on genuine results -- e.g. that no real manifest scores a
suspicious, rigged 100/100.
