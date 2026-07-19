"""Generate synthetic vendor proposals with known, planted characteristics.

Real proposals are confidential, so the demo and the evaluation both run on
generated documents. This is not a limitation dressed up as a feature: because
these documents are constructed, we know exactly what is and is not in them,
which is what makes an accuracy measurement possible at all. A vendor that never
mentions data migration is a fact, not a judgment, so the agent's answer can be
marked right or wrong.

Each vendor is written with a deliberate profile: strong in some areas, silent
in others, and in one case confidently vague, which is the failure mode that
most often fools human evaluators too.
"""

from __future__ import annotations

import json
from pathlib import Path

from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (PageBreak, Paragraph, SimpleDocTemplate,
                                Spacer)

# Criterion ids that each block of content is intended to satisfy. "absent"
# means the vendor deliberately says nothing on that criterion.
VENDORS: dict[str, dict] = {
    "Northwind Systems": {
        "tagline": "Enterprise delivery partner, 140 staff, Dhaka and London",
        "profile": "strong technical, weak commercial transparency",
        "sections": {
            "TECH-1": [
                "Proposed technical architecture",
                "We propose a three-tier architecture separating the presentation "
                "layer, application services, and the data store. The application "
                "layer is built in Django 5.0 running on Python 3.12, served "
                "behind an Nginx reverse proxy. PostgreSQL 16 is the primary "
                "relational store, with Redis used for session state and task "
                "queuing via Celery. The entire stack is containerised with "
                "Docker and orchestrated using Kubernetes on AWS EKS in the "
                "eu-west-1 region. Each service exposes health endpoints "
                "consumed by the cluster's readiness probes, and horizontal pod "
                "autoscaling is configured against CPU and request-latency "
                "thresholds.",
            ],
            "TECH-2": [
                "Data migration approach",
                "Migration proceeds in four stages: profiling, mapping, dry-run "
                "load, and cutover. During profiling we run automated quality "
                "checks across all legacy tables to quantify null rates, "
                "duplicate keys, and referential breaks, producing a data "
                "quality report before any mapping work begins. Records failing "
                "validation are routed to a quarantine table with the specific "
                "rule that rejected them, rather than being silently dropped. "
                "We run a minimum of three full dry-run migrations into a "
                "staging environment, reconciling row counts and control totals "
                "against source systems after each. Final cutover is executed "
                "over a weekend window with a documented rollback procedure "
                "tested in advance.",
            ],
            "TECH-3": [
                "Security and data protection",
                "All data is encrypted in transit using TLS 1.3 and at rest "
                "using AES-256 via AWS KMS with customer-managed keys. Access "
                "follows role-based access control with least-privilege "
                "defaults, and all administrative access requires multi-factor "
                "authentication. We maintain immutable audit logs of every read "
                "and write to personally identifiable fields, retained for seven "
                "years. Northwind Systems holds ISO 27001 certification, renewed "
                "in March 2024, and we commission an independent penetration "
                "test before each major release.",
            ],
            "TECH-4": [
                "Integration and interoperability",
                "The platform exposes a versioned REST API documented with "
                "OpenAPI 3.1, alongside webhook subscriptions for event-driven "
                "integration with downstream systems. Bulk export is available "
                "in CSV, XLSX, and Parquet formats, and we provide a scheduled "
                "export service that can push to an SFTP endpoint or S3 bucket "
                "on a configurable cadence.",
            ],
            "DEL-1": [
                "Delivery methodology",
                "We deliver in two-week sprints using Scrum, with a sprint "
                "review and demonstration at the close of each. The engagement "
                "is structured into four phases: discovery, build, migration, "
                "and stabilisation, each with written acceptance criteria agreed "
                "before the phase begins. No phase is considered complete until "
                "the client signs off against those criteria.",
            ],
            "DEL-2": [
                "Proposed team",
                "The engagement is led by a Delivery Manager at 50 percent "
                "allocation, supported by a Technical Architect at 40 percent, "
                "three full-stack engineers at 100 percent each, a data engineer "
                "at 80 percent, and a QA engineer at 60 percent. Named CVs for "
                "each individual are provided in Annex B. We commit to no "
                "substitution of named staff without written client approval.",
            ],
            "DEL-3": [
                "Relevant experience",
                "Northwind Systems has delivered comparable platforms for three "
                "international development organisations. For a nutrition "
                "programme operating across six countries in West Africa, we "
                "rebuilt a field data collection and analysis platform serving "
                "400 enumerators, delivered in nine months. References for all "
                "three engagements are available on request and contact details "
                "are provided in Annex C.",
            ],
            "DEL-4": [
                "Risk management",
                "The principal delivery risk is incomplete legacy data "
                "documentation, which we mitigate by front-loading a two-week "
                "data discovery sprint before committing to the migration "
                "timeline. A second risk is client-side availability for "
                "acceptance testing, mitigated by agreeing a named acceptance "
                "lead and a fixed testing calendar at project inception.",
            ],
            "COM-1": "absent",
            "COM-2": [
                "Support and maintenance",
                "A twelve-month warranty period follows go-live, covering defect "
                "correction at no additional charge. Ongoing support is offered "
                "under a service level agreement with a four-hour response time "
                "for critical incidents and next-business-day response for "
                "standard requests.",
            ],
        },
    },
    "Meridian Digital": {
        "tagline": "Boutique consultancy, 22 staff, Nairobi",
        "profile": "strong sector fit and commercials, thin on security",
        "sections": {
            "TECH-1": [
                "System architecture",
                "We propose a modular monolith built with Laravel 11 and MySQL "
                "8, deployed on DigitalOcean droplets with managed database "
                "hosting. We favour a monolith over microservices at this scale "
                "because the operational overhead of distributed services is not "
                "justified by the transaction volumes described in the RFP. The "
                "application is structured into bounded modules that can be "
                "extracted into services later if volumes grow.",
            ],
            "TECH-2": [
                "Migrating existing data",
                "Our migration approach begins with a full extract of the "
                "existing system into a staging schema, followed by field-level "
                "mapping documented in a migration specification signed off by "
                "the client. We reconcile record counts and financial totals "
                "after each load and produce an exception report listing every "
                "record that could not be mapped, with the reason.",
            ],
            "TECH-3": "absent",
            "TECH-4": [
                "Integration",
                "A REST API is provided for integration with existing tools, and "
                "data can be exported to Excel and CSV on demand from any list "
                "view in the application.",
            ],
            "DEL-1": [
                "How we deliver",
                "We work in three-week iterations with a working demonstration "
                "at the end of each. Delivery is organised into inception, "
                "three build iterations, migration, and a stabilisation period. "
                "Acceptance criteria are defined per iteration and captured in "
                "the project management tool the client can access at any time.",
            ],
            "DEL-2": [
                "Our team",
                "The project is staffed by a Technical Lead at 60 percent, two "
                "developers at 100 percent, and a part-time QA analyst at 40 "
                "percent. Given our size, the Managing Director is personally "
                "involved in every engagement at approximately 15 percent "
                "allocation and acts as escalation point.",
            ],
            "DEL-3": [
                "Sector experience",
                "Meridian Digital works predominantly with public health and "
                "nutrition programmes across East and Southern Africa. We built "
                "and continue to maintain the fortification compliance "
                "monitoring system used by a national food safety regulator, "
                "covering 1,200 registered producers. We have delivered eleven "
                "engagements for development-sector clients in the past four "
                "years, and can provide references for all of them.",
            ],
            "DEL-4": [
                "Risks and mitigations",
                "We identify three risks. First, dependency on client subject "
                "matter experts during discovery, mitigated by scheduling all "
                "workshops in the first three weeks. Second, connectivity "
                "constraints for field users, mitigated by an offline-capable "
                "data entry mode that syncs when a connection is available. "
                "Third, scope expansion during build, managed through a formal "
                "change control process with cost and schedule impact stated "
                "before any change is accepted.",
            ],
            "COM-1": [
                "Commercial proposal",
                "Our total fixed price is USD 218,400, broken down as follows: "
                "inception and discovery USD 28,000; build iterations USD "
                "124,400; data migration USD 34,000; stabilisation and handover "
                "USD 32,000. This assumes the client provides existing system "
                "documentation and database access within two weeks of contract "
                "signature. Excluded from this price are third-party licence "
                "fees, hosting costs, and any translation of the user interface "
                "into languages beyond English and French.",
            ],
            "COM-2": [
                "Support after launch",
                "A six-month warranty covers defect correction following "
                "go-live. Thereafter we offer an annual support retainer at USD "
                "2,800 per month covering maintenance, security patching, and up "
                "to sixteen hours of enhancement work per month. Response times "
                "are four business hours for critical issues. Two days of "
                "administrator training and a written handover pack are included "
                "in the project price.",
            ],
        },
    },
    "Apex Consulting Group": {
        "tagline": "Global systems integrator, 3,000 staff, offices worldwide",
        "profile": "confidently vague, the classic evaluator trap",
        "all_vague": True,
        "sections": {
            "TECH-1": [
                "Our technical approach",
                "Apex brings world-class engineering capability to every "
                "engagement. We will deploy a modern, scalable, cloud-native "
                "architecture using industry-leading technologies and best "
                "practices refined across thousands of successful "
                "implementations. Our solution will be robust, secure, and "
                "future-proof, leveraging our global centres of excellence to "
                "ensure the highest standards of technical delivery.",
            ],
            "TECH-2": "absent",
            "TECH-3": [
                "Security",
                "Security is embedded in everything we do. Apex maintains the "
                "highest standards of information security across our global "
                "operations and applies enterprise-grade protection to all "
                "client engagements. Our clients trust us with their most "
                "sensitive data and we have never compromised that trust.",
            ],
            "TECH-4": "absent",
            "DEL-1": [
                "Delivery approach",
                "Apex employs a proven agile delivery methodology honed over two "
                "decades of enterprise transformation. Our approach is iterative, "
                "collaborative, and outcome-focused, ensuring alignment with "
                "client objectives at every stage. We bring a relentless focus "
                "on quality and a culture of continuous improvement.",
            ],
            "DEL-2": [
                "Our people",
                "Apex will assemble a high-performing team drawn from our global "
                "talent pool of over 3,000 professionals. Our consultants are "
                "among the most experienced in the industry, and we will ensure "
                "the right capabilities are deployed at the right time to meet "
                "project needs.",
            ],
            "DEL-3": [
                "Our credentials",
                "Apex Consulting Group is a recognised leader in digital "
                "transformation, serving clients across more than forty "
                "countries. We have been named a leader in multiple analyst "
                "reports and have delivered transformational outcomes for some "
                "of the world's most demanding organisations across financial "
                "services, telecommunications, and the public sector.",
            ],
            "DEL-4": "absent",
            "COM-1": [
                "Investment",
                "Apex offers competitive, value-based pricing tailored to the "
                "outcomes the client seeks to achieve. We would welcome the "
                "opportunity to discuss commercial arrangements in detail "
                "following shortlisting, and are confident our proposal "
                "represents excellent value.",
            ],
            "COM-2": [
                "Ongoing partnership",
                "Apex views every engagement as the beginning of a long-term "
                "partnership. Our global support organisation operates around "
                "the clock and stands ready to support the client's needs well "
                "beyond initial deployment.",
            ],
        },
    },
    "Tamarind Tech": {
        "tagline": "Software studio, 45 staff, Dhaka",
        "profile": "solid all-round, weak track record and risk sections",
        "sections": {
            "TECH-1": [
                "Architecture overview",
                "The proposed system is a Node.js application using the NestJS "
                "framework with a PostgreSQL 15 database, deployed as containers "
                "on Azure Container Apps. The frontend is a React single-page "
                "application served from Azure Static Web Apps. Background "
                "processing is handled by a queue worker consuming from Azure "
                "Service Bus. We have selected managed services throughout to "
                "minimise the operational burden on the client's team after "
                "handover.",
            ],
            "TECH-2": [
                "Data migration",
                "Migration is handled by a purpose-built extract-transform-load "
                "pipeline written in Python. We begin with a profiling pass that "
                "reports completeness and consistency for every source field. "
                "Transformation rules are held in version-controlled "
                "configuration rather than code, so the client can review each "
                "mapping decision. We perform two rehearsal migrations and "
                "produce a reconciliation report comparing source and target "
                "record counts, checksums, and key aggregate values.",
            ],
            "TECH-3": [
                "Security measures",
                "Data is encrypted at rest using Azure Storage Service "
                "Encryption and in transit over TLS 1.2 or higher. "
                "Authentication uses Azure Active Directory B2C with support for "
                "multi-factor authentication. Role-based permissions are "
                "enforced at the API layer and audited. We conduct dependency "
                "vulnerability scanning on every build and remediate critical "
                "findings before release.",
            ],
            "TECH-4": [
                "Integration capability",
                "A documented REST API with token-based authentication supports "
                "integration with external systems. We provide scheduled exports "
                "in CSV and JSON, and support inbound data feeds via a validated "
                "bulk upload endpoint that reports row-level errors back to the "
                "caller.",
            ],
            "DEL-1": [
                "Delivery plan",
                "We propose a phased delivery across five months: two weeks of "
                "inception, twelve weeks of build in two-week sprints, three "
                "weeks of migration and parallel running, and three weeks of "
                "stabilisation. Each sprint concludes with a demonstration and "
                "written acceptance against the criteria agreed at sprint "
                "planning.",
            ],
            "DEL-2": [
                "Team composition",
                "The team comprises a Project Manager at 50 percent, a Tech Lead "
                "at 100 percent, three engineers at 100 percent, and a QA "
                "engineer at 75 percent. All staff are permanent employees; we "
                "do not subcontract development work. Individual profiles are "
                "included in Appendix A.",
            ],
            "DEL-3": "absent",
            "DEL-4": "absent",
            "COM-1": [
                "Pricing",
                "The total proposed fee is USD 196,000, structured as inception "
                "USD 22,000, build USD 118,000, migration USD 31,000, and "
                "stabilisation USD 25,000. Payment is milestone-based against "
                "phase acceptance. The price assumes the client supplies a test "
                "dataset representative of production within the inception "
                "phase. Hosting costs, estimated at USD 900 per month, are "
                "excluded and billed at cost.",
            ],
            "COM-2": [
                "Warranty and support",
                "A ninety-day warranty period follows acceptance, covering "
                "correction of defects at no charge. Extended support is "
                "available at USD 3,200 per month, including a two-hour response "
                "commitment for critical incidents, monthly patching, and "
                "quarterly service reviews. Handover includes four days of "
                "training and full technical documentation.",
            ],
        },
    },
}


