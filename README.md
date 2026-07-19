# RFP Evaluation Agent

Scores vendor proposals against a weighted rubric and backs every score with a
quotation that is verified against the source document. Quotations that cannot
be located are rejected, and the criterion is scored again.

Works with any procurement type. Six rubric templates are included, all editable,
or you can define your own.

<!-- Add a screenshot here once you have run the app:
![Citation verification](docs/verify.png)
-->

---

## The problem

Comparing a dozen proposals against a dozen criteria is slow and inconsistent.
Three failure modes recur in manual evaluation:

**Anchoring.** The first strong submission sets an unconscious benchmark, and
later proposals are judged against it rather than against the rubric.

**Drift.** The same standard is applied differently on proposal two and proposal
eleven, and differently again on a Friday afternoon.

**Unrecoverable reasoning.** Months later, when a losing bidder asks why they
scored 2 on data migration, the answer usually exists only in a scoresheet cell
and someone's memory.

Automating this with a language model introduces a fourth problem. A model asked
to justify a score will sometimes produce a quotation that is fluent, on topic,
and absent from the document. In procurement, an award defended by a citation
that does not exist is worse than no automation at all.

## The approach

The system is built around one constraint: **a score above zero requires a
quotation that can be located in the source document.**

That constraint is enforced mechanically rather than by prompting. After the
model produces a score and its supporting quotations, each quotation is matched
against the parsed PDF. If it cannot be found, the score is rejected, the model
is told which quotation failed, and it scores again.

This single rule addresses both audiences the system serves. For engineering, it
is hallucination control with a checkable ground truth. For procurement, it
produces an audit trail, which is what makes a contested award defensible.

### Why verification is not delegated to a second model

A natural alternative is to ask a second model to check the first one's work.
That approach inherits the original problem: the checker can also be wrong, and
its errors correlate with the first model's errors, since both are drawn from
similar training distributions.

Matching text against a document has a definite answer. The text is present or
it is not. Locating it requires no judgment, so it is implemented as a
deterministic function with no model involved.

Matching is fuzzy rather than exact, because PDF text extraction introduces
hyphenation and line-break artefacts, and models legitimately normalise
whitespace when quoting. The similarity threshold is calibrated against measured
data rather than chosen by intuition.

## How it works

Scoring a single criterion runs as a loop rather than a single call:

```
  1  SEARCH        Retrieve passages using the rubric's evidence hints
                   |
  2  RE-QUERY      If little was retrieved, ask the model for better search
     (conditional) terms and search again
                   |
  3  SCORE         Model assigns 0-5 with supporting quotations, or reports
                   the criterion as unaddressed
                   |
  4  VERIFY        Locate each quotation in the source PDF (deterministic)
                   |
  5  RE-SCORE      If quotations were not found, name them and score again
     (conditional)
```

Steps 1, 2, 3 and 5 involve the model. Step 4 does not.

**Why step 2 exists.** An empty search result is ambiguous. It can mean the
vendor did not address the criterion, or that the search terms were wrong.
Treating the two as identical produces false gap reports, which penalise a
vendor for content they actually submitted. When retrieval returns little, the
system asks the model to propose alternative vocabulary and searches again
before concluding anything.

**Why step 5 exists.** Prompting a model not to fabricate reduces fabrication
but does not eliminate it. Detection plus correction is more reliable than
instruction alone. When verification fails, the failed quotations are named
explicitly in the retry, which gives the model concrete feedback rather than a
general warning.

**Termination.** Re-scoring is capped. A model that cannot produce verifiable
evidence after two attempts has its score reduced to zero and its unverified
citations discarded, rather than being retried indefinitely.

## Architecture

The core scoring logic has no knowledge of any model provider. `score_criterion`
receives an `ask(system, user) -> str` callable, which is constructed in
`core/llm.py`. That is the only module aware of the Groq API.

This separation has two practical consequences. Switching providers requires
changing one file. And the scoring loop can be tested against stub models that
reproduce specific failure modes on demand, which is otherwise impossible: a
real model fabricates unpredictably, so tests built on one cannot be relied upon.

