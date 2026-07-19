"""Deterministic citation verification.

This is the load-bearing part of the system. A language model asked to justify a
score will sometimes produce a quote that is plausible, relevant, and entirely
absent from the document. No amount of prompting reliably prevents it, and
asking a second model whether the quote is real just moves the problem.

So the check here is mechanical: take the quoted text, look for it in the source
document, and report what was actually found. There is no model in this file.

Why fuzzy matching rather than exact: PDF text extraction mangles hyphenation,
ligatures, and line breaks, and models legitimately normalise whitespace or trim
a trailing clause. Demanding an exact match would reject honest citations. The
threshold is therefore set high enough to catch fabrication but tolerant of
extraction noise, and the similarity score is always reported so a human can
judge borderline cases.
"""

from __future__ import annotations

from dataclasses import dataclass

from rapidfuzz import fuzz

from core.documents import Proposal, normalise
from core.rubric import Citation

# A quote scoring at or above this against some passage in the document is
# treated as genuinely present. Chosen so that light paraphrase and extraction
# noise pass, while invented sentences do not.
VERIFY_THRESHOLD = 88.0

# Quotes shorter than this are too generic to verify meaningfully: a five-word
# fragment will fuzzy-match something in any long document by chance.
MIN_QUOTE_CHARS = 25


@dataclass
class VerificationResult:
    """Outcome of checking one quote against a document."""

    verified: bool
    page: int | None
    score: float
    reason: str


def verify_quote(proposal: Proposal, quote: str) -> VerificationResult:
    """Check whether a quote appears in the proposal, and on which page.

    Returns the best match found anywhere in the document, along with the page
    it was found on. That page is authoritative: if the model claimed page 4 and
    the text is on page 7, the citation is still real but the page was wrong,
    and a reviewer needs to be told the right one.
    """
    q = normalise(quote)

    if len(q) < MIN_QUOTE_CHARS:
        return VerificationResult(
            False, None, 0.0,
            f"Quote too short to verify ({len(q)} chars, "
            f"minimum {MIN_QUOTE_CHARS}).")

    best_score, best_page = 0.0, None
    for page in proposal.pages:
        page_text = normalise(page.text)
        if not page_text:
            continue
        # partial_ratio finds the best matching window within the page, which is
        # what we want: the quote is a fragment of a much longer page.
        score = fuzz.partial_ratio(q, page_text)
        if score > best_score:
            best_score, best_page = score, page.number

    # A quote that straddles a page break exists in the document but in neither
    # page alone, so checking pages in isolation would wrongly reject it. Check
    # consecutive pairs too, attributing the match to the page it starts on.
    if best_score < VERIFY_THRESHOLD:
        for first, second in zip(proposal.pages, proposal.pages[1:]):
            joined = normalise(first.text + " " + second.text)
            if not joined:
                continue
            score = fuzz.partial_ratio(q, joined)
            if score > best_score:
                best_score, best_page = score, first.number

    if best_score >= VERIFY_THRESHOLD:
        return VerificationResult(
            True, best_page, best_score,
            f"Found on page {best_page} (similarity {best_score:.0f}).")

    return VerificationResult(
        False, None, best_score,
        f"Not found in the document. Closest passage scored "
        f"{best_score:.0f}, below the {VERIFY_THRESHOLD:.0f} threshold.")


def verify_citation(proposal: Proposal, citation: Citation) -> Citation:
    """Verify a citation in place and return it, annotated."""
    result = verify_quote(proposal, citation.quote)
    citation.verified = result.verified
    citation.verified_page = result.page
    citation.match_score = result.score
    return citation


def verify_all(proposal: Proposal,
               citations: list[Citation]) -> tuple[list[Citation], list[str]]:
    """Verify every citation, returning them plus any problems found.

    Problems are phrased as objections a reviewer would raise, because they are
    fed straight back to the scoring agent as the reason to try again.
    """
    problems: list[str] = []
    for cit in citations:
        verify_citation(proposal, cit)
        if not cit.verified:
            snippet = cit.quote[:70] + ("..." if len(cit.quote) > 70 else "")
            problems.append(
                f'Citation not found in the document: "{snippet}" '
                f"(best similarity {cit.match_score:.0f}).")
        elif cit.page is not None and cit.verified_page != cit.page:
            problems.append(
                f"Citation was attributed to page {cit.page} but appears on "
                f"page {cit.verified_page}.")
    return citations, problems


def fabrication_rate(citations: list[Citation]) -> float:
    """Share of citations that could not be found in their source, 0.0-1.0.

    This is the headline reliability metric for the system.
    """
    if not citations:
        return 0.0
    return sum(1 for c in citations if not c.verified) / len(citations)
