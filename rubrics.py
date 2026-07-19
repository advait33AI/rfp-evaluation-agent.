"""A library of rubric templates for different procurement types.

The evaluation engine does not care what is being bought: it scores whatever
criteria it is given. These templates exist so someone can start from a sensible
rubric for their sector rather than building one from nothing, and every one of
them can be edited or replaced.

Each template reflects how that sector's procurements actually get decided. In
software the deciding factor is usually migration and support rather than the
stack. In construction it is programme realism and safety record. In advisory
work it is the named team, because you are buying people. The weights encode
those judgments, and they are meant to be argued with.
"""

from __future__ import annotations

import pandas as pd

from core.rubric import Criterion

RUBRIC_COLUMNS = ["id", "name", "category", "weight", "question",
                  "evidence_hints"]


def _c(id_, name, category, weight, question, hints) -> Criterion:
    return Criterion(id=id_, name=name, category=category, weight=weight,
                     question=question, evidence_hints=hints)


# ---------------------------------------------------------------- software
SOFTWARE = [
    _c("TECH-1", "Technical architecture", "Technical", 0.12,
       "Does the vendor describe a specific, appropriate system architecture, "
       "including stack, hosting, and how components fit together?",
       ["architecture", "stack", "framework", "hosting", "database", "API"]),
    _c("TECH-2", "Data migration approach", "Technical", 0.12,
       "Does the vendor set out how existing data will be migrated, validated, "
       "and reconciled, including handling of bad or incomplete records?",
       ["migration", "legacy data", "reconcile", "cleansing", "cutover"]),
    _c("TECH-3", "Security and data protection", "Technical", 0.10,
       "Does the vendor describe concrete security controls, access "
       "management, encryption, and data protection compliance?",
       ["security", "encryption", "GDPR", "access control", "ISO 27001"]),
    _c("TECH-4", "Integration and interoperability", "Technical", 0.08,
       "Does the vendor explain how the system integrates with existing tools "
       "and exports data to other systems?",
       ["integration", "API", "webhook", "export", "interoperability"]),
    _c("DEL-1", "Delivery methodology", "Delivery", 0.10,
       "Does the vendor set out a credible delivery method with phases, "
       "milestones, and defined acceptance criteria?",
       ["agile", "sprint", "milestone", "phase", "acceptance", "methodology"]),
    _c("DEL-2", "Team and capacity", "Delivery", 0.10,
       "Does the vendor name the team, their roles, seniority, and the time "
       "each will commit?",
       ["team", "developer", "CV", "resource", "allocation", "full time"]),
    _c("DEL-3", "Relevant track record", "Delivery", 0.12,
       "Does the vendor evidence comparable prior work with verifiable "
       "references?",
       ["case study", "reference", "previous", "client", "similar project"]),
    _c("DEL-4", "Risk management", "Delivery", 0.06,
       "Does the vendor identify specific risks with concrete mitigations, "
       "rather than generic statements?",
       ["risk", "mitigation", "contingency", "dependency"]),
    _c("COM-1", "Cost and value", "Commercial", 0.10,
       "Is pricing broken down transparently by phase, with assumptions and "
       "exclusions stated?",
       ["cost", "price", "budget", "fee", "breakdown", "exclusions"]),
    _c("COM-2", "Support and maintenance", "Commercial", 0.10,
       "Does the vendor specify post-launch support, response times, warranty "
       "period, and ongoing costs?",
       ["support", "maintenance", "SLA", "warranty", "handover", "training"]),
]

