"""A second domain of synthetic proposals: research and evaluation services.

The first set (software) and this one exist to show the engine is not tuned to
one kind of tender. Same evaluation machinery, entirely different rubric,
vocabulary, and failure modes.

The traps here are domain-specific and realistic: a firm that proposes a
rigorous-sounding design with no power calculation, and one that is strong on
methods but silent on ethics, which in research procurement is disqualifying
rather than merely weak.
"""

from __future__ import annotations

import json
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate

from core.generate import _story_for

VENDORS: dict[str, dict] = {
    "Kestrel Research Partners": {
        "tagline": "Impact evaluation firm, 60 staff, Nairobi and London",
        "profile": "methodologically strong, thin on field capacity",
        "sections": {
            "DES-1": [
                "Evaluation design",
                "We propose a difference-in-differences design with propensity "
                "score matching to construct a comparison group from "
                "non-programme districts. This addresses the absence of "
                "randomisation at assignment while controlling for time-"
                "invariant district characteristics. We will construct a theory "
                "of change with the client during inception and specify "
                "intermediate outcomes against each causal step, so that a null "
                "result on the final outcome can still be interpreted.",
            ],
            "DES-2": [
                "Sampling and power",
                "We propose a two-stage cluster sample of 48 clusters with 30 "
                "households per cluster, giving 1,440 households per arm. "
                "Assuming an intra-cluster correlation of 0.05 and baseline "
                "prevalence of 32 percent, this yields 80 percent power to "
                "detect a 6 percentage point difference at the 5 percent "
                "significance level. Power calculations were run in Stata "
                "using the clustersampsi command and the full code is "
                "available on request.",
            ],
            "DES-3": [
                "Instruments and data quality",
                "Questionnaires will be adapted from the DHS and MICS "
                "instruments to preserve comparability. All instruments will be "
                "piloted with 40 households and revised before full deployment. "
                "Data is collected on tablets using SurveyCTO with in-form "
                "consistency constraints. We back-check 10 percent of all "
                "interviews within 72 hours and reconcile discrepancies with "
                "the enumerator before payment is released.",
            ],
            "DES-4": [
                "Analysis plan",
                "A pre-analysis plan will be registered before data collection "
                "begins, specifying primary and secondary outcomes, subgroup "
                "analyses, and the treatment of multiple hypothesis testing "
                "using the Benjamini-Hochberg procedure. Analysis is conducted "
                "in Stata 18 and R, with all code version controlled and "
                "delivered to the client at close.",
            ],
            "ETH-1": [
                "Ethics and safeguarding",
                "The protocol will be submitted to a national ethics review "
                "board and to our internal review committee before any "
                "fieldwork. Written informed consent is obtained from every "
                "respondent, with separate assent procedures for respondents "
                "under 18. All enumerators complete safeguarding training and "
                "sign a code of conduct. Personal identifiers are stored "
                "separately from response data and destroyed after analysis.",
            ],
            "TEAM-1": [
                "Team",
                "The evaluation is led by a Principal Investigator holding a "
                "doctorate in development economics with fourteen years of "
                "impact evaluation experience, allocated 40 person-days. She is "
                "supported by a senior statistician at 30 person-days and a "
                "qualitative lead at 25 person-days. Full CVs are in Annex A.",
            ],
            "TEAM-2": "absent",
            "COM-1": [
                "Budget",
                "The total budget is USD 284,000: design and inception USD "
                "38,000, fieldwork USD 146,000, analysis USD 62,000, and "
                "reporting and dissemination USD 38,000. Fieldwork costs assume "
                "1,440 completed interviews per round at a unit cost of USD 34, "
                "inclusive of enumerator fees, per diems, and transport. "
                "Excluded are ethics board fees and any translation beyond the "
                "two languages named.",
            ],
        },
    },
    "Sahel Data Collective": {
        "tagline": "Field research organisation, 200 enumerators, Bamako",
        "profile": "excellent field capacity, weak analytical rigour",
        "sections": {
            "DES-1": [
                "Our approach",
                "We propose a mixed methods evaluation combining a household "
                "survey with focus group discussions and key informant "
                "interviews. The quantitative component measures changes in the "
                "outcome indicators specified in the terms of reference, and "
                "the qualitative component explores how beneficiaries "
                "experienced the programme. Findings will be triangulated "
                "across both strands.",
            ],
            "DES-2": "absent",
            "DES-3": [
                "Data collection",
                "We will deploy 45 trained enumerators across the study "
                "districts, supervised by nine field supervisors and three "
                "regional coordinators. Enumerators receive six days of "
                "training including two days of field practice. All interviews "
                "are GPS stamped and audio audited on a sample basis. Our "
                "field team has conducted over 90,000 household interviews "
                "across the Sahel in the past five years.",
            ],
            "DES-4": "absent",
            "ETH-1": [
                "Ethical considerations",
                "Informed consent is obtained from all participants before any "
                "interview begins, and participants may withdraw at any point. "
                "Data is transmitted over encrypted connections and stored on "
                "servers with restricted access. Enumerators are trained in "
                "respectful interviewing and referral procedures where a "
                "protection concern arises.",
            ],
            "TEAM-1": [
                "Study team",
                "The study is managed by our Director of Research, who holds a "
                "master's degree in public health and has managed 30 "
                "large-scale surveys. Day to day coordination is handled by a "
                "Field Manager with eight years of experience in the study "
                "geography.",
            ],
            "TEAM-2": [
                "Field presence",
                "Sahel Data Collective maintains permanent offices in three of "
                "the four study regions, with 200 enumerators on our roster, "
                "all recruited locally and fluent in the local languages "
                "including Bambara, Fulfulde, and Songhai. We own 14 vehicles "
                "and maintain relationships with district authorities that "
                "typically reduce access negotiation from weeks to days.",
            ],
            "COM-1": [
                "Costs",
                "Our total price is USD 198,000. This covers all fieldwork, "
                "training, transport, and reporting. A detailed cost breakdown "
                "by line item is provided in the financial proposal submitted "
                "separately, including a unit cost of USD 26 per completed "
                "household interview.",
            ],
        },
    },
    "Continental Insight Advisors": {
        "tagline": "Global consultancy, evaluation practice, 800 staff",
        "profile": "impressive-sounding, methodologically hollow",
        "all_vague": True,
        "sections": {
            "DES-1": [
                "Evaluation methodology",
                "Continental Insight brings a rigorous, best-in-class "
                "evaluation methodology refined across hundreds of engagements "
                "worldwide. Our approach is participatory, utilisation-focused, "
                "and grounded in international best practice, drawing on the "
                "OECD DAC criteria and our proprietary evaluation framework. We "
                "will deliver robust, credible findings that stand up to the "
                "highest scrutiny.",
            ],
            "DES-2": "absent",
            "DES-3": [
                "Data collection approach",
                "We will deploy state-of-the-art digital data collection "
                "supported by our global operations centre. Our quality "
                "assurance processes are second to none and ensure the "
                "integrity of every data point collected. Continental Insight "
                "has invested significantly in data quality technology and our "
                "clients consistently report high confidence in our findings.",
            ],
            "DES-4": [
                "Analysis",
                "Our analysts are among the most experienced in the sector and "
                "will apply advanced analytical techniques appropriate to the "
                "data. We will interrogate the findings from multiple angles to "
                "surface insights that matter to decision makers, presented in "
                "a way that drives action rather than sitting on a shelf.",
            ],
            "ETH-1": "absent",
            "TEAM-1": [
                "Our team",
                "Continental Insight will mobilise a senior team drawn from our "
                "global evaluation practice. Our people are recognised thought "
                "leaders who bring deep expertise and a track record of "
                "delivering for the most demanding clients in the development "
                "sector.",
            ],
            "TEAM-2": [
                "Global reach",
                "With offices in more than thirty countries, Continental "
                "Insight can mobilise anywhere at short notice. Our global "
                "footprint means we bring both international best practice and "
                "local understanding to every assignment.",
            ],
            "COM-1": [
                "Fees",
                "Continental Insight offers competitive pricing that reflects "
                "the seniority and quality of the team deployed. We would be "
                "pleased to discuss our commercial proposal in detail at the "
                "appropriate stage of the process.",
            ],
        },
    },
}


def generate_research_proposals(out_dir: str | Path = "data/proposals_research"
                                ) -> dict:
    """Write the research and evaluation proposals, returning ground truth."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()

    ground_truth = {}
    for vendor, spec in VENDORS.items():
        path = out / (vendor.lower().replace(" ", "_") + ".pdf")
        doc = SimpleDocTemplate(
            str(path), pagesize=A4,
            leftMargin=2.2 * cm, rightMargin=2.2 * cm,
            topMargin=2.2 * cm, bottomMargin=2.2 * cm,
            title=f"{vendor} proposal", author=vendor)
        story, truth = _story_for(vendor, spec, styles)
        doc.build(story)
        truth["file"] = str(path)
        ground_truth[vendor] = truth

    (out.parent / "ground_truth_research.json").write_text(
        json.dumps(ground_truth, indent=2))
    return ground_truth


if __name__ == "__main__":
    gt = generate_research_proposals()
    for vendor, truth in gt.items():
        print(f"{vendor}: {len(truth['addressed'])} addressed, "
              f"{len(truth['absent'])} absent {truth['absent']}")
