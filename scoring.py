"""The scoring agent.

This is where the agentic behaviour lives. Scoring one criterion is not a single
model call, it is a loop:

  1. Search the proposal for evidence, seeded by the rubric's hints.
  2. If what comes back looks thin, ask the model for better search terms and
     search again. This matters because "the vendor did not address this" and
     "I searched badly" produce identical-looking empty results, and telling
     them apart is the hard part of proposal review for humans too.
  3. Score, with citations, or explicitly report the criterion as unaddressed.
  4. Verify every citation mechanically against the source document.
  5. If citations were fabricated, feed the verifier's objections back and score
     again with the fabrications named.

Only steps 1, 3 and 5 involve the model. Step 4 is deterministic and lives in
verify.py. That separation is the point: the model proposes, the document
disposes.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from core.documents import Chunk, Proposal, keyword_search
from core.rubric import MAX_SCORE, SCALE, Citation, Criterion, CriterionScore
from core.verify import verify_all

MAX_RESCORE_ATTEMPTS = 2      # after this, keep the best honest attempt
MIN_EVIDENCE_CHARS = 400      # below this, the first search counts as thin


SCORING_SYSTEM = """You are an experienced procurement evaluator scoring one \
vendor proposal against one criterion.

You will be given the criterion, the scoring scale, and extracts from the \
proposal. Score only on what the extracts actually say.

Hard rules:
- Every score above 0 must be supported by at least one direct quote copied \
exactly from the extracts. Copy the words character for character. Do not \
paraphrase, tidy, or reconstruct a quote from memory.
- If the extracts do not address the criterion, score 0 and return no citations. \
That is a valid and useful answer, not a failure.
- Confident, fluent language with no specifics is weak evidence. Score claims \
like "world-class" or "industry-leading" as 1, not higher, unless backed by \
concrete detail. A vendor that sounds impressive while committing to nothing is \
the most common trap in proposal evaluation.
- Do not reward length. Two specific sentences beat two vague pages.
- Do not use em-dashes anywhere in your output.

Return ONLY a JSON object, no preamble and no markdown fences:
{"score": <0-5>, "rationale": "<two sentences max>", "confidence": <0.0-1.0>,
 "citations": [{"quote": "<exact text from the extracts>", "page": <number>}]}"""

REQUERY_SYSTEM = """You are helping search a vendor proposal for evidence about \
one specific criterion.

The first search returned little. Suggest better search terms: words and short \
phrases that would appear in a proposal section addressing this criterion, \
including synonyms and the vocabulary different vendors might use for the same \
idea.

Return ONLY a JSON array of 6 to 10 short strings, no preamble and no fences:
["term one", "term two", ...]"""


@dataclass
class ScoringTrace:
    """The audit trail for one criterion, kept for inspection.

    This exists because how a score was reached matters as much as the score
    when a procurement decision is challenged.
    """

    criterion_id: str
    vendor: str
    searches: list[list[str]] = field(default_factory=list)
    chunks_seen: list[str] = field(default_factory=list)
    attempts: int = 0
    verifier_objections: list[str] = field(default_factory=list)
    fabricated_quotes: list[str] = field(default_factory=list)
    final_score: int | None = None

    @property
    def needed_requery(self) -> bool:
        return len(self.searches) > 1

    @property
    def needed_rescore(self) -> bool:
        return self.attempts > 1


def _extract_json(text: str) -> dict | list:
    """Pull JSON out of a model response, tolerating fences and preamble."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # Fall back to the first balanced object or array in the text.
    for opener, closer in (("{", "}"), ("[", "]")):
        start = text.find(opener)
        end = text.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                continue
    raise ValueError(f"No JSON found in model response: {text[:200]}")


def _format_extracts(chunks: list[Chunk]) -> str:
    return "\n\n".join(f"[page {c.page}] {c.text}" for c in chunks)


def _scale_text() -> str:
    return "\n".join(f"{k}: {v}" for k, v in SCALE.items())


