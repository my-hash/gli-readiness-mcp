"""Renders the gap report, evidence pack and submission package.

Wording rule: templates never say compliant, passed or certified. GLI text is quoted word for word,
and interpretation is always labelled as interpretation.
"""
from __future__ import annotations

import base64
import csv
import io
import json
import re

from .assessment import (
    CHANGES,
    DISCLAIMER,
    OPEN_STATUSES,
    STATUSES,
    build_report_json,
    counts,
    expand_scope,
    normalise_scope,
)
from .catalogue import Catalogue
from .pdf_report import build_pdf

ORDER = ["gap", "partial", "needs_evidence", "appears_addressed", "not_applicable", "not_reviewed"]


def _cell(s) -> str:
    return str(s or "").replace("|", "\\|").replace("\r", "").replace("\n", "<br>")


def _quote(text: str) -> str:
    return "\n".join("> " + line if line else ">" for line in (text or "").split("\n"))


def _refs(f) -> str:
    return "; ".join(f"{r['type']}: {r['ref']}" for r in f.get("evidence_refs") or []) or "none"


def _folder(cat: Catalogue, rid: str) -> str:
    r = cat.records[rid]
    safe = re.sub(r"[^A-Za-z0-9.\-]+", "-", r["ref"]).strip("-")
    return f"evidence/{r['standard']}/{safe}/"


def _std_versions(cat, ids):
    stds = sorted({cat.records[i]["standard"] for i in ids})
    return [(s, cat.standards[s].title, cat.standards[s].version, cat.standards[s].date_label, cat.standards[s].date)
            for s in stds]


def _external(cat, ids):
    out = {}
    for i in ids:
        for ref in cat.records[i].get("references") or []:
            if ref.startswith("GLI"):
                continue
            out.setdefault(ref, []).append(i)
    return out


class Bundle:
    """Everything a report needs, computed once."""

    def __init__(self, cat: Catalogue, findings: list[dict], scope: dict, product: dict, change_info: dict | None):
        self.cat = cat
        self.scope = normalise_scope(cat, scope)
        self.scope_ids = expand_scope(cat, scope)
        self.product = product or {}
        self.change = change_info
        carried = (change_info or {}).get("carried") or []
        self.findings = list(findings) + carried
        self.by_id = {f["requirement_id"]: f for f in self.findings}
        self.missing = [i for i in self.scope_ids if i not in self.by_id]
        self.all_ids = list(dict.fromkeys(self.scope_ids + [f["requirement_id"] for f in self.findings]))
        self.counts = counts(self.findings)
        self.counts["no_finding_recorded"] = len(self.missing)

    def change_of(self, rid):
        return (self.change or {}).get("changes", {}).get(rid)

    def header(self, title: str) -> str:
        p = self.product
        lines = [f"# {title}", "", f"**Disclaimer.** {DISCLAIMER}", ""]
        if p:
            lines += [f"- Product: {p.get('name', 'not given')}",
                      f"- Version or commit reviewed: {p.get('version', 'not given')}"]
            for k, label in (("reviewed_by", "Reviewed by"), ("ai_client", "AI client used")):
                if p.get(k):
                    lines.append(f"- {label}: {p[k]}")
        lines.append("- Standards and versions:")
        for s, t, v, dl, d in _std_versions(self.cat, self.all_ids):
            lines.append(f"  - {s} {t}, version {v} ({dl} {d})")
        if self.change:
            v = "verified" if self.change["previous_verified"] else "COULD NOT BE VERIFIED"
            lines.append(f"- Built from earlier report {self.change['previous_report_id']} "
                         f"({self.change['previous_created_at']}); earlier report signature {v}.")
        lines.append("")
        return "\n".join(lines)


