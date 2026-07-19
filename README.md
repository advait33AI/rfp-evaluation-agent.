# RFP Evaluation Agent

An agent that scores vendor proposals against a weighted rubric and cannot claim
anything it cannot cite. Every score is backed by a quotation that is then
located in the source PDF by a mechanical check. Quotations that cannot be found
are rejected and the criterion is scored again.

Works on any procurement type: six rubric templates are included, all editable,
or you can build your own.

## The problem

Evaluating a dozen proposals against a dozen criteria is slow, and it drifts.
Evaluators anchor on the first strong submission, fatigue by proposal eight, and
score the same standard differently on Monday and Friday. Months later, when a
losing bidder asks why they scored 2 on data migration, nobody can reconstruct
the reasoning.

## What makes it agentic

Scoring one criterion is a loop, not a single call:

1. Search the proposal for evidence, seeded by the rubric's hints.
2. If the results look thin, ask the model for better search terms and search
   again. This matters because "the vendor did not address this" and "I searched
   badly" produce identical empty results, and telling them apart is the hard
   part of proposal review for humans too.
3. Score, with citations, or report the criterion as unaddressed.
4. Verify every citation mechanically against the source document.
5. If citations were fabricated, feed the objections back, name the invented
   quotes, and score again.

Steps 1, 3 and 5 use the model. Step 4 does not, and that is the point.

## Why verification is not another model call

A model asked to justify a score will sometimes produce a quote that is
plausible, on topic, and entirely invented. Asking a second model whether the
quote is real just moves the problem. So the check is mechanical: locate the
text in the document, or reject the score.

Matching is fuzzy rather than exact, because PDF extraction mangles hyphenation
and line breaks and models legitimately normalise whitespace. The threshold is
calibrated rather than guessed.

## Measured results

Run `python core/evaluate.py` to reproduce all of this. No API key needed.

**Retrieval.** For every criterion a proposal substantively addresses, does the
first search find it?

| Dataset | Recall |
|---|---|
| Software, 4 vendors | 26/26 (100%) |
| Research, 3 vendors | 13/13 (100%) |

**Verification.** Can the checker tell genuine quotes from invented ones?

| Quote type | n | Mean score | Result |
|---|---|---|---|
| Genuine text from the document | 105 | 99.6 | 0 falsely rejected |
| Real text, wrong vendor's document | 105 | 50.1 | correctly rejected |
| Plausible but invented | 35 | 49.5 | 0 accepted, highest 55.9 |

Threshold is 88, and the margin between the worst genuine quote and the best
fabricated one is 33 points. The threshold is not doing delicate work.

**End to end** (needs a key): `python core/evaluate.py --key YOUR_KEY` runs an
ablation, scoring every proposal with the verification loop disabled and then
enabled, and reports gap detection precision and recall against ground truth
plus the change in fabricated citation rate.

## Three bugs the evaluation found

Measurement is only worth building if it changes something. It changed three
things here.

**Quotes spanning a page break were rejected.** Pages were checked in isolation,
so a genuine quote starting at the foot of one page and finishing on the next
matched neither. Five in sixty honest citations were being thrown out.
Consecutive pages are now checked as pairs. False rejections went to zero.

**Retrieval had no stemming.** A rubric hint of "price" did not match a proposal
saying "pricing", because plain substring matching fails on it. The same problem
hit "migration" against "migrate" and "delivery" against "deliver". Light
stemming took software retrieval from 97% to 100%.

**The ground truth was measuring the wrong thing.** It recorded only "addressed"
or "absent", where addressed meant a section existed. So a proposal full of
"world-class" and "best-in-class" counted as having addressed everything, which
made the evaluation reward exactly the vendor this system is built to catch.
Ground truth now separates substantive, vague, and absent, and the agent is
expected to flag both vague and absent. Fixing this also revealed that one
rubric hint was the single letter "R", which under substring matching matched
any text containing that letter and was silently inflating the retrieval score.

## Behaviour under a misbehaving model

Tested with stub models, because a real model fabricates unpredictably and no
reliable test can be built on that:

- A model that fabricates once is caught, told which quote failed, and scores
  again on real evidence.
- A model that fabricates persistently is scored 0, not the 5 it confidently
  asked for, and its citations are discarded.
- A criterion genuinely absent from a proposal is scored 0 without inventing a
  reason.
- A provider outage produces a scored 0 with an explanation, not a crash.

## Why synthetic proposals

Real vendor proposals are confidential. The bundled documents are generated,
which is not a limitation dressed up as a feature: because they are constructed,
we know exactly what each does and does not contain, so the agent's answers can
be marked right or wrong.

Two sets are included, to show the engine is not tuned to one sector:

- **Software platform**, 4 vendors, 7 planted gaps
- **Research and evaluation**, 3 vendors, 5 planted gaps

Each set contains a deliberately vague submission, full of "world-class" and
"best-in-class" with no specifics. That is the proposal type that most often
fools human evaluators, and it is the real test of whether the agent scores
substance or tone.

## Rubric templates

Software and digital platforms, construction and civil works, consulting and
advisory services, research and evaluation, supply of goods, training and
capacity building. Weights are checked and reported rather than silently
normalised, because a rubric that does not sum to 1.0 produces scores that
cannot be compared with one that does.

## Running it

```bash
pip install -r requirements.txt
python core/generate.py          # writes the software proposals
python core/generate_me.py       # writes the research proposals
python -m pytest tests/ -v       # 56 tests
python core/evaluate.py          # measured results, no key needed
streamlit run app.py
```

The Verify tab works without an API key. Scoring needs a free Groq key from
console.groq.com, entered in the sidebar or set as `GROQ_API_KEY` in secrets.

## Layout

```
app.py                    Streamlit interface
core/
  rubric.py               criteria, scale, weighted scoring
  rubrics.py              six templates plus editing
  documents.py            PDF parsing with page anchors, search
  verify.py               deterministic citation verification
  scoring.py              the agentic scoring loop
  llm.py                  Groq adapter
  report.py               Excel matrix and Word memo
  generate.py             software proposals plus ground truth
  generate_me.py          research proposals plus ground truth
  evaluate.py             the evaluation harness
tests/                    56 tests
```

## Notes for an interview

- The model proposes, the document disposes. Any claim in the output traces to a
  passage a reviewer can open and read.
- The re-query step exists because absence of evidence and failure to search look
  identical, and conflating them is the most common error in this task.
- The audit sheet records every rejected score. In procurement, how a score was
  reached matters as much as the score once a decision is challenged.
