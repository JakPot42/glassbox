# Reference Implementations

Every piece of Glassbox generalizes real, cited code that already existed
in the portfolio before this project was built. This document is the
citation list -- file paths and line numbers, not paraphrased claims.
Where a piece is *not* backed by prior art, that's stated directly too
(see "The one genuinely new piece" below).

## 1. Structured extraction (`glassbox.extraction`)

**GhostTrace's Deep Trace bounded agentic loop**
(`ghosttrace/deep_trace.py:222-333`) is the portfolio's clearest example
of a hard, enforced budget around an LLM interaction:

- `run_deep_trace()` tracks `calls_used` against `DEEP_TRACE_MAX_TOOL_CALLS`
  (5, per `ghosttrace/CLAUDE.md`: "Deep Trace budget: 5 tool calls").
- `deep_trace.py:253-255`: once the budget is spent, `tools` is dropped
  from the next `messages.create()` call entirely -- "This forces Claude to
  respond with text rather than another tool call," not a request Claude
  could ignore.
- `deep_trace.py:308-316`: an explicit "synthesize now" message is appended
  once the budget is exhausted, so a readable result is guaranteed even
  mid-investigation.
- `deep_trace.py:318-325`: the whole function is wrapped so it **never
  raises** -- an API error becomes a returned dict with an `error` key,
  the same "never raises, caller decides" shape `glassbox.extraction.
  ExtractionResult` and `glassbox.limitations.check_overclaiming` both
  copy.

**GhostTrace's and CFIUS's extraction-and-validate pattern**
(`ghosttrace/claude_extractor.py:42-67`, `cfius_screener/claude_intake.py:
92-108`): both parse Claude's JSON, strip markdown fences, and check for
required fields before returning -- `claude_extractor.py:50-53`'s
`_require()` raises `ExtractorError` on a missing key;
`claude_intake.py:104-106` does the same inline. `glassbox.extraction`
generalizes the "validate before anything downstream sees it" half of this
pattern using pydantic instead of a hand-rolled required-fields list, so a
schema is declared once instead of re-implemented per project.

### The one genuinely new piece

**Bounded repair/retry does not exist anywhere in this portfolio as of
2026-07-04.** A targeted search (grep for `retry|repair|max_attempts|
ValidationError` plus a check of every `except json.JSONDecodeError` site)
across ghosttrace, cfius_screener, ai_policy_simulator, harvest_horizon,
sam_agent, friendshore, lease_translator, rai_compliance, sentinel,
cve_prioritizer, orbital_sentinel, ncf_ttx, ato_accelerator, entity_graph,
agent_trust, content_signal_analyzer, and risk_correlator found 21+ files
that catch a bad extraction -- and in every one, the `except` block raises
a project-specific error (`ExtractorError`, `IntakeError`, `AnalysisError`)
immediately. None re-prompt Claude with the specific validation failure and
ask it to self-correct. `glassbox.extraction.extract_structured()`'s
repair loop (re-send the pydantic `ValidationError` text, cap attempts,
keep every attempt in the result) is new capability this library adds on
top of the portfolio's existing "fail loud, don't fabricate" discipline --
not a distillation of a pattern that already existed. This is disclosed in
`extraction.py`'s own module docstring and in the spec's EX-3 design note,
not presented as proven prior art.

## 2. Human-confirmation gate (`glassbox.confirmation`)

**CFIUS Screener's real, working two-route intake flow**
(`cfius_screener/main.py:198-284`) is the single cleanest example in the
portfolio:

- `POST /intake` (`main.py:208-233`) calls `parse_deal_description()` and
  renders `intake_confirm.html` with Claude's proposed facts. The
  function's own comment: "Claude parses the description. Renders confirm
  screen -- **nothing is stored.**"
- `POST /intake/confirm` (`main.py:236-284`) rebuilds `TransactionFacts`
  from the **submitted form fields** -- which a human may have edited --
  never from Claude's raw JSON. Only this route calls
  `run_and_store()`, the single path that reaches `jurisdiction_engine.py`.
- The engine (`jurisdiction_engine.py`) has no idea whether the
  `TransactionFacts` it receives came from a human typing directly into
  the Milestone-1 form or from an edited Claude proposal -- by the time it
  runs, both look identical: confirmed.

