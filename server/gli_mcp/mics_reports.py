"""Regulator response package for a jurisdiction's MICS: a line-by-line response to every clause, the third-party
documents it relies on, what is still outstanding, and (optionally) a summary of a signed GLI review, combined in
one presentation-ready PDF.

Wording rule, as for the GLI reports: the templates never say compliant, passed or certified. Each clause gets a
readiness response ("Appears to meet", "Partly meets", "Does not meet yet", "Evidence needed", "Not applicable",
"Not reviewed") and the place where it is met: code, configuration, the operator's documents or a third party's.
"""
from __future__ import annotations

import base64
import csv
import io
import json
import re
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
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

from . import assessment as A
from .catalogue import CatalogueError
from .mics import MICS_DISCLAIMER, MicsLibrary
from .pdf_report import (
    COLOURS,
    ORDER,
    READINESS,
    SHADE,
    _badge,
    _p,
    _safe,
    _Styles,
    _table,
)

PDF_NAME = "00-regulator-report.pdf"
REPORT_NAME = "mics-report.json"
TELL_USER = ("Then tell the user the full path of the folder and of every file you saved, naming the regulator "
             f"PDF ({PDF_NAME}) and {REPORT_NAME} (needed to re-check later), so they don't have to look for them.")
RECHECK_HOW = (f"To re-check after changes: call start_recheck with previous_report_path set to this package's "
               f"{REPORT_NAME} on a server with the same GLI_MCP_SIGNING_KEYS and the same MICS document version, "
               "then call build_regulator_package with the new findings, the same scope and that file as "
               "previous_report.")


# --------------------------------------------------------------- validation
def validate(lib: MicsLibrary, findings: list[dict], scope: dict | None,
             third_party_documents: list[dict] | None) -> dict:
    """The GLI finding checks, plus third-party document requests and the documents the user supplied."""
    out = A.validate_findings(lib, findings, scope)
    errors = []
    originals = {}
    for i, f in enumerate(findings or []):
        if isinstance(f, dict) and f.get("requirement_id"):
            originals.setdefault(f["requirement_id"].strip(), (i, f))
    docs = []
    for j, d in enumerate(third_party_documents or []):
        if not isinstance(d, dict) or not (d.get("name") or "").strip():
            errors.append(f"third_party_documents[{j}] needs a 'name'.")
            continue
        covers = d.get("covers") or []
        bad = [c for c in covers if c not in lib.records]
        if bad:
            errors.append(f"third_party_documents[{j}] '{d['name']}' covers unknown requirement ids: {', '.join(bad)}.")
            continue
        docs.append({"id": d.get("id") or f"TP-{j + 1}", "name": d["name"].strip(),
                     "provider": (d.get("provider") or "").strip(), "reference": (d.get("reference") or "").strip(),
                     "date": (d.get("date") or "").strip(), "covers": list(covers),
                     "summary": (d.get("summary") or "").strip()})
    covered: dict[str, list[str]] = {}
    for d in docs:
        for c in d["covers"]:
            covered.setdefault(c, []).append(d["id"])
    outstanding = []
    for f in out["clean_findings"]:
        i, orig = originals.get(f["requirement_id"], (None, {}))
        needed = orig.get("third_party_needed") or []
        if not isinstance(needed, list):
            errors.append(f"#{i} {f['requirement_id']}: third_party_needed must be a list.")
            needed = []
        clean_needed = []
        for n in needed:
            if not isinstance(n, dict) or not (n.get("document") or "").strip():
                errors.append(f"#{i} {f['requirement_id']}: each third_party_needed entry needs a 'document'.")
                continue
            clean_needed.append({"document": n["document"].strip(), "provider": (n.get("provider") or "").strip(),
                                 "reason": (n.get("reason") or "").strip()})
        f["third_party_needed"] = clean_needed
        f["third_party_documents"] = covered.get(f["requirement_id"], [])
        if clean_needed and not f["third_party_documents"]:
            c = lib.citation(f["requirement_id"])
            for n in clean_needed:
                who = f" from {n['provider']}" if n["provider"] else ""
                why = f" ({n['reason']})" if n["reason"] else ""
                outstanding.append({
                    "requirement_id": f["requirement_id"], "clause": c["clause"], **n,
                    "ask_user": f"Please provide {n['document']}{who} for {c['standard']} {c['clause']}{why}. "
                                "Give its file name or location, its date, and which clauses it covers."})
    out.update({"third_party_documents": docs, "outstanding_third_party": outstanding,
                "ok": out["ok"] and not errors, "third_party_errors": errors})
    return out