def score_criterion(ask, proposal: Proposal, criterion: Criterion,
                    trace: ScoringTrace | None = None
                    ) -> tuple[CriterionScore, ScoringTrace]:
    """Score one vendor against one criterion, with search and rescore loops.

    Args:
        ask: Callable (system, user) -> str. Injected so this module has no
            direct dependency on any provider, and so tests can supply a stub.
        proposal: The parsed proposal.
        criterion: The criterion to score.
        trace: Optional trace to populate; one is created if not supplied.

    Returns:
        The score and the trace of how it was reached.
    """
    trace = trace or ScoringTrace(criterion.id, proposal.vendor)

    # --- Step 1: first search, seeded by the rubric's hints.
    terms = list(criterion.evidence_hints) or [criterion.name]
    trace.searches.append(terms)
    chunks = keyword_search(proposal, terms, limit=6)
    evidence_chars = sum(len(c.text) for c in chunks)

    # --- Step 2: if the evidence looks thin, get better terms and try again.
    if evidence_chars < MIN_EVIDENCE_CHARS:
        try:
            raw = ask(REQUERY_SYSTEM,
                      f"Criterion: {criterion.name}\n"
                      f"Question: {criterion.question}\n"
                      f"Terms already tried: {', '.join(terms)}")
            new_terms = [str(t) for t in _extract_json(raw)][:10]
            if new_terms:
                trace.searches.append(new_terms)
                extra = keyword_search(proposal, new_terms, limit=6)
                seen = {c.id for c in chunks}
                chunks.extend(c for c in extra if c.id not in seen)
        except Exception:
            # A failed re-query should not sink the score: proceed with what the
            # first search found and let the evidence speak.
            pass

    trace.chunks_seen = [c.id for c in chunks]

    if not chunks:
        # Nothing found after both searches. This is a real finding.
        score = CriterionScore(
            criterion_id=criterion.id, vendor=proposal.vendor, score=0,
            rationale="No content addressing this criterion was found in the "
                      "proposal.",
            citations=[], confidence=0.8, attempts=1)
        trace.attempts = 1
        trace.final_score = 0
        return score, trace

    # --- Steps 3 to 5: score, verify, and rescore if citations were invented.
    objections: list[str] = []
    best: CriterionScore | None = None

    for attempt in range(1, MAX_RESCORE_ATTEMPTS + 1):
        trace.attempts = attempt

        user = (
            f"CRITERION: {criterion.name}\n"
            f"QUESTION: {criterion.question}\n\n"
            f"SCORING SCALE:\n{_scale_text()}\n\n"
            f"PROPOSAL EXTRACTS (vendor: {proposal.vendor}):\n"
            f"{_format_extracts(chunks)}"
        )
        if objections:
            user += (
                "\n\nYOUR PREVIOUS ATTEMPT WAS REJECTED. The following quotes "
                "could not be found in the document:\n"
                + "\n".join(f"- {o}" for o in objections)
                + "\n\nQuote only text that appears verbatim in the extracts "
                  "above. If you cannot find a supporting quote, lower the "
                  "score accordingly.")

        try:
            data = _extract_json(ask(SCORING_SYSTEM, user))
        except Exception as exc:
            score = CriterionScore(
                criterion.id, proposal.vendor, 0,
                f"Scoring failed: {exc}", [], 0.0, attempt)
            trace.final_score = None
            return score, trace

        raw_score = int(data.get("score", 0))
        citations = [
            Citation(quote=str(c.get("quote", "")), page=c.get("page"))
            for c in data.get("citations", []) if str(c.get("quote", "")).strip()
        ]

        # Deterministic check. No model involved.
        citations, problems = verify_all(proposal, citations)

        candidate = CriterionScore(
            criterion_id=criterion.id,
            vendor=proposal.vendor,
            score=max(0, min(MAX_SCORE, raw_score)),
            rationale=str(data.get("rationale", "")).strip(),
            citations=citations,
            confidence=float(data.get("confidence", 0.5)),
            attempts=attempt,
            rejected_reasons=list(objections),
        )

        fabricated = [c for c in citations if not c.verified]
        if fabricated:
            trace.fabricated_quotes.extend(c.quote for c in fabricated)
        trace.verifier_objections.extend(problems)

        # A score above 0 with no verified evidence is exactly what this system
        # exists to catch, so it does not stand.
        unsupported = candidate.score > 0 and not candidate.has_verified_evidence

        if not unsupported:
            trace.final_score = candidate.score
            return candidate, trace

        best = candidate
        objections = [f'"{c.quote[:100]}"' for c in fabricated] or [
            "No verifiable quote was supplied to support a score above zero."]

    # Out of attempts. Keep only verified citations and cap the score at the
    # level the surviving evidence can actually support.
    assert best is not None
    verified = [c for c in best.citations if c.verified]
    final = CriterionScore(
        criterion_id=criterion.id,
        vendor=proposal.vendor,
        score=best.score if verified else 0,
        rationale=(best.rationale if verified else
                   "Scored 0: the evaluator could not supply any quote that "
                   "exists in the proposal."),
        citations=verified,
        confidence=min(best.confidence, 0.3),
        attempts=MAX_RESCORE_ATTEMPTS,
        rejected_reasons=objections,
    )
    trace.final_score = final.score
    return final, trace


