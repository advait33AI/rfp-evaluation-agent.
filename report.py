"""Outputs: the scoring matrix and the evaluation memo.

Both are built to be handed to someone who was not in the room. The Excel
workbook carries the full audit trail, including every citation and every score
that was rejected and re-done, because that record is what makes a contested
award defensible.
"""

from __future__ import annotations

import io
from datetime import datetime

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.rubric import Criterion, CriterionScore, weighted_total

HEAD_FILL = PatternFill("solid", fgColor="1F3A5F")
HEAD_FONT = Font(name="Arial", bold=True, color="FFFFFF")
BOLD = Font(name="Arial", bold=True)
NORMAL = Font(name="Arial")
GOOD = PatternFill("solid", fgColor="D6E9D6")
WEAK = PatternFill("solid", fgColor="F7D9D6")
MID = PatternFill("solid", fgColor="FBF0D3")
_thin = Side(style="thin", color="C9CEC9")
BORDER = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)
WRAP = Alignment(wrap_text=True, vertical="top")
CENTER = Alignment(horizontal="center", vertical="center")


def _fill_for(score: int) -> PatternFill:
    if score >= 4:
        return GOOD
    if score <= 1:
        return WEAK
    return MID


def build_workbook(rubric: list[Criterion],
                   results: dict[str, list[CriterionScore]],
                   traces: dict | None = None) -> bytes:
    """Build the scoring workbook.

    Sheets: Summary (ranked totals), Matrix (score per vendor per criterion),
    Evidence (every citation with its verification status), and Audit (scores
    that were rejected and re-done).
    """
    wb = openpyxl.Workbook()
    vendors = list(results)

    # ---------------------------------------------------------- Summary
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = "Proposal evaluation summary"
    ws["A1"].font = Font(name="Arial", bold=True, size=14)
    ws["A2"] = f"Generated {datetime.now():%d %B %Y}"
    ws["A2"].font = Font(name="Arial", italic=True, color="666666")

    headers = ["Rank", "Vendor", "Weighted score (%)", "Criteria scored",
               "Gaps (score 0-1)", "Unverified citations"]
    for col, h in enumerate(headers, start=1):
        c = ws.cell(row=4, column=col, value=h)
        c.font, c.fill, c.border, c.alignment = HEAD_FONT, HEAD_FILL, BORDER, CENTER

    totals = []
    for vendor in vendors:
        scores = results[vendor]
        total = weighted_total(scores, rubric)
        gaps = sum(1 for s in scores if s.is_gap)
        unver = sum(1 for s in scores for c in s.citations if not c.verified)
        totals.append((total, vendor, len(scores), gaps, unver))
    totals.sort(reverse=True)

    for i, (total, vendor, n, gaps, unver) in enumerate(totals, start=1):
        row = 4 + i
        for col, val in enumerate([i, vendor, round(total, 1), n, gaps, unver],
                                  start=1):
            c = ws.cell(row=row, column=col, value=val)
            c.font, c.border = (BOLD if i == 1 else NORMAL), BORDER
            if col in (1, 3, 4, 5, 6):
                c.alignment = CENTER
        ws.cell(row=row, column=3).number_format = "0.0"

    note = ws.cell(row=6 + len(totals), column=1, value=(
        "Weighted score is the sum of (score / 5) x criterion weight, "
        "expressed as a percentage. Criteria not scored contribute nothing, so "
        "a partially evaluated vendor scores lower rather than benefiting from "
        "the omission."))
    note.font = Font(name="Arial", italic=True, size=9, color="666666")
    ws.merge_cells(start_row=note.row, start_column=1,
                   end_row=note.row, end_column=6)
    note.alignment = WRAP
    ws.row_dimensions[note.row].height = 30

    for col, w in enumerate([7, 30, 20, 16, 18, 20], start=1):
        ws.column_dimensions[get_column_letter(col)].width = w

    # ----------------------------------------------------------- Matrix
    mx = wb.create_sheet("Matrix")
    mx.cell(row=1, column=1, value="Criterion").font = HEAD_FONT
    mx.cell(row=1, column=1).fill = HEAD_FILL
    mx.cell(row=1, column=2, value="Weight").font = HEAD_FONT
    mx.cell(row=1, column=2).fill = HEAD_FILL
    for j, vendor in enumerate(vendors, start=3):
        c = mx.cell(row=1, column=j, value=vendor)
        c.font, c.fill, c.alignment, c.border = HEAD_FONT, HEAD_FILL, CENTER, BORDER

    by_vendor = {v: {s.criterion_id: s for s in results[v]} for v in vendors}
    for i, crit in enumerate(rubric, start=2):
        mx.cell(row=i, column=1, value=f"{crit.id}  {crit.name}").font = NORMAL
        w = mx.cell(row=i, column=2, value=crit.weight)
        w.number_format, w.alignment = "0.0%", CENTER
        for j, vendor in enumerate(vendors, start=3):
            s = by_vendor[vendor].get(crit.id)
            cell = mx.cell(row=i, column=j, value=s.score if s else None)
            cell.alignment, cell.border = CENTER, BORDER
            if s:
                cell.fill = _fill_for(s.score)

    trow = len(rubric) + 2
    mx.cell(row=trow, column=1, value="Weighted total (%)").font = BOLD
    for j, vendor in enumerate(vendors, start=3):
        c = mx.cell(row=trow, column=j,
                    value=round(weighted_total(results[vendor], rubric), 1))
        c.font, c.alignment, c.number_format = BOLD, CENTER, "0.0"

    key = mx.cell(row=trow + 2, column=1, value=(
        "Green: 4-5, adequate to exceptional. Amber: 2-3, partial. "
        "Red: 0-1, not addressed or asserted without detail."))
    key.font = Font(name="Arial", italic=True, size=9, color="666666")

    mx.column_dimensions["A"].width = 38
    mx.column_dimensions["B"].width = 10
    for j in range(3, 3 + len(vendors)):
        mx.column_dimensions[get_column_letter(j)].width = 18

    # --------------------------------------------------------- Evidence
    ev = wb.create_sheet("Evidence")
    ev_headers = ["Vendor", "Criterion", "Score", "Rationale", "Quote",
                  "Page cited", "Page found", "Verified", "Match %"]
    for col, h in enumerate(ev_headers, start=1):
        c = ev.cell(row=1, column=col, value=h)
        c.font, c.fill, c.border, c.alignment = HEAD_FONT, HEAD_FILL, BORDER, CENTER

    r = 2
    for vendor in vendors:
        for s in results[vendor]:
            if not s.citations:
                ev.cell(row=r, column=1, value=vendor).font = NORMAL
                ev.cell(row=r, column=2, value=s.criterion_id).font = NORMAL
                ev.cell(row=r, column=3, value=s.score).alignment = CENTER
                ev.cell(row=r, column=4, value=s.rationale).alignment = WRAP
                ev.cell(row=r, column=5, value="(no citation)").font = Font(
                    name="Arial", italic=True, color="888888")
                r += 1
                continue
            for cit in s.citations:
                ev.cell(row=r, column=1, value=vendor).font = NORMAL
                ev.cell(row=r, column=2, value=s.criterion_id).font = NORMAL
                ev.cell(row=r, column=3, value=s.score).alignment = CENTER
                ev.cell(row=r, column=4, value=s.rationale).alignment = WRAP
                ev.cell(row=r, column=5, value=cit.quote).alignment = WRAP
                ev.cell(row=r, column=6, value=cit.page).alignment = CENTER
                ev.cell(row=r, column=7,
                        value=cit.verified_page).alignment = CENTER
                v = ev.cell(row=r, column=8,
                            value="yes" if cit.verified else "NO")
                v.alignment = CENTER
                v.fill = GOOD if cit.verified else WEAK
                m = ev.cell(row=r, column=9, value=round(cit.match_score, 1))
                m.alignment, m.number_format = CENTER, "0.0"
                r += 1

    for col, w in enumerate([22, 12, 8, 40, 60, 12, 12, 10, 10], start=1):
        ev.column_dimensions[get_column_letter(col)].width = w

    # ------------------------------------------------------------ Audit
    au = wb.create_sheet("Audit")
    au["A1"] = "Scores that were rejected and re-done"
    au["A1"].font = Font(name="Arial", bold=True, size=12)
    au["A2"] = ("A score is rejected when the quote supporting it cannot be "
                "found in the source document. The evaluator is then told which "
                "quote failed and scores again.")
    au["A2"].font = Font(name="Arial", italic=True, size=9, color="666666")
    au.merge_cells("A2:E2")
    au["A2"].alignment = WRAP
    au.row_dimensions[2].height = 30

    for col, h in enumerate(["Vendor", "Criterion", "Attempts", "Re-queried",
                             "Objection"], start=1):
        c = au.cell(row=4, column=col, value=h)
        c.font, c.fill, c.border, c.alignment = HEAD_FONT, HEAD_FILL, BORDER, CENTER

    r = 5
    if traces:
        for vendor, tlist in traces.items():
            for t in tlist:
                if not (t.needed_rescore or t.needed_requery
                        or t.verifier_objections):
                    continue
                au.cell(row=r, column=1, value=vendor).font = NORMAL
                au.cell(row=r, column=2, value=t.criterion_id).font = NORMAL
                au.cell(row=r, column=3, value=t.attempts).alignment = CENTER
                au.cell(row=r, column=4,
                        value="yes" if t.needed_requery else "").alignment = CENTER
                au.cell(row=r, column=5,
                        value="; ".join(t.verifier_objections)[:500]
                        ).alignment = WRAP
                r += 1
    if r == 5:
        au.cell(row=5, column=1,
                value="No scores required a re-score.").font = Font(
                    name="Arial", italic=True, color="666666")

    for col, w in enumerate([22, 14, 10, 12, 80], start=1):
        au.column_dimensions[get_column_letter(col)].width = w

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_memo(rubric: list[Criterion],
               results: dict[str, list[CriterionScore]],
               gaps: dict, questions: dict | None = None,
               narrative: str = "") -> bytes:
    """Build the evaluation memo as a Word document."""
    from docx import Document
    from docx.shared import Pt, RGBColor

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Arial"
    style.font.size = Pt(10.5)

    doc.add_heading("Proposal evaluation", level=0)
    sub = doc.add_paragraph(f"Generated {datetime.now():%d %B %Y}")
    sub.runs[0].font.color.rgb = RGBColor(0x66, 0x66, 0x66)

    doc.add_heading("Ranking", level=1)
    totals = sorted(((weighted_total(results[v], rubric), v) for v in results),
                    reverse=True)
    t = doc.add_table(rows=1, cols=4)
    t.style = "Light Grid Accent 1"
    for i, h in enumerate(["Rank", "Vendor", "Score (%)", "Gaps"]):
        t.rows[0].cells[i].text = h
    for i, (total, vendor) in enumerate(totals, start=1):
        cells = t.add_row().cells
        cells[0].text = str(i)
        cells[1].text = vendor
        cells[2].text = f"{total:.1f}"
        cells[3].text = str(sum(1 for s in results[vendor] if s.is_gap))

    if narrative:
        doc.add_heading("Assessment", level=1)
        for block in narrative.split("\n"):
            block = block.strip()
            if not block:
                continue
            if block.startswith("#"):
                doc.add_heading(block.lstrip("# ").strip(), level=2)
            elif block.startswith(("- ", "* ")):
                doc.add_paragraph(block[2:].strip(), style="List Bullet")
            else:
                doc.add_paragraph(block.replace("**", ""))

    doc.add_heading("Gaps by vendor", level=1)
    for vendor, glist in gaps.items():
        doc.add_heading(vendor, level=2)
        if not glist:
            doc.add_paragraph("No criteria were left unaddressed.")
            continue
        for g in glist:
            doc.add_paragraph(
                f"{g['name']} (weight {g['weight']:.0%}, scored {g['score']}/5). "
                f"{g['question']}", style="List Bullet")

    if questions:
        doc.add_heading("Suggested interview questions", level=1)
        for vendor, qlist in questions.items():
            if not qlist:
                continue
            doc.add_heading(vendor, level=2)
            for q in qlist:
                p = doc.add_paragraph(style="List Number")
                p.add_run(q.get("question", "")).bold = True
                why = q.get("why", "")
                if why:
                    doc.add_paragraph(f"Looking for: {why}")

    doc.add_heading("Method note", level=1)
    doc.add_paragraph(
        "Every score above zero is supported by a quotation located in the "
        "source proposal by automated text matching. Quotations that could not "
        "be found were rejected and the criterion re-scored. The scoring "
        "workbook records each citation, the page it was found on, and any "
        "score that required a second attempt.")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
