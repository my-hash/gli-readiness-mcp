"""Tests for the ground rules in the design doc."""
import json
import re
from pathlib import Path

import pytest

from gli_mcp import assessment as A
from gli_mcp import reports as R
from gli_mcp.catalogue import Catalogue, CatalogueError, sha256_text

CAT = Catalogue()
SIGNER = A.Signer("test:secret-one")
SCOPE = {"standards": ["GLI-19"], "chapters": {"GLI-19": ["2", "3"]}}


def first(domain, applicability="requirement", std="GLI-19"):
    for rid, a in CAT.annotations.items():
        if a["domain"] == domain and a["applicability"] == applicability and rid.startswith(std + ":"):
            return rid
    raise LookupError(domain)


CODE_ID = first("code")
HW_ID = first("hardware", std="GLI-11")
PROC_ID = first("process")


def f(rid, status="appears_addressed", refs=None, note="checked", fix=None):
    return {"requirement_id": rid, "status": status,
            "evidence_refs": refs if refs is not None else [{"type": "code", "ref": "src/app.py:10-20"}],
            "note": note, "suggested_fix": fix}


# ---------------------------------------------------------------- catalogue
ANNOTATED = {"GLI-11", "GLI-12", "GLI-13", "GLI-14", "GLI-15", "GLI-16", "GLI-17", "GLI-18", "GLI-19", "GLI-20", "GLI-21",
             "GLI-24", "GLI-25", "GLI-26", "GLI-28", "GLI-29", "GLI-31", "GLI-33", "GLI-LGS", "GLI-CMP", "GLI-CSR",
             "GLI-GSF-1", "GLI-GSF-2", "GLI-GSF-3", "GLI-GSF-4", "GLI-GSF-5"}
REFERENCE_ONLY = ("GLI-PC-", "GLI-WI-", "GLI-FM-")  # GLI policies: reference only, no notes


def test_catalogue_loads_everything_and_no_stale_notes():
    annotated = [r for r in CAT.records.values() if r["standard"] in ANNOTATED]
    assert len(annotated) == 2641
    assert len(CAT.annotations) == 2641
    assert not [i for i in CAT.annotations if i.startswith(REFERENCE_ONLY)]
    assert all(r["id"] in CAT.annotations for r in annotated)
    assert not [a for a in CAT.annotations.values() if a["stale"]]


def test_gli_text_is_verbatim_from_source_file():
    root = Path(CAT.dir)
    for std in ("GLI-19", "GLI-GSF-1", "GLI-11"):
        v = json.loads((root / "index.json").read_text())["standards"][std]
        doc = json.loads((root / v["versions"][v["current"]]["file"]).read_text())
        for r in doc["records"][:50]:
            assert CAT.full_record(r["id"])["gli_text"] == r["text"]


def test_interpretation_is_separate_and_labelled():
    rec = CAT.full_record(CODE_ID)
    assert "interpretation" in rec and "Not GLI text" in rec["interpretation"]["label"]
    assert "evidence_needed" not in rec  # interpretation fields never mixed into the GLI part


def test_unknown_requirement_id_is_refused():
    with pytest.raises(CatalogueError):
        CAT.resolve_id("GLI-19:99.99.99")


# ----------------------------------------------------------------- findings
def test_unknown_id_and_bad_status_rejected():
    v = A.validate_findings(CAT, [f("GLI-19:99.1.1"), f(CODE_ID, status="compliant"), f(CODE_ID, status="pass")])
    assert len(v["rejected"]) == 3 and v["accepted"] == 0


def test_appears_addressed_needs_evidence():
    v = A.validate_findings(CAT, [f(CODE_ID, refs=[])])
    assert not v["ok"]


def test_hardware_cannot_appear_addressed_from_code_alone():
    assert not A.validate_findings(CAT, [f(HW_ID)])["ok"]
    assert A.validate_findings(CAT, [f(HW_ID, refs=[{"type": "inspection", "ref": "Cabinet inspection 2026-11"}])])["ok"]
    assert A.validate_findings(CAT, [f(HW_ID, status="needs_evidence", refs=[], note="physical")])["ok"]


