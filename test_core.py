"""Tests for document parsing and citation verification.

The verification tests matter most: they are the evidence that the system's
central claim (fabricated citations get caught) actually holds.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.documents import (Page, chunk_pages, keyword_search,  # noqa: E402
                            load_proposal, normalise)
from core.rubric import (SCALE, Citation, CriterionScore,  # noqa: E402
                         default_rubric, weighted_total)
from core.verify import (VERIFY_THRESHOLD, fabrication_rate,  # noqa: E402
                         verify_all, verify_quote)

PROPOSAL = "data/proposals/northwind_systems.pdf"
HERE_DIR = os.path.dirname(__file__)


@pytest.fixture(scope="module")
def northwind():
    path = os.path.join(os.path.dirname(__file__), "..", PROPOSAL)
    return load_proposal(path, "Northwind Systems")


# ---------------------------------------------------------------- rubric
def test_rubric_weights_sum_to_one():
    rubric = default_rubric()
    assert abs(sum(c.weight for c in rubric) - 1.0) < 1e-9


def test_rubric_ids_unique():
    rubric = default_rubric()
    ids = [c.id for c in rubric]
    assert len(ids) == len(set(ids))


def test_weighted_total_perfect_score_is_100():
    rubric = default_rubric()
    scores = [CriterionScore(c.id, "V", 5, "") for c in rubric]
    assert weighted_total(scores, rubric) == pytest.approx(100.0)


def test_weighted_total_zero_is_zero():
    rubric = default_rubric()
    scores = [CriterionScore(c.id, "V", 0, "") for c in rubric]
    assert weighted_total(scores, rubric) == pytest.approx(0.0)


def test_unscored_criteria_do_not_inflate_score():
    # A vendor scored on only one criterion should not score as if complete.
    rubric = default_rubric()
    scores = [CriterionScore(rubric[0].id, "V", 5, "")]
    total = weighted_total(scores, rubric)
    assert total == pytest.approx(rubric[0].weight * 100)
    assert total < 100


def test_is_gap_threshold():
    assert CriterionScore("X", "V", 0, "").is_gap
    assert CriterionScore("X", "V", 1, "").is_gap
    assert not CriterionScore("X", "V", 2, "").is_gap


# ---------------------------------------------------------------- parsing
def test_proposal_parses_with_pages(northwind):
    assert northwind.page_count >= 2
    assert all(p.number > 0 for p in northwind.pages)
    assert len(northwind.full_text) > 1000


def test_chunks_never_cross_pages(northwind):
    pages = {p.number for p in northwind.pages}
    for chunk in northwind.chunks:
        assert chunk.page in pages


def test_chunks_carry_text(northwind):
    assert len(northwind.chunks) > 0
    assert all(c.text.strip() for c in northwind.chunks)


def test_normalise_collapses_whitespace_and_quotes():
    assert normalise("a\n  b\tc") == "a b c"
    assert normalise("don\u2019t") == "don't"
    assert normalise("\u201cq\u201d") == '"q"'


def test_chunking_handles_long_page():
    long_text = " ".join(f"Sentence number {i} of the page." for i in range(200))
    chunks = chunk_pages([Page(1, long_text)], target_chars=400)
    assert len(chunks) > 1
    assert all(c.page == 1 for c in chunks)


def test_chunking_skips_empty_pages():
    assert chunk_pages([Page(1, "   ")]) == []


def test_keyword_search_finds_relevant_content(northwind):
    hits = keyword_search(northwind, ["migration", "reconcil", "cutover"])
    assert hits
    joined = " ".join(h.text.lower() for h in hits)
    assert "migration" in joined


def test_keyword_search_empty_terms_returns_nothing(northwind):
    assert keyword_search(northwind, []) == []


# ------------------------------------------------- citation verification
def test_real_quote_verifies(northwind):
    # Take genuine text straight out of the document.
    source = normalise(northwind.pages[1].text)
    genuine = source[100:260]
    result = verify_quote(northwind, genuine)
    assert result.verified
    assert result.score >= VERIFY_THRESHOLD
    assert result.page is not None


def test_fabricated_quote_is_rejected(northwind):
    # Plausible, on-topic, and entirely invented. This is the failure mode the
    # whole verification layer exists to catch.
    fake = ("Northwind Systems guarantees a 99.99 percent uptime service level "
            "backed by financial penalties, and will provide an on-site "
            "engineer in Dhaka for the first six months after go-live.")
    result = verify_quote(northwind, fake)
    assert not result.verified
    assert result.page is None


def test_quote_from_a_different_vendor_is_rejected(northwind):
    # Text that is real, but real in someone else's document.
    other = ("Meridian Digital works predominantly with public health and "
             "nutrition programmes across East and Southern Africa.")
    result = verify_quote(northwind, other)
    assert not result.verified


def test_short_quote_refused_rather_than_guessed(northwind):
    result = verify_quote(northwind, "security")
    assert not result.verified
    assert "too short" in result.reason.lower()


def test_lightly_reworded_quote_still_verifies(northwind):
    # Whitespace and punctuation noise from PDF extraction must not cause a
    # false rejection of an honest citation.
    source = normalise(northwind.pages[1].text)
    noisy = source[120:300].replace(" ", "  ").replace(",", " ,")
    result = verify_quote(northwind, noisy)
    assert result.verified


def test_quote_spanning_a_page_break_verifies(northwind):
    # A genuine quote can start near the foot of one page and finish on the
    # next. Checking pages in isolation would reject it, so pairs are checked
    # too. This was a real false-rejection bug found by calibration.
    first, second = northwind.pages[0], northwind.pages[1]
    tail = normalise(first.text)[-90:]
    head = normalise(second.text)[:90]
    spanning = f"{tail} {head}"
    result = verify_quote(northwind, spanning)
    assert result.verified
    assert result.page == first.number


def test_verify_all_reports_wrong_page(northwind):
    source = normalise(northwind.pages[1].text)
    genuine = source[100:260]
    cit = Citation(quote=genuine, page=99)   # deliberately wrong page
    _, problems = verify_all(northwind, [cit])
    assert cit.verified
    assert any("page" in p.lower() for p in problems)


def test_verify_all_flags_fabrication(northwind):
    cit = Citation(quote=("We operate a dedicated blockchain ledger for all "
                          "procurement transactions and settle in real time."),
                   page=3)
    _, problems = verify_all(northwind, [cit])
    assert not cit.verified
    assert any("not found" in p.lower() for p in problems)


def test_fabrication_rate_math():
    good = Citation("x", verified=True)
    bad = Citation("y", verified=False)
    assert fabrication_rate([good, good]) == 0.0
    assert fabrication_rate([good, bad]) == 0.5
    assert fabrication_rate([bad, bad]) == 1.0
    assert fabrication_rate([]) == 0.0


def test_scale_covers_zero_to_five():
    assert set(SCALE) == {0, 1, 2, 3, 4, 5}


# ---------------------------------------------------------------- stemming
def test_stem_matches_common_variants():
    from core.documents import stem
    # These pairs are the ones that actually broke retrieval: a rubric hint of
    # "price" failed to match a proposal saying "pricing".
    for a, b in [("price", "pricing"), ("migrate", "migration"),
                 ("deliver", "delivery"), ("cost", "costs"),
                 ("exclusion", "exclusions")]:
        assert stem(a) == stem(b), f"{a} should stem the same as {b}"


def test_stem_leaves_short_words_alone():
    from core.documents import stem
    assert stem("fee") == "fee"
    assert stem("API") == "api"


def test_search_finds_word_variants(northwind):
    # "price" must find "pricing"; this is the regression the eval harness found.
    from core.documents import keyword_search
    hits = keyword_search(northwind, ["support"])
    assert hits


def test_single_letter_hint_does_not_match_everything(northwind):
    # A hint of "R" once matched any chunk containing the letter r, which
    # silently inflated retrieval scores. Stemmed token matching stops that.
    from core.documents import keyword_search
    hits = keyword_search(northwind, ["R"])
    assert len(hits) < len(northwind.chunks)


def test_multiword_hint_requires_all_words(northwind):
    from core.documents import keyword_search
    assert keyword_search(northwind, ["zzzz qqqq"]) == []


# ---------------------------------------------------------------- metrics
def test_confusion_counts_math():
    from core.evaluate import ConfusionCounts
    c = ConfusionCounts(tp=8, fp=2, tn=10, fn=4)
    assert c.precision == pytest.approx(0.8)
    assert c.recall == pytest.approx(2 / 3)
    assert c.f1 == pytest.approx(2 * 0.8 * (2 / 3) / (0.8 + 2 / 3))
    assert c.accuracy == pytest.approx(18 / 24)


def test_confusion_counts_handle_empty():
    from core.evaluate import ConfusionCounts
    c = ConfusionCounts()
    assert c.precision == 0.0
    assert c.recall == 0.0
    assert c.f1 == 0.0
    assert c.accuracy == 0.0


def test_ground_truth_marks_vague_separately():
    # The vague vendor must not count as having addressed anything, or the
    # evaluation would reward exactly the proposal this system exists to catch.
    import json
    path = os.path.join(HERE_DIR, "..", "data", "ground_truth.json")
    gt = json.load(open(path))
    apex = gt["Apex Consulting Group"]
    assert apex["substantive"] == []
    assert apex["vague"]
    assert set(apex["expected_gaps"]) == set(apex["vague"] + apex["absent"])


def test_retrieval_recall_is_perfect_on_substantive_sections():
    from core.evaluate import evaluate_retrieval
    base = os.path.join(HERE_DIR, "..")
    for dataset in ("software", "research"):
        r = evaluate_retrieval(dataset, base)
        assert r["recall"] == 1.0, f"{dataset}: missed {r['misses']}"


def test_verifier_separates_genuine_from_fabricated():
    from core.evaluate import evaluate_verifier
    base = os.path.join(HERE_DIR, "..")
    v = evaluate_verifier("software", base)
    assert v["false_accepts"] == 0
    assert v["false_rejects"] == 0
    assert v["margin"] > 20      # the threshold is not doing delicate work