# ------------------------------------------------------------------ gap report
def gap_report(b: Bundle, report_id: str | None = None, created_at: str | None = None) -> str:
    cat = b.cat
    out = [b.header("GLI readiness gap report")]
    if report_id:
        out.append(f"Report id: `{report_id}` · produced {created_at}\n")
    out.append("## Summary\n")
    out.append("| Status | Count |\n| --- | --- |")
    for s in ORDER:
        out.append(f"| {STATUSES[s]} | {b.counts[s]} |")
    out.append(f"| No finding recorded (in scope) | {b.counts['no_finding_recorded']} |\n")

    per_std = {}
    for f in b.findings:
        std = cat.records[f["requirement_id"]]["standard"]
        per_std.setdefault(std, {s: 0 for s in STATUSES})[f["status"]] += 1
    if per_std:
        out.append("| Standard | " + " | ".join(STATUSES[s] for s in ORDER) + " |")
        out.append("| --- |" + " --- |" * len(ORDER))
        for std, c in sorted(per_std.items()):
            out.append(f"| {std} | " + " | ".join(str(c[s]) for s in ORDER) + " |")
        out.append("")

    if b.change:
        cc = {}
        for rid, ch in b.change["changes"].items():
            cc[ch] = cc.get(ch, 0) + 1
        out.append("### Changes since the earlier report\n")
        out.append("| Change | Count |\n| --- | --- |")
        for k, label in CHANGES.items():
            if cc.get(k):
                out.append(f"| {label} | {cc[k]} |")
        if b.change["clause_changed"]:
            out.append(f"| Clause changed by a GLI revision | {len(b.change['clause_changed'])} |")
        out.append("")

    def section(title, statuses, with_fix=True, quote=True):
        fs = [f for f in b.findings if f["status"] in statuses]
        if not fs:
            return
        out.append(f"## {title}\n")
        for f in sorted(fs, key=lambda f: (ORDER.index(f["status"]), cat.records[f["requirement_id"]].get("seq", 0))):
            c = cat.citation(f["requirement_id"])
            ch = b.change_of(f["requirement_id"])
            tag = f" · {CHANGES[ch]}" if ch else ""
            out.append(f"### {c['standard']} {c['clause']} {c['title']} ({STATUSES[f['status']]}{tag})\n")
            out.append(f"{c['standard_title']} v{c['version']}, page {c['page']}"
                       + (f", {c['section']}" if c['section'] else "") + "\n")
            if quote:
                for label, wording in cat.wording(f["requirement_id"]):
                    out.append(label + "\n")
                    out.append(_quote(wording) + "\n")
            if f.get("carried_over"):
                out.append(f"*Not re-checked in this run; finding carried over from {f.get('carried_from')}.*\n")
            if f["requirement_id"] in (b.change or {}).get("clause_changed", []):
                out.append("*GLI has revised this clause since the earlier report. Judge it again against the text above.*\n")
            out.append(f"Finding: {f.get('note') or '(no note)'}\n")
            out.append(f"Evidence: {_refs(f)}\n")
            if with_fix and f.get("suggested_fix"):
                out.append(f"Suggested fix:\n\n{f['suggested_fix']}\n")
            interp = cat.interpretation(f["requirement_id"])
            if interp and interp["evidence_needed"]:
                out.append("Evidence likely needed (interpretation, not GLI text): "
                           + "; ".join(interp["evidence_needed"]) + "\n")

    section("Gaps and partial items", {"gap", "partial"})
    section("Items that need evidence", {"needs_evidence"})
    section("Items that appear addressed", {"appears_addressed"}, with_fix=False, quote=False)

    na = [f for f in b.findings if f["status"] in ("not_applicable", "not_reviewed")]
    if na or b.missing:
        out.append("## Not applicable, not reviewed, or no finding\n")
        out.append("| Requirement | Title | Status | Reason |\n| --- | --- | --- | --- |")
        for f in na:
            c = cat.citation(f["requirement_id"])
            a = cat.annotations.get(f["requirement_id"]) or {}
            flag = " (unconditional requirement)" if f["status"] == "not_applicable" and a.get("applicability") == "requirement" else ""
            out.append(f"| {c['standard']} {c['clause']} | {_cell(c['title'])} | {STATUSES[f['status']]}{flag} | {_cell(f.get('note'))} |")
        for rid in b.missing:
            c = cat.citation(rid)
            out.append(f"| {c['standard']} {c['clause']} | {_cell(c['title'])} | No finding recorded | In scope but not covered by this review |")
        out.append("")

    out.append(outside_review(b, heading_level=2))
    return "\n".join(out)


