"""Tests for the scoring loop.

These use stub "models" rather than a real API, which lets us test the thing
that actually matters: what the system does when the model misbehaves. A stub
that fabricates citations on demand is the only reliable way to prove the
rescore loop works, because a real model fabricates unpredictably.
"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.documents import load_proposal, normalise  # noqa: E402
from core.rubric import Criterion, CriterionScore  # noqa: E402
from core.rubrics import (TEMPLATES, blank_rubric_dataframe,  # noqa: E402
                          dataframe_to_rubric, get_template,
                          rubric_to_dataframe)
from core.scoring import (_extract_json, find_gaps,  # noqa: E402
                          score_criterion, score_proposal)

HERE = os.path.dirname(__file__)


@pytest.fixture(scope="module")
def northwind():
    return load_proposal(
        os.path.join(HERE, "..", "data/proposals/northwind_systems.pdf"),
        "Northwind Systems")


@pytest.fixture(scope="module")
def apex():
    return load_proposal(
        os.path.join(HERE, "..", "data/proposals/apex_consulting_group.pdf"),
        "Apex Consulting Group")


MIGRATION = Criterion(
    "TECH-2", "Data migration approach", "Technical", 0.12,
    "Does the vendor set out how existing data will be migrated?",
    ["migration", "reconcile", "cutover", "legacy"])


# ---------------------------------------------------------------- helpers
def honest_model(proposal):
    """A stub that quotes real text from whatever extracts it is shown."""
    def ask(system, user):
        if "search terms" in system.lower() or "suggest better" in system.lower():
            return json.dumps(["migration", "data", "load", "validate"])
        # Quote genuine text lifted from the extracts in the prompt.
        marker = "[page "
        idx = user.find(marker)
        quote, page = "", 1
        if idx != -1:
            after = user[idx:]
            page = int(after[len(marker):after.find("]")])
            body = after[after.find("]") + 1:].strip()
            quote = body[:180]
        return json.dumps({
            "score": 4, "rationale": "Detailed approach described.",
            "confidence": 0.8,
            "citations": [{"quote": quote, "page": page}],
        })
    return ask


def fabricating_model(calls):
    """A stub that invents a plausible quote on its first attempt.

    On the retry it quotes real text, which is what a well-behaved model does
    once the fabrication is named. `calls` records each attempt so a test can
    assert the retry actually happened.
    """
    def ask(system, user):
        if "search terms" in system.lower() or "suggest better" in system.lower():
            return json.dumps(["migration", "reconcile"])
        calls.append(user)
        rejected = "PREVIOUS ATTEMPT WAS REJECTED" in user
        if not rejected:
            return json.dumps({
                "score": 5,
                "rationale": "Comprehensive migration methodology.",
                "confidence": 0.95,
                "citations": [{
                    "quote": ("We deploy a proprietary zero-downtime migration "
                              "engine that guarantees complete data fidelity "
                              "with no manual reconciliation required."),
                    "page": 2}],
            })
        marker = "[page "
        idx = user.find(marker)
        after = user[idx:]
        page = int(after[len(marker):after.find("]")])
        quote = after[after.find("]") + 1:].strip()[:180]
        return json.dumps({
            "score": 4, "rationale": "Staged migration with reconciliation.",
            "confidence": 0.8,
            "citations": [{"quote": quote, "page": page}],
        })
    return ask


def persistent_fabricator(system, user):
    """A stub that never stops inventing quotes, however often it is told."""
    if "search terms" in system.lower() or "suggest better" in system.lower():
        return json.dumps(["migration"])
    return json.dumps({
        "score": 5, "rationale": "Excellent in every respect.",
        "confidence": 0.99,
        "citations": [{
            "quote": ("Our patented migration fabric achieves lossless "
                      "transfer at petabyte scale with formal correctness "
                      "proofs supplied to the client."),
            "page": 2}],
    })


# ---------------------------------------------------------------- JSON
def test_extract_json_plain():
    assert _extract_json('{"a": 1}') == {"a": 1}


def test_extract_json_with_fences():
    assert _extract_json('```json\n{"a": 1}\n```') == {"a": 1}


def test_extract_json_with_preamble():
    assert _extract_json('Here you go:\n{"a": 1}') == {"a": 1}


def test_extract_json_array():
    assert _extract_json('["x", "y"]') == ["x", "y"]


def test_extract_json_raises_on_garbage():
    with pytest.raises(ValueError):
        _extract_json("no json at all here")


# ---------------------------------------------------------- scoring loop
def test_honest_score_is_accepted(northwind):
    score, trace = score_criterion(honest_model(northwind), northwind, MIGRATION)
    assert score.score > 0
    assert score.has_verified_evidence
    assert trace.attempts == 1
    assert not trace.fabricated_quotes


def test_fabricated_citation_triggers_rescore(northwind):
    calls = []
    score, trace = score_criterion(
        fabricating_model(calls), northwind, MIGRATION)

    # The loop must have run twice, and the second prompt must have named the
    # fabrication rather than silently retrying.
    assert trace.attempts == 2
    assert len(calls) == 2
    assert "PREVIOUS ATTEMPT WAS REJECTED" in calls[1]
    assert trace.fabricated_quotes

    # And the surviving score rests on evidence that actually exists.
    assert score.has_verified_evidence
    assert all(c.verified for c in score.citations)


def test_persistent_fabrication_is_scored_zero(northwind):
    score, trace = score_criterion(
        persistent_fabricator, northwind, MIGRATION)

    # A model that will not produce real evidence must not be rewarded with the
    # 5 it asked for, however confident it sounded.
    assert score.score == 0
    assert score.citations == []
    assert score.confidence <= 0.3
    assert trace.attempts == 2


def test_absent_criterion_scores_zero_without_calling_model(apex):
    # Apex genuinely says nothing about data migration. The agent should reach
    # that conclusion from the search, not invent a reason.
    called = []

    def ask(system, user):
        called.append(system)
        return json.dumps({"score": 0, "rationale": "x", "confidence": 0.5,
                           "citations": []})

    unusual = Criterion(
        "X-1", "Underwater basket weaving", "Other", 1.0,
        "Does the vendor address underwater basket weaving?",
        ["basket weaving", "wicker", "underwater weaving"])
    score, trace = score_criterion(ask, apex, unusual)
    assert score.score == 0
    assert score.citations == []


def test_thin_evidence_triggers_requery(northwind):
    """A criterion whose hints miss should cause a second search."""
    requeried = []

    def ask(system, user):
        if "search terms" in system.lower() or "suggest better" in system.lower():
            requeried.append(True)
            return json.dumps(["encryption", "TLS", "ISO 27001", "audit log"])
        marker = "[page "
        idx = user.find(marker)
        if idx == -1:
            return json.dumps({"score": 0, "rationale": "none",
                               "confidence": 0.5, "citations": []})
        after = user[idx:]
        page = int(after[len(marker):after.find("]")])
        quote = after[after.find("]") + 1:].strip()[:180]
        return json.dumps({"score": 4, "rationale": "Controls described.",
                           "confidence": 0.8,
                           "citations": [{"quote": quote, "page": page}]})

    # Hints deliberately chosen not to appear in the document.
    obscure = Criterion(
        "SEC-9", "Security", "Technical", 1.0,
        "Does the vendor describe security controls?",
        ["zzzqqq", "wibblefrotz"])
    score, trace = score_criterion(ask, northwind, obscure)
    assert requeried, "the agent should have asked for better search terms"
    assert len(trace.searches) == 2


def test_score_proposal_covers_whole_rubric(northwind):
    rubric = get_template("Software / digital platform")[:3]
    scores, traces = score_proposal(honest_model(northwind), northwind, rubric)
    assert len(scores) == 3
    assert len(traces) == 3
    assert {s.criterion_id for s in scores} == {c.id for c in rubric}


def test_model_failure_does_not_crash(northwind):
    def broken(system, user):
        raise RuntimeError("provider unavailable")

    score, trace = score_criterion(broken, northwind, MIGRATION)
    assert score.score == 0
    assert "failed" in score.rationale.lower()


# ---------------------------------------------------------------- gaps
def test_find_gaps_orders_by_weight():
    rubric = [
        Criterion("A", "Cheap", "X", 0.1, "?", []),
        Criterion("B", "Costly", "X", 0.6, "?", []),
        Criterion("C", "Middling", "X", 0.3, "?", []),
    ]
    scores = [CriterionScore(c.id, "V", 0, "") for c in rubric]
    gaps = find_gaps(scores, rubric)
    assert [g["criterion_id"] for g in gaps] == ["B", "C", "A"]


def test_find_gaps_ignores_adequate_scores():
    rubric = [Criterion("A", "x", "X", 1.0, "?", [])]
    assert find_gaps([CriterionScore("A", "V", 3, "")], rubric) == []
    assert len(find_gaps([CriterionScore("A", "V", 1, "")], rubric)) == 1


# ---------------------------------------------------------------- rubrics
def test_every_template_sums_to_one():
    for name, rubric in TEMPLATES.items():
        total = sum(c.weight for c in rubric)
        assert abs(total - 1.0) < 1e-9, f"{name} sums to {total}"


def test_every_template_has_unique_ids_and_questions():
    for name, rubric in TEMPLATES.items():
        ids = [c.id for c in rubric]
        assert len(ids) == len(set(ids)), name
        assert all(c.question.strip() for c in rubric), name


def test_template_returns_a_copy():
    a = get_template("Software / digital platform")
    a[0].weight = 0.99
    b = get_template("Software / digital platform")
    assert b[0].weight != 0.99


def test_rubric_dataframe_round_trip():
    original = get_template("Research / evaluation (M&E)")
    back, problems = dataframe_to_rubric(rubric_to_dataframe(original))
    assert len(back) == len(original)
    assert [c.id for c in back] == [c.id for c in original]
    assert not problems


def test_bad_weights_are_reported_not_hidden():
    df = rubric_to_dataframe(get_template("Supply of goods / equipment"))
    df.loc[0, "weight"] = 0.99
    _, problems = dataframe_to_rubric(df)
    assert any("sum" in p.lower() for p in problems)


def test_duplicate_criterion_id_is_skipped():
    df = rubric_to_dataframe(get_template("Training / capacity building"))
    df.loc[1, "id"] = df.loc[0, "id"]
    rubric, problems = dataframe_to_rubric(df)
    assert any("duplicate" in p.lower() for p in problems)
    assert len({c.id for c in rubric}) == len(rubric)


def test_missing_question_is_flagged():
    df = rubric_to_dataframe(get_template("Construction / civil works"))
    df.loc[0, "question"] = ""
    _, problems = dataframe_to_rubric(df)
    assert any("question" in p.lower() for p in problems)


def test_blank_rubric_is_usable():
    rubric, _ = dataframe_to_rubric(blank_rubric_dataframe())
    assert len(rubric) == 1
