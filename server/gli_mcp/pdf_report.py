"""The presentation-ready PDF: the readiness report a reviewer hands to management, a supplier or GLI.

It says, for every requirement in scope, whether it appears to meet the GLI text, partly meets it, does not meet it
yet, or needs evidence, with the GLI text quoted word for word for every item that is not met. It never says pass,
fail, compliant or certified: the tool prepares a readiness review, and only GLI or an independent test laboratory
can test and certify.

Built with ReportLab's standard fonts, so it needs no system fonts or browser. Text outside the fonts' character
set (Windows-1252) is replaced, so an unusual character in a note can't break the build.
"""
from __future__ import annotations

import io
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .assessment import CHANGES, DISCLAIMER

#: Readiness wording used in the PDF. Deliberately not pass/fail (see the module docstring).
READINESS = {
    "appears_addressed": "Appears to meet",
    "partial": "Partly meets",
    "gap": "Does not meet yet",
    "needs_evidence": "Evidence needed",
    "not_applicable": "Not applicable",
    "not_reviewed": "Not reviewed",
}
COLOURS = {
    "appears_addressed": colors.HexColor("#2e7d4f"),
    "partial": colors.HexColor("#c77700"),
    "gap": colors.HexColor("#b3261e"),
    "needs_evidence": colors.HexColor("#3b5b8c"),
    "not_applicable": colors.HexColor("#6b7280"),
    "not_reviewed": colors.HexColor("#6b7280"),
}
ORDER = ["gap", "partial", "needs_evidence", "appears_addressed", "not_applicable", "not_reviewed"]
INK = colors.HexColor("#1d2430")
NAVY = colors.HexColor("#10233f")
GRID = colors.HexColor("#c8d0db")
SHADE = colors.HexColor("#eef2f7")


def _safe(s) -> str:
    s = "" if s is None else str(s)
    return s.encode("cp1252", "replace").decode("cp1252")


def _p(text, style, keep_breaks=False) -> Paragraph:
    t = escape(_safe(text))
    if keep_breaks:
        t = t.replace("\n", "<br/>")
    return Paragraph(t, style)


class _Styles:
    def __init__(self):
        base = getSampleStyleSheet()
        self.body = ParagraphStyle("body", parent=base["BodyText"], fontName="Helvetica", fontSize=9.2, leading=12.4,
                                   textColor=INK, spaceAfter=3)
        self.small = ParagraphStyle("small", parent=self.body, fontSize=7.8, leading=10)
        self.cell = ParagraphStyle("cell", parent=self.body, fontSize=8, leading=10, spaceAfter=0)
        self.cellb = ParagraphStyle("cellb", parent=self.cell, fontName="Helvetica-Bold")
        self.h1 = ParagraphStyle("h1", parent=self.body, fontName="Helvetica-Bold", fontSize=17, leading=21,
                                 textColor=NAVY, spaceBefore=4, spaceAfter=8)
        self.h2 = ParagraphStyle("h2", parent=self.h1, fontSize=12.5, leading=16, spaceBefore=10, spaceAfter=5)
        self.h3 = ParagraphStyle("h3", parent=self.body, fontName="Helvetica-Bold", fontSize=10, leading=13,
                                 textColor=colors.HexColor("#0b3a6e"), spaceBefore=8, spaceAfter=2)
        self.quote = ParagraphStyle("quote", parent=self.body, fontSize=8.6, leading=11.2, leftIndent=8,
                                    backColor=colors.HexColor("#f3f5f8"), borderPadding=(4, 4, 4, 6),
                                    textColor=colors.HexColor("#2a3340"), spaceBefore=3, spaceAfter=6)
        self.label = ParagraphStyle("label", parent=self.body, fontName="Helvetica-Bold", fontSize=8.4, spaceAfter=1)
        self.title = ParagraphStyle("title", parent=self.h1, fontSize=28, leading=34, alignment=TA_CENTER)
        self.sub = ParagraphStyle("sub", parent=self.body, fontSize=12.5, leading=17, alignment=TA_CENTER)
        self.disc = ParagraphStyle("disc", parent=self.small, borderColor=GRID, borderWidth=0.6,
                                   borderPadding=6, textColor=colors.HexColor("#4b5563"))