```
core/
  rubric.py       Criterion and score data model, anchored 0-5 scale
  rubrics.py      Six procurement templates, editing and validation
  documents.py    PDF parsing with page anchors, stemmed keyword search
  verify.py       Deterministic citation verification (no model)
  scoring.py      The scoring loop, provider-agnostic
  llm.py          Groq adapter, the only provider-aware module
  report.py       Excel scoring matrix and Word evaluation memo
  evaluate.py     Evaluation harness
  generate.py     Synthetic software proposals plus ground truth
  generate_me.py  Synthetic research proposals plus ground truth
app.py            Streamlit interface
tests/            56 tests
```

### The rubric

Ten or so weighted criteria, each with a question the evaluator is answering and
hints that seed the first search. Scores run 0 to 5 against anchored
descriptions, since numeric levels without written anchors are where inter-rater
consistency breaks down.

Weights are validated and reported rather than silently normalised. A rubric
whose weights do not sum to 1.0 produces scores that cannot be compared with one
that does, and hiding that would make two evaluation runs look comparable when
they are not.

### Scoring the vague proposal

A recurring pattern in real tenders is the submission that reads impressively
and commits to nothing: confident language, sector vocabulary, no specifics. The
scoring prompt addresses this directly, instructing that assertions without
concrete detail score 1 rather than higher, regardless of fluency. This case is
represented in the test data and measured explicitly.

## Evaluation

Two modes, because the deterministic and model-dependent parts need different
things.

**Offline** requires no API key and measures retrieval and verification:

```bash
python core/evaluate.py
```

**End to end** requires a key and measures the agent against ground truth,
including an ablation that runs the same proposals with the verification loop
disabled and then enabled:

```bash
python core/evaluate.py --key YOUR_GROQ_KEY
```

### Measured results

Retrieval, for every criterion a proposal substantively addresses:

| Dataset | Recall |
|---|---|
| Software, 4 vendors | 26/26 (100%) |
| Research, 3 vendors | 13/13 (100%) |

Verification, across 245 test quotations:

| Quotation type | n | Mean score | Outcome |
|---|---|---|---|
| Genuine text from the document | 105 | 99.6 | 0 falsely rejected |
| Real text, different vendor's document | 105 | 50.1 | correctly rejected |
| Plausible but invented | 35 | 49.5 | 0 accepted, highest 55.9 |

The threshold is 88. The gap between the lowest-scoring genuine quotation and
the highest-scoring fabrication is 33 points, so the threshold sits in a wide
margin rather than at a sensitive boundary.

### Test data and why it is synthetic

Real proposals are commercially confidential. The bundled documents are
generated, which also makes measurement possible: because their content is
constructed, ground truth is known exactly rather than inferred, and the agent's
output can be marked correct or incorrect.

Ground truth classifies each criterion in each proposal as one of three states:

- **substantive** — answered with specifics
- **vague** — a section exists but commits to nothing checkable
- **absent** — the proposal is silent

Both vague and absent are treated as gaps the agent should flag. Distinguishing
them from substantive answers is the primary function of the system, so an
evaluation that counted a vague section as addressed would measure the opposite
of the intended behaviour.

Two datasets are included, to confirm the engine is not tuned to one sector:

| Dataset | Vendors | Criteria | Vague sections | Absent sections |
|---|---|---|---|---|
| Software platform | 4 | 10 | 7 | 7 |
| Research and evaluation | 3 | 8 | 6 | 5 |

### Behaviour under adverse conditions

Tested against stub models that reproduce specific failure modes:

| Condition | Behaviour |
|---|---|
| Model fabricates a citation once | Detected, named in the retry, re-scored on verified evidence |
| Model fabricates persistently | Score reduced to 0, unverified citations discarded |
| Criterion genuinely absent | Scored 0 without inventing a rationale |
| Provider unavailable | Scored 0 with the error reported, no crash |
| Malformed JSON from the model | Recovered by extraction, or scored 0 with an explanation |

## Rubric templates

