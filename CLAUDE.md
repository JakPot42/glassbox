# Glassbox — Claude Code context

Glassbox (P60) is the portfolio's capstone: a reusable Python library plus
a machine-checkable specification plus a conformance checker, distilling
the "LLM proposes, deterministic code decides, human confirms, limitations
disclosed" discipline that every other project in this portfolio
independently reinvented.

## Tech stack

- Python 3.11+ (3.14 local, per portfolio convention)
- pydantic 2.x (schema validation), anthropic (Claude calls), Click + Rich (CLI), PyYAML (manifests)
- pytest — no test makes a network call or imports another portfolio project's package as code

## Build order (July 4, 2026)

Built last, deliberately, per the portfolio's own sequencing note in the
main CLAUDE.md: "the pattern only becomes extractable once it's been
independently reinvented enough times to see what's actually invariant vs.
incidental." Research phase (reading real code across GhostTrace, CFIUS
Screener, AI Policy Impact Simulator, Media Provenance, Content Signal
Analyzer, Facility Risk Indicator, Risk Correlator, redteam-eval, carta)
came before any library code was written — see
docs/REFERENCE_IMPLEMENTATIONS.md for what that research found.

## Architecture decisions

**One piece is genuinely new, not distilled.** A portfolio-wide grep
(21+ files: ghosttrace, cfius_screener, ai_policy_simulator,
harvest_horizon, sam_agent, friendshore, lease_translator,
rai_compliance, sentinel, cve_prioritizer, orbital_sentinel, ncf_ttx,
ato_accelerator, and others) found that every single Claude-calling
project raises immediately on a bad extraction (`ExtractorError`,
`IntakeError`, ...) rather than re-prompting Claude with the validation
failure. `glassbox.extraction.extract_structured()`'s bounded repair loop
is new capability this library adds, disclosed as such in its own
docstring and in the spec's design_notes (EX-3), not presented as
something the portfolio already proved works.

**Confirmed is a distinct type, not a convention.** `glassbox.confirmation`
makes the Proposed -> Confirmed split structural (a function that expects
`Confirmed[T]` cannot silently accept a raw AI proposal), generalizing
cfius_screener's real, working `/intake` -> `/intake/confirm` two-route
split (main.py:198-284) into something a type checker (or
`require_confirmed()`'s runtime assertion) can enforce on any future
project, not just remember to replicate by hand.

**The rules-engine check is static analysis, never execution.** Same "never
execute, only inspect" discipline as bin_intel/P57's PE/ELF static
analysis. `assert_deterministic()` parses a module's source with `ast` and
never imports it — the whole point is proving a decision module CAN'T
reach an LLM, so importing it (which could itself trigger an LLM call as a
side effect in a badly-written module) would defeat the guarantee.

**The conformance checker distinguishes "not evaluated" from "failed."**
A criterion the target manifest doesn't declare evidence for scores WARN,
not FAIL — most of the portfolio's real projects predate Glassbox and were
never built with its exact field vocabulary (`confirmed_by`, `was_edited`,
a `LimitationsReport`-shaped class). Scoring an absent declaration as FAIL
would be presenting "we don't know" as "it's wrong," the same honesty
failure GhostTrace's OFAC screening and citation_checker's four-way status
split both exist to avoid.

**Real manifests, not synthetic fixtures.** `manifests/*.yaml` point at
real, unmodified sibling project directories
(`C:\Users\JakPot\Projects\cfius_screener`, `ghosttrace`,
`content_signal_analyzer`, `facility_risk_indicator`). The conformance
checker reads their real source files directly via `ast.parse` — it never
imports them as Python packages (avoids the same cross-project
`sys.modules` collision risk_correlator's `isolate.py` was built to solve;
static text analysis doesn't need it). All four real runs score in the
55-70/100 range, not a rigged 100 — see docs/REFERENCE_IMPLEMENTATIONS.md
for what each result means.

**One real bug caught by actually running the checker, not by inspection:**
the first draft of `check_lm3` (overclaiming-scan enforcement) treated
"no nearby `except` block" as a FAIL/WARN signal for every calling
convention. Running it against content_signal_analyzer's real
`report.py:94` (`assert_clean(report_text)`, called with no try/except
around it at all) would have under-scored a raise-based enforcement style
that is arguably stronger than a caught-and-handled one — a violation
there prevents the report from ever being returned, full stop. Fixed by
distinguishing assert_*-style calls (presence alone is enforcement) from
check_*-style calls (the caller must visibly act on a returned list) after
tracing the real call graph, not assumed from the module's docstring.

## Module map

| File | Purpose |
|---|---|
| `glassbox/config.py` | Tunable constants — no logic |
| `glassbox/schema.py` | pydantic model -> reusable prompt fragment |
| `glassbox/extraction.py` | Structured extraction with bounded repair/retry |
| `glassbox/confirmation.py` | `Proposed`/`Confirmed`/`confirm`/`require_confirmed` |
| `glassbox/rules_engine.py` | Import-scan enforcement + `Finding`/`Determination` |
| `glassbox/limitations.py` | `LimitationsReport` + overclaiming scanner |
| `glassbox/conformance/manifest.py` | Per-target-project YAML schema |
| `glassbox/conformance/ast_tools.py` | Shared AST helpers (never imports target code) |
| `glassbox/conformance/checks.py` | One check function per spec criterion |
| `glassbox/conformance/runner.py` | Loads spec + manifest, runs checks, scores/tiers |
| `glassbox/conformance/cli.py` | `glassbox check <manifest.yaml>` |
| `spec/glassbox-spec.json` | The specification (carta-spec.json format) |
| `manifests/*.yaml` | Real manifests against real portfolio projects |
| `docs/REFERENCE_IMPLEMENTATIONS.md` | File/line citations this library is built from |

## Known limitations

- The conformance checker's checks are heuristic static analysis (regex/AST
  pattern matching), not full semantic verification — disclosed per-check
  in checks.py docstrings, same "disclosed simplification, not hidden"
  discipline as debt_exposure_monitor's HHI proxy and
  cfius_screener's simplified excepted-investor test.
- EX-1's call-detection heuristic only recognizes named-function
  validation (e.g. `_require(...)`), not inline checks (e.g.
  cfius_screener's list-comprehension-based required-field check) — a
  real, disclosed limitation, not a project failing the discipline it
  actually has (see manifests/cfius_screener.yaml's EX-1 entry).

## Test suite

79 tests, all passing. Run with `py -m pytest`.