def score_proposal(ask, proposal: Proposal, rubric: list[Criterion],
                   progress=None
                   ) -> tuple[list[CriterionScore], list[ScoringTrace]]:
    """Score one proposal against every criterion in the rubric."""
    scores, traces = [], []
    for i, criterion in enumerate(rubric, start=1):
        if progress:
            progress(i, len(rubric), criterion.name)
        score, trace = score_criterion(ask, proposal, criterion)
        scores.append(score)
        traces.append(trace)
    return scores, traces


def find_gaps(scores: list[CriterionScore],
              rubric: list[Criterion]) -> list[dict]:
    """Criteria a vendor failed to address, worst weighted impact first.

    Sorting by weight matters: a gap on a criterion worth 2 percent is trivia,
    the same gap on one worth 20 percent decides the award.
    """
    by_id = {c.id: c for c in rubric}
    gaps = []
    for s in scores:
        if not s.is_gap:
            continue
        crit = by_id.get(s.criterion_id)
        if crit is None:
            continue
        gaps.append({
            "criterion_id": s.criterion_id,
            "name": crit.name,
            "category": crit.category,
            "weight": crit.weight,
            "score": s.score,
            "points_lost": crit.weight * 100,
            "question": crit.question,
        })
    gaps.sort(key=lambda g: -g["weight"])
    return gaps


INTERVIEW_SYSTEM = """You are preparing an evaluation panel to interview a \
shortlisted vendor.

You will be given the criteria where the vendor scored poorly or gave vague \
answers. Write questions that force a specific, verifiable answer and would be \
uncomfortable to answer with generalities.

Rules:
- One question per weakness, in priority order.
- Ask for specifics: numbers, names, dates, documents, references.
- Do not ask questions the proposal already answers.
- Do not use em-dashes anywhere in your output.

Return ONLY a JSON array of objects, no preamble and no fences:
[{"criterion_id": "<id>", "question": "<the question>", "why": "<what a good \
answer would contain, one sentence>"}]"""


def interview_questions(ask, vendor: str, scores: list[CriterionScore],
                        rubric: list[Criterion], threshold: int = 2
                        ) -> list[dict]:
    """Generate targeted interview questions for a vendor's weak areas."""
    by_id = {c.id: c for c in rubric}
    weak = [s for s in scores if s.score <= threshold]
    if not weak:
        return []

    lines = []
    for s in sorted(weak, key=lambda x: -by_id[x.criterion_id].weight
                    if x.criterion_id in by_id else 0):
        crit = by_id.get(s.criterion_id)
        if crit is None:
            continue
        lines.append(
            f"- {crit.id} {crit.name} (weight {crit.weight:.0%}), scored "
            f"{s.score}/5: {s.rationale}")

    try:
        data = _extract_json(ask(
            INTERVIEW_SYSTEM,
            f"VENDOR: {vendor}\n\nWEAK AREAS:\n" + "\n".join(lines)))
        return [d for d in data if isinstance(d, dict)]
    except Exception:
        return []