def _story_for(vendor: str, spec: dict, styles) -> tuple[list, dict]:
    """Build the reportlab story for one proposal and record its ground truth.

    Ground truth distinguishes three states, not two:

      substantive  the section answers the question with specifics
      vague        a section exists but commits to nothing checkable
      absent       the proposal is silent on the criterion

    The distinction matters because an earlier version of this file recorded
    only addressed or absent, which meant a proposal full of "world-class" and
    "best-in-class" counted as having addressed everything. Catching that vendor
    is the main thing this system is for, so scoring it as a pass made the
    evaluation measure the opposite of what was intended. Both vague and absent
    should be flagged by the agent.
    """
    body = ParagraphStyle(
        "Body", parent=styles["Normal"], fontSize=10.5, leading=15.5,
        alignment=TA_JUSTIFY, spaceAfter=10)
    h1 = ParagraphStyle(
        "H1", parent=styles["Heading1"], fontSize=16, spaceAfter=14,
        spaceBefore=6)
    h2 = ParagraphStyle(
        "H2", parent=styles["Heading2"], fontSize=12.5, spaceAfter=8,
        spaceBefore=14)

    story = [
        Paragraph(vendor, h1),
        Paragraph(spec["tagline"], body),
        Spacer(1, 6),
        Paragraph(
            "Response to Request for Proposal: rebuild of the programme data "
            "and reporting platform", body),
        Spacer(1, 14),
        Paragraph("Introduction", h2),
        Paragraph(
            f"{vendor} is pleased to submit this response. The sections that "
            "follow address each requirement set out in the invitation to "
            "tender, in the order presented in that document.", body),
        PageBreak(),
    ]

    all_vague = spec.get("all_vague", False)
    truth = {"vendor": vendor, "profile": spec["profile"],
             "substantive": [], "vague": [], "absent": [], "addressed": []}

    for crit_id, content in spec["sections"].items():
        if content == "absent":
            truth["absent"].append(crit_id)
            continue
        heading, *paragraphs = content
        story.append(Paragraph(heading, h2))
        for para in paragraphs:
            story.append(Paragraph(para, body))
        truth["addressed"].append(crit_id)      # kept for backwards reading
        if all_vague or crit_id in spec.get("vague_sections", []):
            truth["vague"].append(crit_id)
        else:
            truth["substantive"].append(crit_id)

    # What the agent is expected to flag: nothing checkable was offered.
    truth["expected_gaps"] = sorted(truth["absent"] + truth["vague"])
    return story, truth


def generate_proposals(out_dir: str | Path = "data/proposals") -> dict:
    """Write all synthetic proposals to PDF and return the ground truth.

    Ground truth records, per vendor, which criteria the document genuinely
    addresses and which it is silent on. The evaluation harness scores the
    agent against exactly this.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()

    ground_truth = {}
    for vendor, spec in VENDORS.items():
        filename = vendor.lower().replace(" ", "_") + ".pdf"
        path = out / filename

        doc = SimpleDocTemplate(
            str(path), pagesize=A4,
            leftMargin=2.2 * cm, rightMargin=2.2 * cm,
            topMargin=2.2 * cm, bottomMargin=2.2 * cm,
            title=f"{vendor} proposal", author=vendor)

        story, truth = _story_for(vendor, spec, styles)
        doc.build(story)

        truth["file"] = str(path)
        ground_truth[vendor] = truth

    gt_path = out.parent / "ground_truth.json"
    gt_path.write_text(json.dumps(ground_truth, indent=2))
    return ground_truth


if __name__ == "__main__":
    gt = generate_proposals()
    for vendor, truth in gt.items():
        print(f"{vendor}: {len(truth['addressed'])} addressed, "
              f"{len(truth['absent'])} absent {truth['absent']}")