def require_valid(lib, findings, scope, third_party_documents) -> dict:
    v = validate(lib, findings, scope, third_party_documents)
    if not v["ok"]:
        msgs = [f"#{r['index']} {r.get('requirement_id', '')}: {' '.join(r['errors'])}" for r in v["rejected"][:10]]
        msgs += v["third_party_errors"][:10]
        raise CatalogueError(f"{len(v['rejected']) + len(v['third_party_errors'])} problem(s). Fix them and try again "
                             f"(validate_mics_findings shows all): {'; '.join(msgs)}")
    return v


# ----------------------------------------------------------------- package
def _clip(text: str, n: int) -> str:
    """Shorten text to about n characters at a word boundary, marking the cut."""
    if len(text) <= n:
        return text
    return text[:n].rsplit(" ", 1)[0].rstrip(" ,;:") + " …"


def _cell(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).replace("|", "/").strip()


def _where(f: dict, docs_by_id: dict) -> str:
    parts = [f"{r['type']}: {r['ref']}" for r in f.get("evidence_refs") or []]
    parts += [f"third-party document {d}: {docs_by_id[d]['name']}" + (f" ({docs_by_id[d]['provider']})"
                                                                      if docs_by_id[d]["provider"] else "")
              for d in f.get("third_party_documents") or [] if d in docs_by_id]
    return "; ".join(parts)