# ------------------------------------------------------------ construction
CONSTRUCTION = [
    _c("TECH-1", "Technical method statement", "Technical", 0.14,
       "Does the bidder set out specific construction methods, sequencing, and "
       "temporary works appropriate to the site?",
       ["method statement", "sequencing", "temporary works", "formwork"]),
    _c("TECH-2", "Programme and schedule realism", "Technical", 0.14,
       "Is the programme detailed, resource-loaded, and realistic, with a "
       "critical path and float identified?",
       ["programme", "schedule", "critical path", "Gantt", "float"]),
    _c("TECH-3", "Quality assurance and materials", "Technical", 0.10,
       "Does the bidder specify quality control, testing regimes, and material "
       "sourcing and certification?",
       ["quality", "testing", "material", "certification", "inspection"]),
    _c("HSE-1", "Health and safety record", "HSE", 0.12,
       "Does the bidder evidence its safety record with incident statistics "
       "and a site-specific safety plan?",
       ["safety", "HSE", "incident", "accident", "LTIFR", "toolbox"]),
    _c("HSE-2", "Environmental and social safeguards", "HSE", 0.08,
       "Does the bidder address environmental management, waste, and community "
       "or resettlement impacts?",
       ["environmental", "waste", "community", "safeguard", "ESIA"]),
    _c("DEL-1", "Site team and supervision", "Delivery", 0.12,
       "Are the site manager, engineers, and supervisors named with relevant "
       "experience and time commitment?",
       ["site manager", "supervisor", "engineer", "CV", "site team"]),
    _c("DEL-2", "Plant, equipment and subcontractors", "Delivery", 0.08,
       "Does the bidder list plant and equipment it will deploy, and identify "
       "subcontractors and how they will be managed?",
       ["plant", "equipment", "machinery", "subcontractor", "supplier"]),
    _c("DEL-3", "Comparable project experience", "Delivery", 0.10,
       "Does the bidder evidence completed works of similar type, scale, and "
       "conditions, with client references?",
       ["completed", "similar", "reference", "certificate", "portfolio"]),
    _c("COM-1", "Priced bill of quantities", "Commercial", 0.12,
       "Is the bill of quantities fully priced, arithmetically sound, and free "
       "of unexplained provisional sums?",
       ["bill of quantities", "BOQ", "rates", "provisional sum", "priced"]),
]

# --------------------------------------------------------------- advisory
ADVISORY = [
    _c("APP-1", "Understanding of the assignment", "Approach", 0.14,
       "Does the proposal demonstrate real understanding of the problem, "
       "rather than restating the terms of reference?",
       ["understanding", "context", "problem", "challenge", "background"]),
    _c("APP-2", "Technical approach and methodology", "Approach", 0.16,
       "Is the methodology specific, appropriate, and clearly linked to the "
       "deliverables sought?",
       ["methodology", "approach", "framework", "analysis", "method"]),
    _c("APP-3", "Workplan and deliverables", "Approach", 0.10,
       "Are activities, timelines, and deliverables clearly defined and "
       "sequenced?",
       ["workplan", "timeline", "deliverable", "milestone", "activity"]),
    _c("TEAM-1", "Team leader credentials", "Team", 0.16,
       "Does the proposed team leader have directly relevant expertise and "
       "sufficient time allocated?",
       ["team leader", "lead consultant", "CV", "qualification", "expertise"]),
    _c("TEAM-2", "Team composition and skills mix", "Team", 0.12,
       "Does the wider team cover the required skills, including local and "
       "sectoral expertise?",
       ["team", "expert", "specialist", "skills", "local", "associate"]),
    _c("TEAM-3", "Availability and time inputs", "Team", 0.08,
       "Are person-days per team member stated and credible for the scope?",
       ["person days", "level of effort", "availability", "input", "allocation"]),
    _c("EXP-1", "Relevant firm experience", "Experience", 0.12,
       "Does the firm evidence comparable assignments in similar contexts, "
       "with references?",
       ["experience", "similar assignment", "reference", "client", "portfolio"]),
    _c("COM-1", "Budget and value for money", "Commercial", 0.12,
       "Is the budget broken down by activity and input, with clear "
       "assumptions and reimbursables?",
       ["budget", "fee", "cost", "rate", "reimbursable", "breakdown"]),
]