def test_process_cannot_appear_addressed_from_code_alone():
    assert not A.validate_findings(CAT, [f(PROC_ID)])["ok"]
    assert A.validate_findings(CAT, [f(PROC_ID, refs=[{"type": "document", "ref": "Change policy v2"}])])["ok"]


def test_gap_needs_a_note_and_duplicates_rejected():
    assert not A.validate_findings(CAT, [f(CODE_ID, status="gap", refs=[], note="")])["ok"]
    v = A.validate_findings(CAT, [f(CODE_ID), f(CODE_ID)])
    assert len(v["rejected"]) == 1


def test_compliance_wording_is_warned():
    v = A.validate_findings(CAT, [f(CODE_ID, note="This is fully compliant")])
    assert v["ok"] and v["warnings"]


def test_build_refuses_invalid_findings():
    with pytest.raises(CatalogueError):
        A.require_valid(CAT, [f("GLI-19:1.0.0")])


# ------------------------------------------------------------------ reports
BANNED = re.compile(r"\b(compliant|compliance achieved|passed|passes|certified)\b", re.I)


def strip_quoted(md, findings):
    """Remove GLI verbatim text and reviewer notes, leaving only template wording."""
    out = md.replace(A.DISCLAIMER, "")
    # Interpretation notes paraphrase the clause's own checks (e.g. "identity checks passed"); not a verdict.
    for a in CAT.annotations.values():
        for e in a["evidence_needed"]:
            out = out.replace(e, "")
    out = "\n".join(l for l in out.split("\n") if not l.startswith(">"))
    for x in findings:
        for k in ("note", "suggested_fix"):
            if x.get(k):
                out = out.replace(x[k], "")
    return out


def sample_findings():
    ids = A.expand_scope(CAT, SCOPE)
    st = ["gap", "partial", "appears_addressed", "needs_evidence", "not_applicable"]
    fs = []
    for i, rid in enumerate(ids[:25]):
        s = st[i % len(st)]
        dom = (CAT.annotations.get(rid) or {}).get("domain")
        refs = [{"type": "code", "ref": f"src/m{i}.py:1"}] + (
            [{"type": "document", "ref": "Ops manual"}] if dom in ("process", "hardware", "mixed") else [])
        fs.append(f(rid, s, refs if s in ("appears_addressed", "partial") else [], note=f"note {i}",
                    fix=f"fix {i}" if s in ("gap", "partial") else None))
    return fs


def test_gap_report_has_disclaimer_mics_and_no_verdict_words():
    fs = A.require_valid(CAT, sample_findings())
    b = R.Bundle(CAT, fs, SCOPE, {"name": "Demo", "version": "1.0"}, None)
    md = R.gap_report(b, "id", "now")
    assert A.DISCLAIMER in md and "MICS" in md
    assert not BANNED.search(strip_quoted(md, fs))


def test_submission_package_files_and_signature():
    fs = A.require_valid(CAT, sample_findings())
    b = R.Bundle(CAT, fs, SCOPE, {"name": "Demo", "version": "1.0"}, None)
    pkg = R.submission_package(b, SIGNER, [])
    names = [p["path"].split("/")[-1] for p in pkg["files"]]
    assert names == ["00-readiness-report.pdf", "01-cover-summary.md", "02-traceability-matrix.csv", "02-traceability-matrix.md",
                     "03-gap-report-and-remediation.md", "04-evidence-index.md", "04-evidence-index.csv",
                     "05-recheck-history.md", "06-outside-this-review.md", "report.json"]
    rep = json.loads(pkg["files"][-1]["content"])
    assert SIGNER.verify(rep)[0]
    for p in pkg["files"]:
        if p["path"].endswith(".md"):
            assert not BANNED.search(strip_quoted(p["content"], fs)), p["path"]
    pdf = pkg["files"][0]
    assert pdf["encoding"] == "base64" and __import__("base64").b64decode(pdf["content"])[:5] == b"%PDF-"
    assert pkg["key_files"]["presentation_pdf"].endswith("/00-readiness-report.pdf")
    assert pkg["key_files"]["recheck_report_json"].endswith("/report.json")
    assert "full path" in pkg["instructions"]