def outside_review(b: Bundle, heading_level: int = 1, heading: bool = True) -> str:
    h = "#" * heading_level
    lines = ([f"{h} Outside this review\n"] if heading else []) + [
             "- **Jurisdictional MICS** (Minimum Internal Control Standards) are not covered by this GLI review. A "
             "separate regulator response can be built with the MICS tools (build_regulator_package).",
             "- **Testing by GLI or an independent test laboratory** is not replaced by this review.",
             ]
    hw = [i for i in b.all_ids if (b.cat.annotations.get(i) or {}).get("domain") == "hardware"]
    if hw:
        lines.append(f"- **Physical inspection:** {len(hw)} in-scope requirement(s) are mainly about hardware and need "
                     "physical inspection (interpretation): " + ", ".join(b.cat.records[i]["ref"] for i in hw[:40])
                     + (" …" if len(hw) > 40 else ""))
    ext = _external(b.cat, b.all_ids)
    if ext:
        lines.append("- **External standards named by in-scope clauses but not in the catalogue** (their text was not "
                     "reviewed):")
        for name, ids in sorted(ext.items()):
            lines.append(f"  - {name}: cited by " + ", ".join(ids[:8]) + (" …" if len(ids) > 8 else ""))
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------- evidence pack
def evidence_rows(b: Bundle, evidence: list[dict] | None):
    supplied = {}
    for e in evidence or []:
        for rid in e.get("requirement_ids") or []:
            supplied.setdefault(rid, []).append(e.get("name") or e.get("path") or "")
    rows = []
    for rid in b.all_ids:
        c = b.cat.citation(rid)
        f = b.by_id.get(rid)
        interp = b.cat.interpretation(rid) or {}
        sup = [f"{r['type']}: {r['ref']}" for r in (f or {}).get("evidence_refs", [])] + supplied.get(rid, [])
        needed = interp.get("evidence_needed") or []
        status = STATUSES[f["status"]] if f else "No finding recorded"
        missing = ("" if f and f["status"] in ("appears_addressed", "not_applicable")
                   else ("Evidence still needed" if not sup else "Some evidence; see finding"))
        rows.append({
            "requirement_id": rid, "standard": c["standard"], "version": c["version"], "clause": c["clause"],
            "title": c["title"], "page": c["page"], "gli_text": b.cat.records[rid]["text"],
            "evidence_needed_interpretation": "; ".join(needed), "evidence_supplied": "; ".join(sup),
            "status": status, "change": CHANGES.get(b.change_of(rid), "") if b.change else "",
            "still_missing": missing, "folder": _folder(b.cat, rid),
        })
    return rows


def _csv(rows, fields) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


EVIDENCE_FIELDS = ["requirement_id", "standard", "version", "clause", "title", "page", "status", "change",
                   "evidence_needed_interpretation", "evidence_supplied", "still_missing", "folder", "gli_text"]


def evidence_pack(b: Bundle, evidence: list[dict] | None, include_gli_text: bool = False) -> dict:
    rows = evidence_rows(b, evidence)
    md = [b.header("Evidence index"),
          "The \"evidence needed\" column is Claude's interpretation of the clause wording, not GLI text or guidance. "
          "Put each file in the folder shown so the files line up with this index. The MCP server never receives these files.\n",
          "| Requirement | Title | Status | Evidence needed (interpretation) | Evidence supplied | Still missing | Folder |",
          "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        md.append(f"| {r['standard']} {r['clause']} | {_cell(r['title'])} | {r['status']} | "
                  f"{_cell(r['evidence_needed_interpretation'])} | {_cell(r['evidence_supplied'])} | "
                  f"{r['still_missing']} | `{r['folder']}` |")
    folders = sorted({r["folder"] for r in rows})
    md += ["", "## Folder layout\n", "```", *folders, "```", ""]
    fields = EVIDENCE_FIELDS if include_gli_text else EVIDENCE_FIELDS[:-1]
    return {"markdown": "\n".join(md), "csv": _csv(rows, fields), "rows": len(rows)}