# ------------------------------------------------- research and evaluation
RESEARCH_ME = [
    _c("DES-1", "Evaluation or research design", "Design", 0.18,
       "Is the design methodologically sound and appropriate to the questions "
       "being asked, with the approach justified?",
       ["design", "methodology", "quasi-experimental", "mixed methods",
        "theory of change", "counterfactual"]),
    _c("DES-2", "Sampling and statistical power", "Design", 0.12,
       "Is the sampling strategy specified, with sample size justified and "
       "power or precision calculations shown?",
       ["sample", "sampling", "power calculation", "stratified", "cluster",
        "representative"]),
    _c("DES-3", "Data collection instruments and quality", "Design", 0.12,
       "Are instruments described, along with enumerator training, piloting, "
       "and data quality control procedures?",
       ["questionnaire", "instrument", "enumerator", "pilot", "back check",
        "data quality"]),
    _c("DES-4", "Analysis plan", "Design", 0.10,
       "Is there a pre-specified analysis plan naming the methods and software "
       "to be used?",
       ["analysis plan", "regression", "statistical", "Stata", "R", "SPSS"]),
    _c("ETH-1", "Ethics and safeguarding", "Ethics", 0.10,
       "Does the proposal address ethical approval, informed consent, data "
       "protection, and safeguarding of participants?",
       ["ethics", "IRB", "consent", "confidential", "safeguarding", "anonymis"]),
    _c("TEAM-1", "Team expertise", "Team", 0.14,
       "Does the team include the required methodological and sectoral "
       "expertise, with the lead evaluator named?",
       ["team", "evaluator", "statistician", "CV", "expertise", "principal"]),
    _c("TEAM-2", "Local presence and field capacity", "Team", 0.10,
       "Does the proposal evidence field capacity in the study geography, "
       "including language and logistics?",
       ["field", "local", "in-country", "language", "logistics", "partner"]),
    _c("COM-1", "Budget and value", "Commercial", 0.14,
       "Is the budget broken down by phase and cost category, with fieldwork "
       "costs itemised?",
       ["budget", "cost", "fieldwork", "per diem", "breakdown", "unit cost"]),
]

# ------------------------------------------------------ supply and goods
SUPPLY = [
    _c("SPEC-1", "Technical specification compliance", "Technical", 0.20,
       "Do the goods offered meet or exceed every technical specification, "
       "with deviations explicitly declared?",
       ["specification", "compliance", "deviation", "technical data",
        "datasheet"]),
    _c("SPEC-2", "Quality certification and standards", "Technical", 0.14,
       "Are the goods certified to the required standards, with test "
       "certificates or conformity documents provided?",
       ["certificate", "ISO", "standard", "conformity", "test report", "CE"]),
    _c("DEL-1", "Delivery schedule and lead times", "Delivery", 0.16,
       "Are lead times and the delivery schedule stated, credible, and "
       "compatible with the required dates?",
       ["lead time", "delivery", "schedule", "shipment", "incoterm"]),
    _c("DEL-2", "Supply chain and manufacturing capacity", "Delivery", 0.12,
       "Does the supplier evidence manufacturing capacity, sourcing, and "
       "resilience to disruption?",
       ["manufacturing", "capacity", "factory", "supply chain", "sourcing"]),
    _c("DEL-3", "Packaging, logistics and cold chain", "Delivery", 0.08,
       "Are packaging, labelling, and any temperature or handling requirements "
       "addressed?",
       ["packaging", "labelling", "cold chain", "temperature", "handling"]),
    _c("SUP-1", "Warranty and after-sales support", "Support", 0.12,
       "Are warranty terms, spare parts availability, and servicing "
       "arrangements specified?",
       ["warranty", "spare parts", "after sales", "servicing", "maintenance"]),
    _c("COM-1", "Price and payment terms", "Commercial", 0.18,
       "Is pricing itemised per unit with taxes, duties, freight, and payment "
       "terms clearly stated?",
       ["price", "unit price", "freight", "duty", "payment terms", "currency"]),
]