def test_pdf_wording_disclaimer_and_open_items():
    from gli_mcp.pdf_report import READINESS, build_pdf
    fs = A.require_valid(CAT, sample_findings())
    b = R.Bundle(CAT, fs, SCOPE, {"name": "Demo", "version": "1.0"}, None)
    rep = A.build_report_json(CAT, SIGNER, b.findings, b.scope, b.product, None)
    data, text = build_pdf(b, rep, ["00-readiness-report.pdf", "report.json"])
    assert data[:5] == b"%PDF-" and len(data) > 2000
    assert A.DISCLAIMER in text
    assert "MICS" in text and "report.json" in text and "start_recheck" in text
    assert not BANNED.search(strip_quoted(text, fs))
    assert not BANNED.search(" ".join(READINESS.values()))


# ------------------------------------------------------------------ re-check
def make_report(findings, signer=SIGNER):
    fs = A.require_valid(CAT, findings)
    b = R.Bundle(CAT, fs, SCOPE, {"name": "Demo", "version": "1"}, None)
    return A.build_report_json(CAT, signer, b.findings, b.scope, b.product, None)


def test_tampered_or_foreign_report_is_not_verified():
    rep = make_report(sample_findings())
    assert SIGNER.verify(rep)[0]
    t = json.loads(json.dumps(rep))
    t["findings"][0]["status"] = "appears_addressed"
    assert not SIGNER.verify(t)[0]
    assert not A.Signer("other:secret-two").verify(rep)[0]
    r = A.start_recheck(CAT, SIGNER, json.dumps(t))
    assert r["signature_verified"] is False and r["warning"]


def test_recheck_change_labels():
    ids = A.expand_scope(CAT, {"standards": ["GLI-19"], "domains": ["code"]})[:7]
    code = [{"type": "code", "ref": "x.py:1"}]
    before = [f(ids[0], "gap", [], "missing"), f(ids[1], "gap", [], "missing"), f(ids[2], "appears_addressed", code),
              f(ids[3], "partial", code, "half"), f(ids[4], "appears_addressed", code), f(ids[5], "gap", [], "missing")]
    rep = make_report(before)
    start = A.start_recheck(CAT, SIGNER, json.dumps(rep), mode="open_only")
    assert A.start_recheck(CAT, SIGNER, rep)["total_items"] == 6  # default "all"
    assert start["signature_verified"]
    assert {i["requirement_id"] for i in start["items_to_recheck"]} == {ids[0], ids[1], ids[3], ids[5]}
    after = A.require_valid(CAT, [f(ids[0], "appears_addressed", code), f(ids[1], "partial", code, "half"),
                                  f(ids[2], "gap", [], "broke"), f(ids[3], "partial", code, "half"),
                                  f(ids[6], "gap", [], "new")])
    ch = A.compute_changes(CAT, SIGNER, after, rep)["changes"]
    assert ch[ids[0]] == "resolved"
    assert ch[ids[1]] == "improved"
    assert ch[ids[2]] == "regressed"
    assert ch[ids[3]] == "still_open"
    assert ch[ids[4]] == "not_rechecked"
    assert ch[ids[5]] == "not_rechecked"
    assert ch[ids[6]] == "new_in_scope"


