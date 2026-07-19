"""Proposal parsing, with page anchors preserved.

Page numbers are kept alongside every piece of text because a citation without
a page is not auditable: a reviewer must be able to open the proposal and find
the sentence. This module is deliberately free of any language model.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber


@dataclass
class Page:
    """One page of a proposal."""

    number: int          # 1-indexed, as a human would cite it
    text: str


@dataclass
class Chunk:
    """A passage of text with the page it came from.

    Chunks are what the agent searches over. Keeping them modest in size means
    a retrieved chunk is small enough to quote from precisely.
    """

    id: str
    page: int
    text: str


@dataclass
class Proposal:
    """A parsed vendor proposal."""

    vendor: str
    path: str
    pages: list[Page] = field(default_factory=list)
    chunks: list[Chunk] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n".join(p.text for p in self.pages)

    @property
    def page_count(self) -> int:
        return len(self.pages)


def normalise(text: str) -> str:
    """Collapse whitespace and standardise quotes for reliable matching.

    PDF extraction introduces line breaks mid-sentence and converts quotes to
    various Unicode forms. Without this, a citation that is character-perfect to
    a human reader fails an exact string match.
    """
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = text.replace("\u2013", "-").replace("\u2014", "-")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def chunk_pages(pages: list[Page], target_chars: int = 900,
                overlap_chars: int = 150) -> list[Chunk]:
    """Split pages into overlapping chunks, never crossing a page boundary.

    Chunks stay within one page so every chunk has an unambiguous page number.
    The overlap stops a relevant sentence being split across two chunks in a way
    that leaves neither making sense on its own.
    """
    chunks: list[Chunk] = []
    for page in pages:
        text = normalise(page.text)
        if not text:
            continue

        if len(text) <= target_chars:
            chunks.append(Chunk(f"p{page.number}c0", page.number, text))
            continue

        # Split on sentence boundaries so chunks do not begin mid-clause.
        sentences = re.split(r"(?<=[.!?])\s+", text)
        current, idx = "", 0
        for sent in sentences:
            if current and len(current) + len(sent) + 1 > target_chars:
                chunks.append(Chunk(f"p{page.number}c{idx}", page.number,
                                    current.strip()))
                idx += 1
                # Carry the tail forward as overlap.
                current = current[-overlap_chars:] + " " + sent
            else:
                current = f"{current} {sent}".strip()
        if current.strip():
            chunks.append(Chunk(f"p{page.number}c{idx}", page.number,
                                current.strip()))
    return chunks


def load_proposal(path: str | Path, vendor: str | None = None) -> Proposal:
    """Parse a proposal PDF into pages and chunks."""
    path = Path(path)
    if vendor is None:
        vendor = path.stem.replace("_", " ")

    pages: list[Page] = []
    with pdfplumber.open(path) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            pages.append(Page(number=i, text=page.extract_text() or ""))

    prop = Proposal(vendor=vendor, path=str(path), pages=pages)
    prop.chunks = chunk_pages(pages)
    return prop


def stem(word: str) -> str:
    """Reduce a word to a rough stem so variants match each other.

    Deliberately light. The failure this fixes is real and was found by the
    evaluation harness: a hint of "price" did not match a proposal saying
    "pricing", because plain substring matching fails on it. The same problem
    hits "migration" against "migrate" and "delivery" against "deliver", which
    across a rubric of ten criteria is a lot of missed evidence.

    Not a full Porter stemmer. Over-stemming would create false matches, and in
    this system a false match is worse than a miss: it feeds the model an
    irrelevant passage and invites a score with no real support.
    """
    w = word.lower()
    if len(w) <= 3:
        return w
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith("sses"):
        return w[:-2]
    if w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        w = w[:-1]
    if w.endswith("ing") and len(w) > 5:
        return w[:-3]
    if w.endswith("ed") and len(w) > 4:
        return w[:-2]
    if w.endswith("ion") and len(w) > 5:
        return w[:-3]
    if w.endswith("ment") and len(w) > 6:
        return w[:-4]
    if w.endswith("e") and len(w) > 4:
        return w[:-1]
    if w.endswith("y") and len(w) > 4:
        return w[:-1]
    return w


_WORD = re.compile(r"[a-z0-9]+")


def stem_tokens(text: str) -> list[str]:
    """Tokenise and stem a passage."""
    return [stem(w) for w in _WORD.findall(text.lower())]


def keyword_search(proposal: Proposal, terms: list[str],
                   limit: int = 6) -> list[Chunk]:
    """Return the chunks best matching the given terms.

    Matching is on word stems rather than raw substrings, so a hint of "price"
    finds "pricing". Multi-word hints such as "data migration" or "ISO 27001"
    require every stemmed word to be present in the chunk.

    Scoring favours passages that cover more distinct terms over passages that
    repeat one term, because a section addressing a criterion tends to use
    several of its words rather than hammering one.
    """
    cleaned = [t.strip().lower() for t in terms if t and t.strip()]
    if not cleaned:
        return []

    # Pre-stem each term into its component words.
    stemmed_terms = [[stem(w) for w in _WORD.findall(t)] for t in cleaned]
    stemmed_terms = [t for t in stemmed_terms if t]
    if not stemmed_terms:
        return []

    scored: list[tuple[float, Chunk]] = []
    for chunk in proposal.chunks:
        tokens = stem_tokens(chunk.text)
        counts: dict[str, int] = {}
        for tok in tokens:
            counts[tok] = counts.get(tok, 0) + 1

        hits = 0
        distinct = 0
        for words in stemmed_terms:
            if len(words) == 1:
                n = counts.get(words[0], 0)
            else:
                # Every word of a multi-word hint must be present.
                n = min(counts.get(w, 0) for w in words)
            if n:
                hits += n
                distinct += 1

        if hits:
            score = distinct * 10 + hits
            scored.append((score, chunk))

    scored.sort(key=lambda x: (-x[0], x[1].page))
    return [c for _, c in scored[:limit]]