# ----------------------------------------------------------- training
TRAINING = [
    _c("CUR-1", "Curriculum and content design", "Curriculum", 0.20,
       "Is the curriculum specific, mapped to the stated learning objectives, "
       "and appropriate to the audience?",
       ["curriculum", "module", "learning objective", "syllabus", "content"]),
    _c("CUR-2", "Delivery method and materials", "Curriculum", 0.14,
       "Are delivery modes, session formats, and participant materials "
       "described?",
       ["delivery", "workshop", "e-learning", "materials", "handbook",
        "facilitation"]),
    _c("CUR-3", "Assessment and certification", "Curriculum", 0.10,
       "Is participant assessment described, along with any certification "
       "offered?",
       ["assessment", "test", "certification", "accreditation", "evaluation"]),
    _c("TEAM-1", "Trainer credentials", "Team", 0.18,
       "Are trainers named with relevant subject expertise and adult training "
       "experience?",
       ["trainer", "facilitator", "CV", "qualification", "experience"]),
    _c("REACH-1", "Reach, language and accessibility", "Reach", 0.12,
       "Does the proposal address languages, locations, and accessibility for "
       "the intended participants?",
       ["language", "location", "accessibility", "venue", "translation"]),
    _c("IMP-1", "Measuring learning outcomes", "Impact", 0.14,
       "Is there a plan to measure learning outcomes and post-training "
       "application, beyond satisfaction scores?",
       ["outcome", "pre test", "post test", "follow up", "impact", "Kirkpatrick"]),
    _c("COM-1", "Cost per participant and budget", "Commercial", 0.12,
       "Is the budget broken down, including cost per participant and what is "
       "excluded?",
       ["budget", "cost per participant", "fee", "venue cost", "exclusions"]),
]

TEMPLATES: dict[str, list[Criterion]] = {
    "Software / digital platform": SOFTWARE,
    "Construction / civil works": CONSTRUCTION,
    "Consulting / advisory services": ADVISORY,
    "Research / evaluation (M&E)": RESEARCH_ME,
    "Supply of goods / equipment": SUPPLY,
    "Training / capacity building": TRAINING,
}


def template_names() -> list[str]:
    return list(TEMPLATES)


def get_template(name: str) -> list[Criterion]:
    """Return a copy of a template so edits never mutate the library."""
    return [Criterion(c.id, c.name, c.category, c.weight, c.question,
                      list(c.evidence_hints)) for c in TEMPLATES[name]]


def rubric_to_dataframe(rubric: list[Criterion]) -> pd.DataFrame:
    """Flatten a rubric for display and editing."""
    return pd.DataFrame([{
        "id": c.id,
        "name": c.name,
        "category": c.category,
        "weight": c.weight,
        "question": c.question,
        "evidence_hints": ", ".join(c.evidence_hints),
    } for c in rubric], columns=RUBRIC_COLUMNS)


def dataframe_to_rubric(df: pd.DataFrame) -> tuple[list[Criterion], list[str]]:
    """Build a rubric from an edited table.

    Returns the rubric plus any problems. Rows are skipped rather than raising,
    so one bad row does not blank the screen, and weights are reported rather
    than silently normalised: if they do not sum to 1.0 the user needs to know,
    because it changes every score.
    """
    criteria, problems, seen = [], [], set()

    for i, row in df.iterrows():
        cid = str(row.get("id") or "").strip()
        if not cid:
            continue
        if cid in seen:
            problems.append(f"Row {i + 1}: duplicate id {cid}, skipped.")
            continue
        seen.add(cid)

        try:
            weight = float(row.get("weight") or 0)
        except (TypeError, ValueError):
            problems.append(f"Row {i + 1} ({cid}): weight is not a number.")
            continue
        if weight < 0:
            problems.append(f"Row {i + 1} ({cid}): weight cannot be negative.")
            continue

        hints_raw = str(row.get("evidence_hints") or "")
        hints = [h.strip() for h in hints_raw.split(",") if h.strip()]

        question = str(row.get("question") or "").strip()
        if not question:
            problems.append(
                f"{cid}: no question set. The agent needs one to know what it "
                f"is looking for.")

        criteria.append(Criterion(
            id=cid,
            name=str(row.get("name") or cid).strip(),
            category=str(row.get("category") or "General").strip(),
            weight=weight,
            question=question,
            evidence_hints=hints,
        ))

    total = sum(c.weight for c in criteria)
    if criteria and abs(total - 1.0) > 0.005:
        problems.append(
            f"Weights sum to {total:.3f}, not 1.0. Scores will still compute "
            f"but will not be comparable to a rubric that sums correctly.")

    return criteria, problems


def blank_rubric_dataframe() -> pd.DataFrame:
    """A starter row for building a rubric from scratch."""
    return pd.DataFrame([{
        "id": "C-1",
        "name": "",
        "category": "General",
        "weight": 1.0,
        "question": "",
        "evidence_hints": "",
    }], columns=RUBRIC_COLUMNS)