def test_chain_keeps_history_and_carried_items():
    ids = A.expand_scope(CAT, {"standards": ["GLI-19"], "domains": ["code"]})[:2]
    code = [{"type": "code", "ref": "x.py:1"}]
    r1 = make_report([f(ids[0], "gap", [], "m"), f(ids[1], "appears_addressed", code)])
    new = A.require_valid(CAT, [f(ids[0], "appears_addressed", code)])
    ch = A.compute_changes(CAT, SIGNER, new, r1)
    b = R.Bundle(CAT, new, SCOPE, {"name": "Demo"}, ch)
    r2 = A.build_report_json(CAT, SIGNER, b.findings, b.scope, b.product, ch)
    assert r2["previous_report_id"] == r1["report_id"] and len(r2["history"]) == 1
    carried = [x for x in r2["findings"] if x.get("carried_over")]
    assert [x["requirement_id"] for x in carried] == [ids[1]]
    ch3 = A.compute_changes(CAT, SIGNER, new, r2)
    assert len(ch3["history"]) == 2


def test_clause_changed_is_flagged():
    rid = A.expand_scope(CAT, {"standards": ["GLI-19"], "domains": ["code"]})[0]
    rep = make_report([f(rid, "appears_addressed")])
    rep["findings"][0]["gli_text_sha256"] = sha256_text("older wording")
    SIGNER.sign(rep)
    start = A.start_recheck(CAT, SIGNER, rep)
    assert start["clauses_changed"] == [rid] and start["items_to_recheck"][0]["clause_changed_since_previous_report"]


# --------------------------------------------------------------------- scope
def test_scope_suggestions_cite_real_clauses():
    comps = [r["component"] for r in A.SCOPE_RULES]
    s = A.suggest_scope(CAT, comps, None, "GIG1")
    assert s["suggestion_only"] and not s["unknown_components"]
    assert {r["standard"] for r in A.SCOPE_RULES if r["standard"] in CAT.standards} <= {x["standard"] for x in s["standards"]}
    assert not any(x["standard"].startswith(("GLI-PC-", "GLI-WI-", "GLI-FM-")) for x in s["standards"])
    for std in s["standards"]:
        assert std["basis"], std["standard"]
        for b in std["basis"]:
            assert CAT.records[b["id"]]["text"] == b["gli_text"]


def test_gig_filter_is_cumulative():
    g1 = A.expand_scope(CAT, {"standards": ["GLI-GSF-1"], "max_gig": "GIG1"})
    g3 = A.expand_scope(CAT, {"standards": ["GLI-GSF-1"], "max_gig": "GIG3"})
    assert set(g1) < set(g3)
    assert all(CAT.records[i].get("applies_to_gig") in (None, "GIG1") for i in g1)


# ---------------------------------------------------------------------- HTTP
def test_api_key_required_when_configured(monkeypatch):
    from starlette.testclient import TestClient
    from gli_mcp import server
    monkeypatch.setenv("GLI_MCP_API_KEYS", "k1")
    with TestClient(server.create_app()) as c:
        assert c.get("/healthz").status_code == 200
        assert c.post("/mcp", json={}).status_code == 401
        assert c.post("/mcp", json={}, headers={"Authorization": "Bearer nope"}).status_code == 401
        assert c.post("/mcp", json={}, headers={"Authorization": "Bearer k1"}).status_code != 401


def test_title_only_cis_rows_quote_the_cis_wording_labelled():
    rid = next(i for i, r in CAT.records.items() if r["ref"].startswith("CIS-") and not r["text"].strip()
               and r["ref"] in CAT.cis)
    parts = CAT.wording(rid)
    assert parts[0][0] == "GLI text:" and "title only" in parts[0][1]
    assert "not GLI text" in parts[1][0] and parts[1][1] == CAT.cis[CAT.records[rid]["ref"]]["text"]
    fs = A.require_valid(CAT, [f(rid, "gap", [], "missing", "add it")])
    b = R.Bundle(CAT, fs, {"ids": [rid], "standards": []}, {"name": "Demo"}, None)
    assert parts[1][1].split("\n")[0] in R.gap_report(b, "id", "now")