# ------------------------------------------------------------ submission package
MATRIX_FIELDS = ["requirement_id", "standard", "version", "clause", "title", "page", "status", "change",
                 "evidence_supplied", "note", "suggested_fix", "carried_over", "gli_text"]


PDF_NAME = "00-readiness-report.pdf"
TELL_USER = ("Then tell the user the full path of the folder and of every file you saved, naming the presentation "
             f"PDF ({PDF_NAME}) and report.json (needed to re-check later), so they don't have to look for them.")
RECHECK_HOW = ("To re-check after changes: call start_recheck with previous_report_path set to this package's "
               "report.json (or pass the file as previous_report), on a server with the same "
               "GLI_MCP_SIGNING_KEYS, then build a new package with the new findings, the same scope and that "
               "report.json as previous_report.")


def key_files(folder: str) -> dict:
    """The files a reader needs first: the presentation PDF, and what a re-check needs."""
    return {
        "presentation_pdf": f"{folder}/{PDF_NAME}",
        "recheck_report_json": f"{folder}/report.json",
        "recheck_needs": ["report.json from this package, unchanged",
                          "the same signing key (GLI_MCP_SIGNING_KEYS) on the server that runs the re-check",
                          "the same scope"],
        "recheck_how": RECHECK_HOW,
    }