| Template | Criteria | Weighted toward |
|---|---|---|
| Software / digital platform | 10 | Migration, track record, support |
| Construction / civil works | 9 | Method statement, programme realism, safety record |
| Consulting / advisory services | 8 | Team leader credentials, methodology |
| Research / evaluation (M&E) | 8 | Design rigour, sampling, ethics |
| Supply of goods / equipment | 7 | Specification compliance, price, lead times |
| Training / capacity building | 7 | Curriculum design, trainer credentials, outcomes |

Weightings reflect how these procurements are typically decided rather than how
they are typically presented. In software the deciding factors are usually data
migration and post-launch support rather than the technology stack. In advisory
work the named team dominates, because the team is the deliverable.

## Installation

```bash
pip install -r requirements.txt

python core/generate.py       # generate the software proposals
python core/generate_me.py    # generate the research proposals

python -m pytest tests/ -v    # 56 tests
python core/evaluate.py       # measured results, no key required

streamlit run app.py
```

A free Groq API key from console.groq.com enables scoring, the evaluation
harness's end-to-end mode, and interview question generation. It can be entered
in the sidebar or set as `GROQ_API_KEY` in `.streamlit/secrets.toml`.

The Verify tab, the test suite, and offline evaluation all run without a key.

There is also `run_in_colab.ipynb` for running the whole project in Google Colab,
including a public URL for the interface.

## Using the interface

**Rubric.** Select a template and edit it, or build one from scratch. Weight
validation is live.

**Verify.** Paste any text and see whether it exists in a loaded document. This
demonstrates the verification layer directly and requires no API key.

**Score.** Runs the evaluation across all loaded proposals.

**Results.** Scoring matrix, per-criterion evidence with verification status,
gaps ordered by weighted impact, and generated interview questions.

**Export.** An Excel workbook containing the scoring matrix, every citation with
its verification status, and an audit sheet recording each score that was
rejected and re-scored. Plus a Word evaluation memo.

## Development notes

The evaluation harness was built after the scoring pipeline, and changed three
things about it.

**Page-boundary citations.** Verification checked each page independently, so a
quotation beginning near the foot of one page and ending on the next matched
neither. This rejected 5 of 60 genuine citations. Consecutive pages are now
checked as pairs, and false rejections fell to zero.

**Word-variant retrieval.** Search used raw substring matching, so a rubric hint
of "price" did not match a proposal saying "pricing", and the same failure
applied to migration against migrate, delivery against deliver. Light stemming
was added, taking software retrieval recall from 97% to 100%.

**Ground truth definition.** Ground truth originally recorded only addressed or
absent, where addressed meant a section existed under that heading. Under that
definition a proposal consisting entirely of unsupported assertions counted as
having addressed every criterion. The three-state classification above replaced
it. Correcting this also exposed a rubric hint consisting of the single letter
"R", which under substring matching matched any passage containing that letter
and had been inflating the reported retrieval score.

## Limitations

**Retrieval is lexical.** Stemmed keyword matching, not semantic search. A
vendor using vocabulary entirely absent from the rubric hints may be missed on
the first pass. The re-query step mitigates this but does not remove it.
Embedding-based retrieval would be the more robust approach.

**Model output is parsed, not constrained.** JSON is extracted from the
response with fallback handling rather than enforced through structured output
or function calling. This works, but native structured output would eliminate a
category of failure rather than recovering from it.

**No caching or concurrency.** Scoring is sequential, and re-running an
evaluation re-scores everything. For ten vendors against ten criteria this is
noticeable.

**Prompt injection is not defended against.** Proposal text is untrusted input
that reaches the model directly. A document containing instructions addressed to
the evaluator could influence a score. The verification layer limits the damage,
since a fabricated citation is still rejected, but the score itself could be
manipulated. Input sanitisation and instruction-hierarchy defences would be the
next addition.

**Ground truth is synthetic.** Measured performance is against constructed
documents whose structure is known. Real proposals are longer, less consistently
formatted, and include tables and scanned pages that the current parser handles
less well.

## License

MIT. See [LICENSE](LICENSE).