def _table(rows, widths, header=True, status_col=None, statuses=None):
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    st = [("GRID", (0, 0), (-1, -1), 0.4, GRID), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    if header:
        st.append(("BACKGROUND", (0, 0), (-1, 0), SHADE))
    if status_col is not None and statuses:
        for i, s in enumerate(statuses, start=1 if header else 0):
            if s in COLOURS:
                st += [("BACKGROUND", (status_col, i), (status_col, i), COLOURS[s])]
    t.setStyle(TableStyle(st))
    return t


def _badge(status, S) -> Paragraph:
    return Paragraph(f"<font color='white'><b>{escape(READINESS.get(status, status))}</b></font>", S.cell)


def build_pdf(b, report: dict, files: list[str] | None = None) -> tuple[bytes, str]:
    """Return (pdf bytes, plain text of everything the template wrote) for one Bundle and its signed report.

    `files` is the list of file names in the package, shown on the last page so the reader knows what to keep.
    The plain text is for tests (wording rules) and is not part of the package.
    """
    S = _Styles()
    cat, c, p = b.cat, b.counts, b.product
    text: list[str] = []
    story: list = []

    def para(t, style=None, keep_breaks=False):
        text.append(_safe(t))
        story.append(_p(t, style or S.body, keep_breaks))

    def cite(rid):
        return cat.citation(rid)

    stds = sorted({cat.records[i]["standard"] for i in b.all_ids if i in cat.records})
    created = report.get("created_at", "")
    try:
        date_txt = datetime.fromisoformat(created).strftime("%d %B %Y")
    except ValueError:
        date_txt = created

    # ---------------------------------------------------------------- title page
    story.append(Spacer(1, 55 * mm))
    para(p.get("name", "Product"), S.title)
    para("GLI readiness review: detailed findings", S.sub)
    story.append(Spacer(1, 6 * mm))
    for s in stds:
        st = cat.standards[s]
        para(f"{s} {st.title}, version {st.version}", S.sub)
    if b.scope.get("max_gig"):
        para(f"GSF-1 controls up to {b.scope['max_gig']}", S.sub)
    story.append(Spacer(1, 6 * mm))
    para(f"Version or commit reviewed: {p.get('version', 'not given')}", S.sub)
    para(f"Review date: {date_txt}", S.sub)
    para(f"Report id: {report.get('report_id', '')}", S.sub)
    story.append(Spacer(1, 18 * mm))
    para(DISCLAIMER, S.disc)
    story.append(PageBreak())

    # ---------------------------------------------------------------- results at a glance
    para("Results at a glance", S.h1)
    total = len(b.all_ids)
    para(f"{total} requirements were in scope. Each was compared with the GLI text quoted in this report. The labels "
         "describe readiness only: 'Appears to meet' means the reviewer found code or evidence that appears to meet "
         "the GLI text, not that GLI has tested it.")
    rows = [[_p("Result", S.cellb), _p("Count", S.cellb), _p("What it means", S.cellb)]]
    meaning = {
        "appears_addressed": "Code or evidence was found that appears to meet the GLI text.",
        "partial": "Part of the requirement is met; the rest needs work.",
        "gap": "Nothing found that meets it, or the code works against it.",
        "needs_evidence": "Can't be judged from code: a document, inspection or report is needed.",
        "not_applicable": "Doesn't apply to this product (reason given).",
        "not_reviewed": "In scope but not looked at in this review.",
    }
    sts = []
    for s in ORDER:
        rows.append([_badge(s, S), _p(c.get(s, 0), S.cell), _p(meaning[s], S.cell)])
        text.extend([READINESS[s], meaning[s]])
        sts.append(s)
    if c.get("no_finding_recorded"):
        rows.append([_p("No finding recorded", S.cellb), _p(c["no_finding_recorded"], S.cell),
                     _p("In scope, but the review recorded nothing.", S.cell)])
        sts.append("")
    story.append(_table(rows, [42 * mm, 18 * mm, 118 * mm], status_col=0, statuses=sts))

    para("By standard", S.h2)
    hdr = ["Standard"] + [READINESS[s] for s in ORDER[:5]]
    rows = [[_p(h, S.cellb) for h in hdr]]
    for s in stds:
        ids = [f for f in b.findings if cat.records[f["requirement_id"]]["standard"] == s]
        rows.append([_p(s, S.cell)] + [_p(sum(1 for f in ids if f["status"] == k), S.cell) for k in ORDER[:5]])
    story.append(_table(rows, [38 * mm] + [28 * mm] * 5))

    if b.change:
        para("Since the previous report", S.h2)
        v = "verified" if b.change["previous_verified"] else "could not be verified"
        para(f"Compared with report {b.change['previous_report_id']} ({b.change['previous_created_at']}). "
             f"Its signature {v}.")
        tally: dict[str, int] = {}
        for rid in b.all_ids:
            ch = b.change_of(rid)
            if ch:
                tally[ch] = tally.get(ch, 0) + 1
        rows = [[_p("Change", S.cellb), _p("Count", S.cellb)]] + [
            [_p(CHANGES[k], S.cell), _p(n, S.cell)] for k, n in sorted(tally.items(), key=lambda kv: -kv[1])]
        story.append(_table(rows, [60 * mm, 25 * mm]))
        reg = [rid for rid in b.all_ids if b.change_of(rid) == "regressed"]
        if reg:
            para("Regressed: " + ", ".join(f"{cite(r)['standard']} {cite(r)['clause']}" for r in reg), S.body)
    story.append(PageBreak())

    # ---------------------------------------------------------------- not met: detail
    def item(f, with_quote=True):
        rid = f["requirement_id"]
        cc, rec = cite(rid), cat.records[rid]
        ann = cat.annotations.get(rid) or {}
        block = []
        head = f"{cc['standard']} {cc['clause']}  {rec.get('title') or ''}"
        text.append(_safe(head))
        block.append(Table([[Paragraph(f"<b>{escape(_safe(head))}</b>", S.cell), _badge(f["status"], S)]],
                           colWidths=[140 * mm, 38 * mm],
                           style=TableStyle([("BACKGROUND", (1, 0), (1, 0), COLOURS[f["status"]]),
                                             ("BACKGROUND", (0, 0), (0, 0), SHADE),
                                             ("VALIGN", (0, 0), (-1, -1), "MIDDLE")])))
        src = f"{cat.standards[cc['standard']].title} v{cc['version']}, page {rec.get('page')}"
        block.append(_p(src, S.small))
        if with_quote:
            for label, wording in cat.wording(rid):
                block.append(_p(label, S.label))
                block.append(_p(wording, S.quote, keep_breaks=True))
        block.append(_p("Finding", S.label))
        block.append(_p(f.get("note") or "", S.body))
        refs = "; ".join(f"{r.get('type', 'other')}: {r.get('ref')}" for r in f.get("evidence_refs") or []) or "none"
        block.append(_p("Evidence", S.label))
        block.append(_p(refs, S.body))
        if f.get("suggested_fix"):
            block.append(_p("Suggested fix", S.label))
            block.append(_p(f["suggested_fix"], S.body))
        ch = b.change_of(rid)
        if ch:
            block.append(_p(f"Since the previous report: {CHANGES[ch]}", S.small))
        if ann.get("evidence_needed"):
            block.append(_p("Evidence likely needed (interpretation, not GLI text): " + "; ".join(ann["evidence_needed"]),
                            S.small))
        text.extend([src, "GLI text (word for word):", "Finding", "Evidence", "Suggested fix",
                 "Evidence likely needed (interpretation, not GLI text): "])
        n = 2 + 2 * len(cat.wording(rid)) if with_quote else 2
        story.append(KeepTogether(block[:n]))
        story.extend(block[n:])
        story.append(Spacer(1, 4 * mm))

    for status, heading, intro in (
        ("gap", "Does not meet yet",
         "Requirements where nothing was found that meets the GLI text. Each quotes the GLI text, the finding, the "
         "evidence looked at and a suggested fix."),
        ("partial", "Partly meets",
         "Requirements where part of the GLI text appears to be met and part is not."),
    ):
        fs = [f for f in b.findings if f["status"] == status]
        if not fs:
            continue
        para(f"{heading} ({len(fs)})", S.h1)
        para(intro)
        for f in fs:
            item(f)
        story.append(PageBreak())

    # ---------------------------------------------------------------- remediation plan
    open_fs = [f for f in b.findings if f["status"] in ("gap", "partial")]
    if open_fs:
        para("Remediation plan", S.h1)
        para("Every item that does not meet or partly meets the GLI text. Fill in an owner and a target date.")
        rows = [[_p(h, S.cellb) for h in ("Requirement", "Result", "Suggested fix", "Owner", "Target")]]
        sts = []
        for f in open_fs:
            cc = cite(f["requirement_id"])
            fix = f.get("suggested_fix") or ("No fix proposed. Finding: " + (f.get("note") or ""))
            rows.append([_p(f"{cc['standard']} {cc['clause']}", S.cell), _badge(f["status"], S), _p(fix, S.cell),
                         _p("", S.cell), _p("", S.cell)])
            sts.append(f["status"])
        story.append(_table(rows, [30 * mm, 28 * mm, 84 * mm, 20 * mm, 18 * mm], status_col=1, statuses=sts))
        story.append(PageBreak())

    # ---------------------------------------------------------------- appears to meet
    met = [f for f in b.findings if f["status"] == "appears_addressed"]
    if met:
        para(f"Appears to meet ({len(met)})", S.h1)
        para("The reviewer found code or evidence that appears to meet the GLI text. GLI or an independent test "
             "laboratory still has to test these.")
        rows = [[_p(h, S.cellb) for h in ("Requirement", "Finding", "Evidence")]]
        for f in met:
            cc, rec = cite(f["requirement_id"]), cat.records[f["requirement_id"]]
            refs = "; ".join(f"{r.get('type')}: {r.get('ref')}" for r in f.get("evidence_refs") or [])
            rows.append([_p(f"{cc['standard']} {cc['clause']} {rec.get('title') or ''}", S.cell),
                         _p(f.get("note") or "", S.cell), _p(refs, S.cell)])
        story.append(_table(rows, [42 * mm, 86 * mm, 50 * mm]))
        story.append(PageBreak())

    # ---------------------------------------------------------------- evidence needed and n/a
    ne = [f for f in b.findings if f["status"] in ("needs_evidence", "not_reviewed")]
    if ne:
        para(f"Evidence needed ({sum(1 for f in ne if f['status'] == 'needs_evidence')})", S.h1)
        para("These can't be judged from code. They need documents, inspection or reports, often from the operator or "
             "other suppliers. The GLI text for each is in the gap report and the traceability matrix.")
        rows = [[_p(h, S.cellb) for h in ("Requirement", "Title", "What is needed")]]
        for f in ne:
            cc, rec = cite(f["requirement_id"]), cat.records[f["requirement_id"]]
            rows.append([_p(f"{cc['standard']} {cc['clause']}", S.cell), _p(rec.get("title") or "", S.cell),
                         _p(f.get("note") or READINESS[f["status"]], S.cell)])
        story.append(_table(rows, [30 * mm, 48 * mm, 100 * mm]))
    na = [f for f in b.findings if f["status"] == "not_applicable"]
    if na:
        para(f"Not applicable ({len(na)})", S.h2)
        rows = [[_p("Requirement", S.cellb), _p("Reason", S.cellb)]]
        for f in na:
            cc = cite(f["requirement_id"])
            rows.append([_p(f"{cc['standard']} {cc['clause']}", S.cell), _p(f.get("note") or "", S.cell)])
        story.append(_table(rows, [36 * mm, 142 * mm]))
    story.append(PageBreak())

    # ---------------------------------------------------------------- outside, and files to keep
    para("Outside this review", S.h1)
    for t in ("Jurisdictional MICS (Minimum Internal Control Standards) are not covered.",
              "Testing by GLI or an independent test laboratory is not replaced by this review."):
        para("- " + t)
    para("Files in this package, and how to re-check", S.h2)
    para("Keep the whole folder. To re-check after changes, give report.json to the start_recheck tool on a server "
         "that holds the same signing key (GLI_MCP_SIGNING_KEYS); the new package then shows what was resolved, what "
         "is still open and what regressed. Don't edit report.json: it is signed.")
    if files:
        rows = [[_p("File", S.cellb)]] + [[_p(n, S.cell)] for n in files]
        story.append(_table(rows, [178 * mm]))
        text.extend(files)

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#6b7280"))
        label = _safe(f"{p.get('name', 'Product')} · GLI readiness review · not GLI certification · page {doc.page}")
        canvas.drawCentredString(A4[0] / 2, 10 * mm, label)
        canvas.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm,
                            bottomMargin=18 * mm, title=_safe(f"{p.get('name', 'Product')} GLI readiness review"),
                            author="GLI Readiness MCP", subject="Readiness review, not certification")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue(), "\n".join(text)
