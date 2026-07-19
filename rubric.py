"""Rubric and data model for RFP evaluation.

The rubric is the contract for the whole system: it defines what is being
scored, how much each criterion is worth, and what each score level means.
Everything downstream refers back to it, so a score can always be traced to a
stated standard rather than to an evaluator's mood on the day.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Criterion:
    """One scored requirement from the RFP.

    Attributes:
        id: Short code, e.g. "TECH-1".
        name: Human-readable criterion name.
        category: Grouping used for section subtotals, e.g. "Technical".
        weight: Share of the total score, as a fraction. Weights across all
            criteria should sum to 1.0.
        question: The question an evaluator is actually answering.
        evidence_hints: Terms likely to appear near relevant evidence. Used to
            seed the agent's first search, not to constrain it.
    """

    id: str
    name: str
    category: str
    weight: float
    question: str
    evidence_hints: list[str] = field(default_factory=list)


# Score levels. Anchored descriptions matter more than the numbers: they are
# what stops one evaluator's 3 from being another's 4.
SCALE: dict[int, str] = {
    0: "Not addressed. No relevant content in the proposal.",
    1: "Mentioned only. Asserted without detail, method, or evidence.",
    2: "Partially addressed. Some detail, with material gaps.",
    3: "Adequately addressed. Clear approach with supporting detail.",
    4: "Strong. Specific, credible, with evidence of prior delivery.",
    5: "Exceptional. Fully specified, evidenced, and exceeds the requirement.",
}

MAX_SCORE = 5


@dataclass
class Citation:
    """A pointer to the text in a proposal that justifies a score.

    Attributes:
        quote: Text quoted from the proposal, as the model produced it.
        page: Page number the model attributed it to.
        verified: True once the quote has been located in the source document.
        verified_page: The page it was actually found on, which may differ from
            the page claimed.
        match_score: Similarity of the best match found, 0-100.
    """

    quote: str
    page: Optional[int] = None
    verified: bool = False
    verified_page: Optional[int] = None
    match_score: float = 0.0


@dataclass
class CriterionScore:
    """The agent's assessment of one vendor against one criterion.

    Attributes:
        criterion_id: Which criterion this scores.
        vendor: Vendor name.
        score: 0-5 per SCALE.
        rationale: Short justification in the agent's words.
        citations: Evidence supporting the score.
        confidence: The agent's own confidence, 0.0-1.0.
        attempts: How many search rounds it took to reach this.
        rejected_reasons: Verifier objections that forced a re-score. Kept for
            the audit trail, since how a score was reached matters as much as
            the score when a decision is challenged.
    """

    criterion_id: str
    vendor: str
    score: int
    rationale: str
    citations: list[Citation] = field(default_factory=list)
    confidence: float = 0.0
    attempts: int = 1
    rejected_reasons: list[str] = field(default_factory=list)

    @property
    def has_verified_evidence(self) -> bool:
        """True if at least one citation was found in the source document."""
        return any(c.verified for c in self.citations)

    @property
    def is_gap(self) -> bool:
        """True if the vendor did not meaningfully address this criterion."""
        return self.score <= 1


def default_rubric() -> list[Criterion]:
    """The worked-example rubric: rebuilding a data platform for a programme.

    Weights sum to 1.0. Modelled on a real software procurement, where the
    decisive criteria are usually not the flashy technical ones but delivery
    track record, data migration, and what happens after handover.
    """
    criteria = [
        Criterion(
            id="TECH-1",
            name="Technical architecture",
            category="Technical",
            weight=0.12,
            question=("Does the vendor describe a specific, appropriate system "
                      "architecture, including stack, hosting, and how "
                      "components fit together?"),
            evidence_hints=["architecture", "stack", "framework", "hosting",
                            "microservice", "database", "API"],
        ),
        Criterion(
            id="TECH-2",
            name="Data migration approach",
            category="Technical",
            weight=0.12,
            question=("Does the vendor set out how existing data will be "
                      "migrated, validated, and reconciled, including handling "
                      "of bad or incomplete records?"),
            evidence_hints=["migration", "legacy data", "reconcile",
                            "data cleansing", "cutover", "validation"],
        ),
        Criterion(
            id="TECH-3",
            name="Security and data protection",
            category="Technical",
            weight=0.10,
            question=("Does the vendor describe concrete security controls, "
                      "access management, encryption, and compliance with data "
                      "protection obligations?"),
            evidence_hints=["security", "encryption", "GDPR", "access control",
                            "penetration", "ISO 27001", "audit log"],
        ),
        Criterion(
            id="TECH-4",
            name="Integration and interoperability",
            category="Technical",
            weight=0.08,
            question=("Does the vendor explain how the system will integrate "
                      "with existing tools and export data to other systems?"),
            evidence_hints=["integration", "API", "webhook", "export",
                            "interoperability", "third party"],
        ),
        Criterion(
            id="DEL-1",
            name="Delivery methodology",
            category="Delivery",
            weight=0.10,
            question=("Does the vendor set out a credible delivery method with "
                      "phases, milestones, and defined acceptance criteria?"),
            evidence_hints=["agile", "sprint", "milestone", "phase",
                            "acceptance", "methodology", "waterfall"],
        ),
        Criterion(
            id="DEL-2",
            name="Team and capacity",
            category="Delivery",
            weight=0.10,
            question=("Does the vendor name the team, their roles, seniority, "
                      "and the time each will commit to this engagement?"),
            evidence_hints=["team", "developer", "CV", "resource", "allocation",
                            "full time", "lead"],
        ),
        Criterion(
            id="DEL-3",
            name="Relevant track record",
            category="Delivery",
            weight=0.12,
            question=("Does the vendor evidence comparable prior work, ideally "
                      "in the development, public health, or non-profit "
                      "sector, with verifiable references?"),
            evidence_hints=["case study", "reference", "previous", "client",
                            "delivered", "similar project", "portfolio"],
        ),
        Criterion(
            id="DEL-4",
            name="Risk management",
            category="Delivery",
            weight=0.06,
            question=("Does the vendor identify specific delivery risks and "
                      "give concrete mitigations, rather than generic "
                      "statements?"),
            evidence_hints=["risk", "mitigation", "contingency", "dependency",
                            "issue log"],
        ),
        Criterion(
            id="COM-1",
            name="Cost and value",
            category="Commercial",
            weight=0.10,
            question=("Is pricing broken down transparently by phase or "
                      "workstream, with assumptions and exclusions stated?"),
            evidence_hints=["cost", "price", "budget", "day rate", "fee",
                            "breakdown", "exclusions"],
        ),
        Criterion(
            id="COM-2",
            name="Support and maintenance",
            category="Commercial",
            weight=0.10,
            question=("Does the vendor specify post-launch support, response "
                      "times, warranty period, and ongoing costs?"),
            evidence_hints=["support", "maintenance", "SLA", "warranty",
                            "response time", "handover", "training"],
        ),
    ]

    total = sum(c.weight for c in criteria)
    if abs(total - 1.0) > 1e-9:
        raise ValueError(f"Rubric weights must sum to 1.0, got {total}.")
    return criteria


def weighted_total(scores: list[CriterionScore],
                   rubric: list[Criterion]) -> float:
    """Weighted score for one vendor, expressed as a percentage.

    Each criterion score is normalised to its share of the maximum, multiplied
    by the criterion weight, then summed. Criteria that were not scored simply
    do not contribute, so a partially evaluated vendor scores lower rather than
    silently benefiting from the omission.
    """
    by_id = {c.id: c for c in rubric}
    total = 0.0
    for s in scores:
        crit = by_id.get(s.criterion_id)
        if crit is None:
            continue
        total += (s.score / MAX_SCORE) * crit.weight
    return total * 100