def submission_package(b: Bundle, signer, evidence: list[dict] | None, include_gli_text_in_csv: bool = False) -> dict:
    cat = b.cat
    report = build_report_json(cat, signer, b.findings, b.scope, b.product, b.change)
    rid_, created = report["report_id"], report["created_at"]
    p = b.product
    folder = re.sub(r"[^A-Za-z0-9.\-]+", "-", f"gli-readiness-{p.get('name', 'product')}-{created[:10]}").strip("-")

    c = b.counts
    cover = [b.header("GLI readiness package: cover summary"),
             f"Report id: `{rid_}` · produced {created}\n",
             "## Scope used for this review\n",
             "- Standards: " + ", ".join(b.scope["standards"] or ["(by requirement id)"]),
             ]
    if b.scope["chapters"]:
        cover.append("- Chapters: " + "; ".join(f"{k}: {', '.join(v)}" for k, v in b.scope["chapters"].items()))
    if b.scope["max_gig"]:
        cover.append(f"- GSF-1 implementation group: up to {b.scope['max_gig']}")
    cover += [f"- Requirements in scope: {len(b.scope_ids)}", "",
              "## Results at a glance\n",
              f"{c['gap']} gaps, {c['partial']} partial, {c['needs_evidence']} needing evidence, "
              f"{c['appears_addressed']} appearing addressed, {c['not_applicable']} not applicable, "
              f"{c['not_reviewed']} not reviewed, and {c['no_finding_recorded']} in scope with no finding.\n",
              "## What is in this package\n",
              "| File | Contents |\n| --- | --- |",
              f"| {PDF_NAME} | Presentation-ready readiness report (PDF): what appears to meet, what partly meets, "
              "what does not meet yet and what needs evidence, with the GLI text for every open item |",
              "| 01-cover-summary.md | This page |",
              "| 02-traceability-matrix.csv / .md | Every in-scope requirement with status, evidence and notes |",
              "| 03-gap-report-and-remediation.md | Open items with the GLI text, findings and suggested fixes; remediation plan |",
              "| 04-evidence-index.md / .csv | Evidence needed and supplied per requirement, and the folder layout |",
              "| 05-recheck-history.md | Changes since earlier reports, if any |",
              "| 06-outside-this-review.md | What this review does not cover |",
              "| report.json | Machine-readable, signed record of every finding. Upload it with the next review to re-check |",
              ""]

    mrows = []
    for r in evidence_rows(b, evidence):
        f = b.by_id.get(r["requirement_id"]) or {}
        mrows.append({**r, "note": f.get("note", ""), "suggested_fix": f.get("suggested_fix") or "",
                      "carried_over": "yes" if f.get("carried_over") else ""})
    fields = MATRIX_FIELDS if include_gli_text_in_csv else MATRIX_FIELDS[:-1]
    matrix_md = [b.header("Traceability matrix"),
                 "| Requirement | Title | Page | Status | Change | Evidence | Note |",
                 "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in mrows:
        matrix_md.append(f"| {r['standard']} {r['clause']} | {_cell(r['title'])} | {r['page']} | {r['status']} | "
                         f"{r['change']} | {_cell(r['evidence_supplied'])} | {_cell(r['note'])} |")

    remediation = [gap_report(b, rid_, created), "", "## Remediation plan\n",
                   "Fill in the owner and target date for each open item.\n",
                   "| Requirement | Status | Suggested fix | Owner | Target date |",
                   "| --- | --- | --- | --- | --- |"]
    for f in b.findings:
        if f["status"] in OPEN_STATUSES:
            cc = cat.citation(f["requirement_id"])
            remediation.append(f"| {cc['standard']} {cc['clause']} | {STATUSES[f['status']]} | "
                               f"{_cell(f.get('suggested_fix') or 'See finding')} |  |  |")

    hist = [b.header("Re-check history")]
    if b.change:
        hist.append("| Report | Produced | Gaps | Partial | Needs evidence | Appears addressed | Signature |")
        hist.append("| --- | --- | --- | --- | --- | --- | --- |")
        for h in b.change["history"]:
            hc = h.get("counts") or {}
            hist.append(f"| `{h.get('report_id')}` | {h.get('created_at')} | {hc.get('gap', '')} | {hc.get('partial', '')} | "
                        f"{hc.get('needs_evidence', '')} | {hc.get('appears_addressed', '')} | "
                        f"{'verified' if h.get('signature_verified') else 'not verified'} |")
        hist.append(f"| `{rid_}` (this report) | {created} | {c['gap']} | {c['partial']} | {c['needs_evidence']} | "
                    f"{c['appears_addressed']} | signed |\n")
        hist.append("## Changes since the previous report\n")
        hist.append("| Requirement | Title | Change | Status now |\n| --- | --- | --- | --- |")
        for rid in b.all_ids:
            ch = b.change_of(rid)
            if ch and ch not in ("unchanged",):
                cc = cat.citation(rid)
                f = b.by_id.get(rid)
                hist.append(f"| {cc['standard']} {cc['clause']} | {_cell(cc['title'])} | {CHANGES[ch]} | "
                            f"{STATUSES[f['status']] if f else ''} |")
        if b.change["clause_changed"]:
            hist.append("\nClauses GLI revised since the previous report: " + ", ".join(b.change["clause_changed"]))
    else:
        hist.append("This is the first report in this series; there is no earlier report to compare with.")

    ev = evidence_pack(b, evidence, include_gli_text_in_csv)
    files = [
        ("01-cover-summary.md", "\n".join(cover)),
        ("02-traceability-matrix.csv", _csv(mrows, fields)),
        ("02-traceability-matrix.md", "\n".join(matrix_md)),
        ("03-gap-report-and-remediation.md", "\n".join(remediation)),
        ("04-evidence-index.md", ev["markdown"]),
        ("04-evidence-index.csv", ev["csv"]),
        ("05-recheck-history.md", "\n".join(hist)),
        ("06-outside-this-review.md", b.header("Outside this review") + "\n" + outside_review(b, 2, heading=False)),
        ("report.json", json.dumps(report, indent=1, ensure_ascii=False)),
    ]
    names = [PDF_NAME] + [n for n, _ in files]
    pdf_bytes, _ = build_pdf(b, report, names)
    out = [{"path": f"{folder}/{PDF_NAME}", "encoding": "base64", "content": base64.b64encode(pdf_bytes).decode()}]
    out += [{"path": f"{folder}/{n}", "content": t} for n, t in files]
    return {
        "folder": folder, "report_id": rid_, "created_at": created,
        "files": out,
        "key_files": key_files(folder),
        "instructions": (f"Save every file into the folder '{folder}' in the user's project, exactly as given "
                         f"(decode {PDF_NAME} from base64 and write it as binary). Keep report.json unchanged: it is "
                         "signed, and the next review uploads it to re-check. " + TELL_USER),
        "signing": "ephemeral development key (signatures won't verify after a restart)" if signer.ephemeral else "server key",
        "counts": c,
    }