`glassbox.confirmation.Proposed[T]` / `Confirmed[T]` generalizes this as a
type-level distinction instead of a two-route convention to remember:
`confirm()` is the *only* constructor for `Confirmed[T]`, and
`require_confirmed()` gives a runtime assertion for callers that skip
static type-checking. `was_edited` is a new field CFIUS's implementation
doesn't literally record but its behavior implies (the confirm screen is
an editable form) -- see the conformance results below for how that gap
shows up as an honest WARN, not an invented PASS.

## 3. Deterministic rules-engine interface (`glassbox.rules_engine`)

**CFIUS Screener's jurisdiction_engine.py** is the portfolio's textbook
case, and its own docstring states the discipline directly
(`jurisdiction_engine.py:1-15`):

> "This module is pure functions over structured input: no database, no
> web, no Claude... WHY deterministic: whether a CFIUS filing is legally
> MANDATORY is a question of law with civil penalties... for getting it
> wrong. A language model must never make that call."

- `jurisdiction_engine.py:110-130`: `Finding` (step/question/answer/
  determination/citation) and `Determination` (outcome + `findings: list[
  Finding]`) are the exact generic shapes `glassbox.rules_engine.Finding`/
  `Determination` copy.
- `jurisdiction_engine.py:137-143`: even an early `NOT_COVERED` exit
  returns the findings accumulated so far -- "the trail is the product,
  not just the verdict" (`cfius_screener/CLAUDE.md`).
- Every `Finding.citation` in the file points to a real 31 CFR Part 800
  section via `config.CITATIONS`, several marked `VERIFY` where the
  regulatory text wasn't independently confirmed by counsel -- a disclosed
  limitation, not a silent one.

What that module's docstring claims (zero Claude imports) was never
independently checked by any test in that project. `glassbox.rules_engine.
assert_deterministic()` makes the claim machine-checkable: it parses a
module's source with `ast` (never imports or executes it) and raises if it
finds an `anthropic`/`openai`/other LLM SDK import anywhere -- the same
claim, now a regression-tested guarantee instead of a comment that could
go stale.

## 4. Honest-limitations reporting (`glassbox.limitations`)

Two distinct enforcement shapes converge here, both real:

**Fixed, non-negotiable disclosure strings.** `media_provenance/config.py:
28-46` defines `SCOPE_DISCLAIMER` ("It is NOT a deepfake detector...") and
`ABSENCE_DISCLAIMER` ("No C2PA metadata found. This is NORMAL, not
suspicious..."). `media_provenance/explain.py:7-12` states the rule
directly: "The scope/absence disclaimers are NEVER produced by Claude and
NEVER skipped -- they are fixed strings from config.py, always prepended
by dashboard.py regardless of DEMO_MODE, live mode, or any Claude error."
`glassbox.limitations.LimitationsReport` generalizes this as dataclass
fields (`data_sources`, `caveats`) that `require_limitations()` refuses to
let through empty, rather than one project's specific two disclaimer
strings.

**Structural scanning of generated text before display.**
`content_signal_analyzer/framing_guard.py:1-9` states the reason this
exists at all: "Prompting Claude nicely and hoping is not enough... Every
generated report... is scanned for overclaiming patterns before it is ever
shown. A violation is never silently displayed." Its four regex patterns
(`framing_guard.py:19-28`) specifically target bot-percentage and
absolutist-certainty claims. `ai_policy_simulator/citation_verifier.py`
applies the identical enforcement shape to a different claim: a quoted
citation isn't shown as "verified" on trust -- `verify()`
(`citation_verifier.py:57-73`) deterministically checks the claimed quote
against the real indexed chunk text (near-verbatim match, `ratio >= 0.90`,
via `difflib.SequenceMatcher`) before the `Finding.verified` flag is ever
set `True`. Both are cited in `glassbox.limitations`'s module docstring;
`check_overclaiming()`/`assert_no_overclaiming()` generalize the pattern
with a caller-supplied pattern list instead of one project's hardcoded
regexes.

*A real bug this pattern was built to prevent, and did:*
`ai_policy_simulator`'s own close-out note (main CLAUDE.md, July 2 2026
session) documents that `consequences.py` and `scoring.py` built
citation-verified findings by construction, but `main.py` never actually
ran them through `citation_verifier.verify_all()` -- only persona findings
were checked. Every consequence/score finding displayed as `UNVERIFIED`
despite being exactly right, until the gap was found and fixed by moving
the verification call inside the modules themselves. The lesson generalizes
directly: an enforcement layer that exists in the codebase but isn't
actually wired into every display path is functionally the same as not
having it -- which is exactly what `glassbox.conformance`'s LM-3 check
verifies for a target project (see below).