def build_package(lib: MicsLibrary, signer: A.Signer, v: dict, scope: dict, product: dict | None,
                  change: dict | None, gli_report: dict | None = None) -> dict:
    findings = v["clean_findings"] + list((change or {}).get("carried") or [])
    by_id = {f["requirement_id"]: f for f in findings}
    docs = v["third_party_documents"]
    docs_by_id = {d["id"]: d for d in docs}
    outstanding = v["outstanding_third_party"]
    sc = A.normalise_scope(lib, scope)
    required = A.expand_scope(lib, scope)
    # Line by line: every record of the documents in scope, informative ones included, in document order.
    lines = [rid for rid, r in sorted(lib.records.items(), key=lambda kv: (kv[1]["standard"], kv[1].get("seq", 0)))
             if r["standard"] in sc["standards"] or rid in required]
    product = product or {}
    rep = A.build_report_json(lib, signer, findings, scope, product, change)
    rep.pop("signature", None)
    rep.update({
        "library": "mics", "disclaimer": MICS_DISCLAIMER,
        "mics_documents": {sid: {"version": lib.standards[sid].version, "jurisdiction": lib.standards[sid].jurisdiction,
                                 "source_sha256": lib.standards[sid].source_sha256,
                                 "records_sha256": lib.standards[sid].records_sha256}
                           for sid in sc["standards"]},
        "third_party_documents": docs, "outstanding_third_party": outstanding,
        "gli_review": _gli_summary(gli_report) if gli_report else None,
    })
    signer.sign(rep)
    rid_, created = rep["report_id"], rep["created_at"]
    juris = sorted({lib.standards[s].jurisdiction for s in sc["standards"]})
    folder = re.sub(r"[^A-Za-z0-9.\-]+", "-",
                    f"regulator-response-{'-'.join(juris)}-{product.get('name', 'product')}-{created[:10]}").strip("-")
    counts = A.counts(findings)
    counts["no_finding_recorded"] = sum(1 for r in required if r not in by_id)

    def change_of(rid):
        return (change or {}).get("changes", {}).get(rid)

    # matrix
    fields = ["document", "clause", "page", "kind", "response", "where_met", "note", "suggested_fix",
              "third_party_needed", "third_party_documents", "change", "regulator_text"]
    rows = []
    for rid in lines:
        r, c, f = lib.records[rid], lib.citation(rid), by_id.get(rid)
        if f:
            resp = READINESS[f["status"]]
        elif r["kind"] == "informative":
            resp = "Informative, no response needed"
        else:
            resp = "No response recorded"
        rows.append({
            "document": r["standard"], "clause": r["ref"], "page": c["page_label"], "kind": r["kind"],
            "response": resp, "where_met": _where(f, docs_by_id) if f else "", "note": (f or {}).get("note") or "",
            "suggested_fix": (f or {}).get("suggested_fix") or "",
            "third_party_needed": "; ".join(n["document"] + (f" ({n['provider']})" if n["provider"] else "")
                                            for n in (f or {}).get("third_party_needed") or []),
            "third_party_documents": ", ".join((f or {}).get("third_party_documents") or []),
            "change": A.CHANGES.get(change_of(rid), "") if change_of(rid) else "", "regulator_text": r["text"],
        })
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields)
    w.writeheader()
    w.writerows(rows)

    head = _header_md(lib, sc, product, rid_, created, change)
    md = [head, "## Line-by-line response\n",
          "| Clause | Page | Response | Where it is met | Note |", "| --- | --- | --- | --- | --- |"]
    md += [f"| {x['clause']} | {x['page']} | {x['response']} | {_cell(x['where_met'])} | {_cell(x['note'])} |"
           for x in rows]

    tp = [head, "## Third-party documents supplied\n"]
    if docs:
        tp += ["| Id | Document | Provider | Reference | Date | Clauses covered |", "| --- | --- | --- | --- | --- | --- |"]
        tp += [f"| {d['id']} | {_cell(d['name'])} | {_cell(d['provider'])} | {_cell(d['reference'])} | {d['date']} | "
               f"{', '.join(lib.records[c]['ref'] for c in d['covers'])} |" for d in docs]
    else:
        tp.append("None supplied.")
    tp.append("\n## Still needed from third parties\n")
    if outstanding:
        tp += ["| Clause | Document | Provider | Why |", "| --- | --- | --- | --- |"]
        tp += [f"| {o['clause']} | {_cell(o['document'])} | {_cell(o['provider'])} | {_cell(o['reason'])} |"
               for o in outstanding]
    else:
        tp.append("Nothing outstanding.")

    openi = [head, "## Open items and remediation plan\n", "Fill in the owner and target date for each item.\n",
             "| Clause | Response | Suggested fix | Owner | Target date |", "| --- | --- | --- | --- | --- |"]
    for rid in lines:
        f = by_id.get(rid)
        if f and f["status"] in A.OPEN_STATUSES:
            openi.append(f"| {lib.records[rid]['ref']} | {READINESS[f['status']]} | "
                         f"{_cell(f.get('suggested_fix') or f.get('note'))} |  |  |")

    files = [("01-response-matrix.csv", buf.getvalue()), ("01-response-matrix.md", "\n".join(md)),
             ("02-third-party-documents.md", "\n".join(tp)), ("03-open-items-and-remediation.md", "\n".join(openi)),
             (REPORT_NAME, json.dumps(rep, indent=1, ensure_ascii=False))]
    names = [PDF_NAME] + [n for n, _ in files]
    pdf, _ = build_pdf(lib, sc, lines, by_id, docs, outstanding, product, rep, change, counts, names)
    out = [{"path": f"{folder}/{PDF_NAME}", "encoding": "base64", "content": base64.b64encode(pdf).decode()}]
    out += [{"path": f"{folder}/{n}", "content": t} for n, t in files]
    return {
        "folder": folder, "report_id": rid_, "created_at": created, "files": out,
        "key_files": key_files(folder), "counts": counts,
        "outstanding_third_party": outstanding,
        "instructions": (f"Save every file into the folder '{folder}' exactly as given (decode {PDF_NAME} from base64 "
                         f"and write it as binary). Keep {REPORT_NAME} unchanged: it is signed. " + TELL_USER
                         + (" Then ask the user for each outstanding third-party document (see "
                            "outstanding_third_party[].ask_user) and rebuild the package once they are supplied."
                            if outstanding else "")),
        "signing": "ephemeral development key (signatures won't verify after a restart)" if signer.ephemeral
        else "server key",
    }


def key_files(folder: str) -> dict:
    return {"regulator_pdf": f"{folder}/{PDF_NAME}", "recheck_report_json": f"{folder}/{REPORT_NAME}",
            "recheck_needs": [f"{REPORT_NAME} from this package, unchanged",
                              "the same signing key (GLI_MCP_SIGNING_KEYS) on the server that runs the re-check",
                              "the same MICS document version in the MICS library", "the same scope"],
            "recheck_how": RECHECK_HOW}


def _gli_summary(rep: dict) -> dict:
    return {"report_id": rep.get("report_id"), "created_at": rep.get("created_at"),
            "signature_verified": rep.get("_verified"), "catalogue": rep.get("catalogue"),
            "counts": rep.get("counts"), "product": rep.get("product"),
            "open_items": [{"requirement_id": f["requirement_id"], "status": f["status"], "note": f.get("note")}
                           for f in rep.get("findings", []) if f["status"] in A.OPEN_STATUSES]}