## Structural separation as an architectural pattern (not directly reused, but informing design)

**Facility Risk Indicator's individual/institutional separation**
(`facility_risk_indicator/models.py:1-40`) is the sharpest example in the
portfolio of a discipline enforced by *what a type cannot represent*,
rather than a rule about what a type shouldn't contain:

> "FacilityInputs is deliberately the ONLY place facility data enters this
> tool, and it is deliberately incapable of representing an identifiable
> person. There is no name field, no employee ID field... if a future
> change needs to add a field here, the absence of any free-text or
> identifier field should be the thing that makes adding individual-level
> data feel like it doesn't fit, not a comment telling you not to."

`facility_risk_indicator/tests/test_models.py:15-30` makes this a
regression-tested guarantee: it scans every `FacilityInputs` field name
for forbidden substrings (`name`, `employee`, `person`, `ssn`, ...) and
fails the build if a future edit adds one. This is the same *design
philosophy* `glassbox.confirmation`'s `Proposed`/`Confirmed` split and
`glassbox.rules_engine.assert_deterministic()` both apply to a different
axis (AI-proposed vs. human-confirmed; LLM-reachable vs. not) -- make the
violation structurally awkward or machine-detectable, not merely
documented.

## Cross-project verification as empirical evidence (not directly reused, but load-bearing for this spec's premise)

**P72's Cross-Project Risk Correlation Engine catching P67's own staleness
bug** is the strongest empirical argument in the whole portfolio for why a
conformance checker like Glassbox's is worth building at all. P72
(`risk_correlator`) live-imports CVE Prioritizer's, Volt Typhoon
Assessor's, and ICS/SCADA Assessor's real, unmodified scoring engines
(via `isolate.py`'s `isolated_project_import()`, not a reimplementation)
and runs them against each other's real seed data. Doing so surfaced that
ICS/SCADA Assessor's own already-shipped demo report had gone stale: its
committed narrative text said two advisories scored 54.5/50.0 MEDIUM, but
actually running that project's own *current* scoring engine against the
same inputs computed 69.5/65.0 HIGH -- a discrepancy nobody had noticed
because nothing had ever run P67's engine against itself and compared,
across 225 passing tests. The fix was applied directly to P67 the same day
(all 225 pre-existing tests still passed). The general lesson --
**a codebase that only checks itself will not catch its own drift; an
independent tool that actually runs the real code catches what inspection
and self-testing both missed** -- is the same justification for why
Glassbox's conformance checker parses and statically analyzes a target
project's *actual* source rather than trusting that project's own README
or docstring claims about its architecture.

## What running the real checker against real (unmodified) projects found

`manifests/*.yaml` point the conformance checker at four real, pre-existing
projects. None were changed to score better. Results (2026-07-04):

| Project | Tier | Overall | Notable |
|---|---|---|---|
| cfius_screener | Mostly Glassbox | 68.0/100 | RE: 100/100 (jurisdiction_engine.py is exactly what the spec asks for). CG-1 WARNs: the real `/intake`->`/intake/confirm` split works, but predates Glassbox's `Confirmed[T]` type vocabulary, so the static check can't independently prove it -- an honest gap between "achieves the discipline" and "provably enforces it," not a failure. |
| ghosttrace | Mostly Glassbox | 63.8/100 | EX: 85/100 (real validate-before-use). RE-2/RE-3 WARN: findings are plain dicts, not a `Finding` dataclass with a citation field, so the checker correctly can't verify a trail structure that isn't there. |
| content_signal_analyzer | Prompted, Not Enforced | 56.0/100 | LM-3 PASSes for a subtle reason: `report.py:94`'s `assert_clean(report_text)` is called with **no** try/except around it -- a raise-based guard, stronger than a caught-and-handled one, but only recognized correctly after fixing `check_lm3` to treat assert-style and check-style enforcement differently (see CLAUDE.md's "real bug caught by testing" note). |
| facility_risk_indicator | Mostly Glassbox | 65.0/100 | RE: 100/100 (real `citation` field on `Finding`, real findings-trail list). CG/LM entirely "not evaluated": this project has no AI-proposed facts to confirm and no limitations-report-shaped output at all -- correctly scored as inapplicable, not failing. |

No project scores above 70/100, and that is the honest result: all four
were built well before this spec existed, satisfy some disciplines
completely and others not at all (by design, not by failure), and the
conformance checker's job is to say precisely which is which -- not to
flatter code that was never built against it.