def _header_md(lib, sc, product, rid_, created, change) -> str:
    lines = ["# Regulator response", "", f"**Disclaimer.** {MICS_DISCLAIMER}", "",
             f"- Product: {product.get('name', 'not given')}",
             f"- Version or commit reviewed: {product.get('version', 'not given')}",
             f"- Report id: `{rid_}` · produced {created}", "- Documents:"]
    for s in sc["standards"]:
        st = lib.standards[s]
        lines.append(f"  - {st.jurisdiction}: {st.title}, version {st.version} ({st.issuer}, {st.date_label} {st.date}); "
                     f"source SHA-256 {st.source_sha256[:16]}…, records SHA-256 {st.records_sha256[:16]}…")
    if change:
        vtxt = "verified" if change["previous_verified"] else "COULD NOT BE VERIFIED"
        lines.append(f"- Built from earlier report {change['previous_report_id']}; its signature {vtxt}.")
    return "\n".join(lines + [""])


# --------------------------------------------------------------------- PDF
def build_pdf(lib, sc, lines, by_id, docs, outstanding, product, rep, change, counts, files) -> tuple[bytes, str]:
    S = _Styles()
    text: list[str] = []
    story: list = []

    def para(t, style=None, keep_breaks=False):
        text.append(_safe(t))
        story.append(_p(t, style or S.body, keep_breaks))

    docs_by_id = {d["id"]: d for d in docs}
    created = rep.get("created_at", "")
    try:
        date_txt = datetime.fromisoformat(created).strftime("%d %B %Y")
    except ValueError:
        date_txt = created
    stds = [lib.standards[s] for s in sc["standards"]]
    juris = ", ".join(sorted({s.jurisdiction for s in stds}))

    # title
    story.append(Spacer(1, 50 * mm))
    para(product.get("name", "Product"), S.title)
    para(f"Regulator response: {juris}", S.sub)
    story.append(Spacer(1, 5 * mm))
    for s in stds:
        para(f"{s.title}, version {s.version}", S.sub)
        if s.issuer:
            para(s.issuer, S.sub)
    story.append(Spacer(1, 5 * mm))
    para(f"Version or commit reviewed: {product.get('version', 'not given')}", S.sub)
    para(f"Response date: {date_txt}", S.sub)
    para(f"Report id: {rep.get('report_id', '')}", S.sub)
    story.append(Spacer(1, 14 * mm))
    para(MICS_DISCLAIMER, S.disc)
    story.append(PageBreak())

    # summary
    para("Summary", S.h1)
    req = sum(1 for rid in lines if lib.records[rid]["kind"] != "informative")
    para(f"The documents below have {len(lines)} clauses: {req} need a response and {len(lines) - req} are "
         "informative (quoted, with no response needed). Every clause is listed in the line-by-line response with "
         "the regulator's text word for word and where it is met.")
    if product.get("description"):
        para(f"What was reviewed: {product['description']}")
    if product.get("scope_note"):
        para(f"Scope of this response: {product['scope_note']}")
    rows = [[_p(h, S.cellb) for h in ("Document", "Version", "Source SHA-256", "Records SHA-256")]]
    for s in stds:
        rows.append([_p(f"{s.jurisdiction}: {s.title}", S.cell), _p(s.version, S.cell),
                     _p(s.source_sha256[:24] + "…", S.cell), _p(s.records_sha256[:24] + "…", S.cell)])
    story.append(_table(rows, [62 * mm, 18 * mm, 49 * mm, 49 * mm]))
    para("The hashes show which processed copy of the regulator's document this response was checked against. The "
         "server re-checks them every time it loads the document.", S.small)
    meaning = {
        "appears_addressed": "Evidence was found that appears to meet the clause.",
        "partial": "Part of the clause appears to be met; the rest needs work.",
        "gap": "Nothing found that meets it yet.",
        "needs_evidence": "Needs a document, inspection or third-party report to judge.",
        "not_applicable": "Doesn't apply (reason given).",
        "not_reviewed": "Not looked at in this response.",
    }
    rows = [[_p("Response", S.cellb), _p("Clauses", S.cellb), _p("What it means", S.cellb)]]
    sts = []
    for k in ORDER:
        rows.append([_badge(k, S), _p(counts.get(k, 0), S.cell), _p(meaning[k], S.cell)])
        text.extend([READINESS[k], meaning[k]])
        sts.append(k)
    if counts.get("no_finding_recorded"):
        rows.append([_p("No response recorded", S.cellb), _p(counts["no_finding_recorded"], S.cell),
                     _p("Needs a response, but the review recorded none.", S.cell)])
        sts.append("")
    story.append(Spacer(1, 3 * mm))
    story.append(_table(rows, [42 * mm, 18 * mm, 118 * mm], status_col=0, statuses=sts))
    para("Third-party documents", S.h2)
    para(f"{len(docs)} supplied; {len(outstanding)} still needed. Both are listed at the end of this report.")
    if change:
        para("Since the previous response", S.h2)
        vtxt = "verified" if change["previous_verified"] else "could not be verified"
        para(f"Compared with report {change['previous_report_id']} ({change['previous_created_at']}). Its signature "
             f"{vtxt}.")
        tally: dict[str, int] = {}
        for k in (change.get("changes") or {}).values():
            tally[k] = tally.get(k, 0) + 1
        rows = [[_p("Change", S.cellb), _p("Clauses", S.cellb)]] + [
            [_p(A.CHANGES[k], S.cell), _p(n, S.cell)] for k, n in sorted(tally.items(), key=lambda kv: -kv[1])]
        story.append(_table(rows, [60 * mm, 25 * mm]))
    story.append(PageBreak())

    # line by line
    para("Line-by-line response", S.h1)
    para("Each clause shows the regulator's text word for word, the response, where it is met (code, configuration, "
         "the operator's documents, or a third party's document) and what is still needed.")
    last_ch = last_sec = None
    for rid in lines:
        r, c, f = lib.records[rid], lib.citation(rid), by_id.get(rid)
        ch = (r.get("chapter") or {})
        sec = (r.get("section") or {})
        if ch.get("number") != last_ch:
            para(f"{ch.get('number', '')} {ch.get('title', '')}".strip(), S.h2)
            last_ch, last_sec = ch.get("number"), None
        if sec.get("id") and sec.get("id") != last_sec:
            para(f"{sec['id']} {sec.get('title', '')}", S.h3)
            last_sec = sec["id"]
        status = f["status"] if f else None
        label = READINESS[status] if f else ("Informative" if r["kind"] == "informative" else "No response recorded")
        head = f"{c['standard'].split('-', 2)[-1]} {r['ref']}" + (f"  {r['title']}" if r.get("title") and
                                                                  r["title"] != "Unnumbered paragraph" else "")
        badge = _badge(status, S) if f else _p(label, S.cellb)
        hdr = Table([[Paragraph(f"<b>{escape(_safe(head))}</b> <font size=7>({escape(c['page_label'])})</font>", S.cell),
                      badge]], colWidths=[140 * mm, 38 * mm],
                    style=TableStyle([("BACKGROUND", (0, 0), (0, 0), SHADE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
                                     + ([("BACKGROUND", (1, 0), (1, 0), COLOURS[status])] if f else [])))
        text.append(_safe(head))
        block = [hdr, _p(r["text"], S.quote, keep_breaks=True)]
        if f:
            where = _where(f, docs_by_id) or "Nothing recorded."
            block += [_p("Where it is met", S.label), _p(where, S.body)]
            if f.get("note"):
                block += [_p("Reviewer's note", S.label), _p(f["note"], S.body)]
            if f.get("suggested_fix"):
                block += [_p("Still needed", S.label), _p(f["suggested_fix"], S.body)]
            for n in f.get("third_party_needed") or []:
                got = f.get("third_party_documents")
                state = "supplied (" + ", ".join(got) + ")" if got else "not yet supplied"
                block.append(_p(f"Third-party document needed: {n['document']}"
                                + (f" from {n['provider']}" if n["provider"] else "") + f", {state}.", S.small))
            ch_ = (change or {}).get("changes", {}).get(rid)
            if ch_:
                block.append(_p(f"Since the previous response: {A.CHANGES[ch_]}", S.small))
            text.extend(["Where it is met", "Reviewer's note", "Still needed", "Third-party document needed: "])
        elif r["kind"] == "informative":
            block.append(_p("Informative clause: quoted for completeness, no response needed.", S.small))
        story.append(KeepTogether(block[:4]))
        story.extend(block[4:])
        story.append(Spacer(1, 3 * mm))
    story.append(PageBreak())

    # third party
    para("Third-party documents", S.h1)
    para("Supplied", S.h2)
    if docs:
        rows = [[_p(h, S.cellb) for h in ("Id", "Document", "Provider", "Reference and date", "Clauses covered")]]
        for d in docs:
            rows.append([_p(d["id"], S.cell), _p(d["name"] + (f". {d['summary']}" if d["summary"] else ""), S.cell),
                         _p(d["provider"], S.cell), _p(" ".join(filter(None, [d["reference"], d["date"]])), S.cell),
                         _p(", ".join(lib.records[x]["ref"] for x in d["covers"]), S.cell)])
        story.append(_table(rows, [14 * mm, 60 * mm, 32 * mm, 36 * mm, 36 * mm]))
    else:
        para("None supplied.")
    para("Still needed", S.h2)
    if outstanding:
        rows = [[_p(h, S.cellb) for h in ("Clause", "Document", "Provider", "Why")]]
        rows += [[_p(o["clause"], S.cell), _p(o["document"], S.cell), _p(o["provider"], S.cell), _p(o["reason"], S.cell)]
                 for o in outstanding]
        story.append(_table(rows, [20 * mm, 60 * mm, 38 * mm, 60 * mm]))
    else:
        para("Nothing outstanding.")

    # open items
    open_ids = [rid for rid in lines if by_id.get(rid) and by_id[rid]["status"] in A.OPEN_STATUSES]
    if open_ids:
        para("Open items and remediation plan", S.h1)
        para("Every clause that does not meet, partly meets or needs evidence. Fill in an owner and a target date.")
        rows = [[_p(h, S.cellb) for h in ("Clause", "Response", "Still needed", "Owner", "Target")]]
        sts = []
        for rid in open_ids:
            f = by_id[rid]
            rows.append([_p(lib.records[rid]["ref"], S.cell), _badge(f["status"], S),
                         _p(f.get("suggested_fix") or f.get("note") or "", S.cell), _p("", S.cell), _p("", S.cell)])
            sts.append(f["status"])
        story.append(_table(rows, [18 * mm, 32 * mm, 88 * mm, 20 * mm, 20 * mm], status_col=1, statuses=sts))

    gli = rep.get("gli_review")
    if gli:
        story.append(PageBreak())
        para("Appendix: GLI readiness review", S.h1)
        vtxt = "verified" if gli.get("signature_verified") else "could not be verified"
        para(f"From GLI review report {gli['report_id']} ({gli['created_at']}); its signature {vtxt}. Standards: "
             + ", ".join(f"{k} v{v}" for k, v in (gli.get("catalogue") or {}).items()) + ".")
        c = gli.get("counts") or {}
        rows = [[_p("Result", S.cellb), _p("Requirements", S.cellb)]]
        rows += [[_badge(k, S), _p(c.get(k, 0), S.cell)] for k in ORDER]
        story.append(_table(rows, [50 * mm, 30 * mm], status_col=0, statuses=ORDER))
        if gli["open_items"]:
            para("Open GLI items", S.h2)
            rows = [[_p(h, S.cellb) for h in ("Requirement", "Result", "Note")]]
            sts = []
            for o in gli["open_items"]:
                rows.append([_p(o["requirement_id"], S.cell), _badge(o["status"], S), _p(_clip(o.get("note") or "", 300), S.cell)])
                sts.append(o["status"])
            story.append(_table(rows, [40 * mm, 32 * mm, 106 * mm], status_col=1, statuses=sts))
        para("The full GLI package, with the GLI text for each item, is a separate set of files.", S.small)

    story.append(PageBreak())
    para("Files in this package, and how to re-check", S.h1)
    para(f"Keep the whole folder. To re-check after changes, give {REPORT_NAME} to the start_recheck tool on a server "
         "that holds the same signing key (GLI_MCP_SIGNING_KEYS) and the same version of the regulator's document; "
         f"the new response then shows what was resolved, what is still open and what regressed. Don't edit "
         f"{REPORT_NAME}: it is signed.")
    rows = [[_p("File", S.cellb)]] + [[_p(n, S.cell)] for n in files]
    story.append(_table(rows, [178 * mm]))
    text.extend(files)

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColorRGB(0.42, 0.45, 0.5)
        canvas.drawCentredString(A4[0] / 2, 10 * mm, _safe(f"{product.get('name', 'Product')} · regulator response "
                                                            f"({juris}) · readiness review, not an approval · page {doc.page}"))
        canvas.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm,
                            bottomMargin=18 * mm, title=_safe(f"{product.get('name', 'Product')} regulator response"),
                            author="GLI Readiness MCP", subject="Readiness response, not an approval")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue(), "\n".join(text)
