"""Jurisdictional MICS: import (text layer and OCR), hashing, call-time loading, third-party requests, the
regulator package and re-check. Uses a made-up "Exampleland" document generated here, never a real regulator's."""
import asyncio
import base64
import csv
import io
import json
import re
import shutil
from pathlib import Path

import pytest
from mcp import Client
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from gli_mcp import assessment as A
from gli_mcp import mics_reports as MR
from gli_mcp.catalogue import Catalogue
from gli_mcp.mics import load_mics
from gli_mcp.mics_import import import_mics
from gli_mcp.server import build_server

CAT = Catalogue()
SIGNER = A.Signer("t:secret")
BANNED = re.compile(r"\b(compliant|compliance achieved|passed|passes|certified)\b", re.IGNORECASE)

PAGES = [
    ["EXAMPLELAND GAMING AUTHORITY", "SAMPLE SYSTEM STANDARD", "VERSION 1.0"],
    ["1 INTRODUCTION", "1.1 Purpose", "This sample describes made-up requirements for testing only.",
     "2 SYSTEM REQUIREMENTS", "2.1 Access", "1. The system shall lock an account after five failed logins.",
     "2. All logins shall be recorded in an audit trail, including:", "a. User id;", "b. Date and time; and",
     "c. Result.", "3. Passwords shall be stored in a non-reversible form.", "2.2 Hosting",
     "1. The computer room shall have controlled physical access.", "",
     "Remote access shall be approved by the authority."],
    ["3 GLOSSARY", "Term Description", "Audit trail A record of events"],
]


def make_pdf(path):
    c = canvas.Canvas(str(path), pagesize=A4)
    for n, lines in enumerate(PAGES, start=1):
        c.setFont("Helvetica", 9)
        c.drawString(72, 800, "Exampleland Gaming Authority - running header")
        y = 760
        for line in lines:
            if not line:  # paragraph gap, as in a real layout
                y -= 14
                continue
            c.setFont("Helvetica", 11)
            c.drawString(90 if re.match(r"^[a-c]\.", line) else 72, y, line)
            y -= 22
        c.setFont("Helvetica", 9)
        c.drawString(72, 40, f"Sample System Standard Version 1.0 Page {n} of {len(PAGES)}")
        c.showPage()
    c.save()


@pytest.fixture()
def library(tmp_path):
    pdf = tmp_path / "exampleland.pdf"
    make_pdf(pdf)
    lib_dir = tmp_path / "mics"
    res = import_mics(pdf, lib_dir, "Exampleland", "SYS", "Sample System Standard", "1.0", issuer="EGA",
                      skip_pages=[1], stop_heading="GLOSSARY", informative_chapters=["1"])
    return tmp_path, lib_dir, res


def call(server, name, args):
    async def go():
        async with Client(server) as c:
            r = await c.call_tool(name, args)
            return r.is_error, (r.content[0].text if r.content else "")
    return asyncio.run(go())


def test_import_is_word_for_word_and_hashed(library):
    _, lib_dir, res = library
    assert res["method"] == "text-layer" and res["missing_words"] == {} and res["added_words"] == {}
    lib = load_mics(lib_dir)
    assert not lib.rejected
    r = lib.records
    assert r["MICS-EXAMPLELAND-SYS:2.1.1"]["text"] == "The system shall lock an account after five failed logins."
    assert r["MICS-EXAMPLELAND-SYS:2.1.2"]["text"] == ("All logins shall be recorded in an audit trail, including:\n"
                                                     "a. User id;\nb. Date and time; and\nc. Result.")
    assert r["MICS-EXAMPLELAND-SYS:2.2-P1"]["text"] == "Remote access shall be approved by the authority."
    assert r["MICS-EXAMPLELAND-SYS:1.1"]["kind"] == "informative"
    assert not any("running header" in x["text"] or "Page 2 of" in x["text"] for x in r.values())
    assert all(x["jurisdiction"] == "Exampleland" for x in r.values())
    assert lib.normalise_standard("Exampleland SYS") == "MICS-EXAMPLELAND-SYS"


def test_edited_document_is_refused_at_call_time(library):
    _, lib_dir, _ = library
    f = next(lib_dir.glob("*/*/1.0.json"))
    doc = json.loads(f.read_text())
    doc["records"][1]["text"] = doc["records"][1]["text"].replace("five", "fifty")
    f.write_text(json.dumps(doc))
    lib = load_mics(lib_dir)  # reloads because the file changed
    assert not lib.standards and "SHA-256" in lib.rejected[0]["reason"]


def test_corrections_must_match_exactly(library, tmp_path):
    pdf = tmp_path / "exampleland.pdf"
    with pytest.raises(ValueError, match="matched 0 times"):
        import_mics(pdf, tmp_path / "m2", "Exampleland", "SYS", "t", "1.0", skip_pages=[1],
                    corrections=[{"page": 2, "find": "not there", "replace": "x", "reason": "test"}])
    res = import_mics(pdf, tmp_path / "m3", "Exampleland", "SYS", "t", "1.0", skip_pages=[1], stop_heading="GLOSSARY",
                      corrections=[{"page": 2, "find": "five failed", "replace": "5 failed", "reason": "test"}])
    doc = json.loads(Path(res["file"]).read_text())
    assert doc["extraction"]["corrections"][0]["reason"] == "test"


def test_third_party_requests_and_regulator_package(library):
    _, lib_dir, _ = library
    lib = load_mics(lib_dir)
    scope = {"standards": ["MICS-EXAMPLELAND-SYS"]}
    findings = [
        {"requirement_id": "MICS-EXAMPLELAND-SYS:2.1.1", "status": "gap", "evidence_refs": [],
         "note": "No lockout.", "suggested_fix": "Lock after five failures."},
        {"requirement_id": "MICS-EXAMPLELAND-SYS:2.1.3", "status": "appears_addressed",
         "evidence_refs": [{"type": "code", "ref": "auth.py:10"}], "note": "scrypt hashes."},
        {"requirement_id": "MICS-EXAMPLELAND-SYS:2.2.1", "status": "needs_evidence", "evidence_refs": [],
         "note": "Hosted by a provider.", "third_party_needed": [{"document": "Access control attestation",
                                                                  "provider": "Hosting provider"}]},
        {"requirement_id": "MICS-EXAMPLELAND-SYS:2.2-P1", "status": "needs_evidence", "evidence_refs": [],
         "note": "Approval letter needed.", "third_party_needed": [{"document": "Authority approval letter"}]},
    ]
    supplied = [{"name": "Authority approval letter 2026", "provider": "EGA",
                 "covers": ["MICS-EXAMPLELAND-SYS:2.2-P1"]}]
    v = MR.validate(lib, findings, scope, supplied)
    assert v["ok"] and [o["requirement_id"] for o in v["outstanding_third_party"]] == ["MICS-EXAMPLELAND-SYS:2.2.1"]
    assert "Please provide Access control attestation from Hosting provider" in v["outstanding_third_party"][0]["ask_user"]
    bad = MR.validate(lib, findings, scope, [{"name": "x", "covers": ["MICS-EXAMPLELAND-SYS:9.9"]}])
    assert not bad["ok"]

    pkg = MR.build_package(lib, SIGNER, v, scope, {"name": "Demo", "version": "1", "description": "A demo system",
                                                     "scope_note": "Only the host side"}, None)
    names = [f["path"].split("/")[-1] for f in pkg["files"]]
    assert names == [MR.PDF_NAME, "01-response-matrix.csv", "01-response-matrix.md", "02-third-party-documents.md",
                     "03-open-items-and-remediation.md", MR.REPORT_NAME]
    assert base64.b64decode(pkg["files"][0]["content"])[:5] == b"%PDF-"
    rep = json.loads(pkg["files"][-1]["content"])
    assert SIGNER.verify(rep)[0] and rep["library"] == "mics"
    assert rep["mics_documents"]["MICS-EXAMPLELAND-SYS"]["records_sha256"] == lib.standards["MICS-EXAMPLELAND-SYS"].records_sha256
    matrix = pkg["files"][1]["content"]
    assert len(list(csv.DictReader(io.StringIO(matrix)))) == len(lib.records)  # every clause has a line, informative ones included
    assert "Informative, no response needed" in matrix and "third-party document TP-1" in matrix
    for f in pkg["files"][2:5]:
        txt = f["content"]
        for x in findings:
            txt = txt.replace(x["note"], "").replace(x.get("suggested_fix") or "", "")
        assert not BANNED.search(txt.replace(MR.MICS_DISCLAIMER, "")), f["path"]
    assert "full path" in pkg["instructions"] and "outstanding" in pkg["instructions"]


def test_pdf_template_wording(library):
    _, lib_dir, _ = library
    lib = load_mics(lib_dir)
    scope = {"standards": ["MICS-EXAMPLELAND-SYS"]}
    v = MR.validate(lib, [{"requirement_id": "MICS-EXAMPLELAND-SYS:2.1.1", "status": "gap", "evidence_refs": [],
                           "note": "n"}], scope, [])
    sc = A.normalise_scope(lib, scope)
    by_id = {f["requirement_id"]: f for f in v["clean_findings"]}
    _, text = MR.build_pdf(lib, sc, list(lib.records), by_id, [], [],
                           {"name": "Demo", "description": "A demo system", "scope_note": "Only the host side"},
                           {"report_id": "x"}, None, A.counts(v["clean_findings"]), ["a"])
    assert MR.MICS_DISCLAIMER in text
    assert "What was reviewed: A demo system" in text and "Scope of this response: Only the host side" in text
    assert MR._clip("one two three", 7) == "one …" and MR._clip("short", 10) == "short"
    assert not BANNED.search(text.replace(MR.MICS_DISCLAIMER, ""))


def test_server_tools_end_to_end(library):
    tmp, lib_dir, _ = library
    srv = build_server(CAT, SIGNER, local_workdir=str(tmp), mics_directory=str(lib_dir))
    err, out = call(srv, "list_mics", {})
    assert not err and json.loads(out)["documents"][0]["hash_check"] == "passed"
    err, out = call(srv, "mics_checklist", {"jurisdiction": "Exampleland"})
    items = json.loads(out)["items"]
    assert not err and all("regulator_text" in i for i in items) and "1.1" not in [i["clause"] for i in items]
    f = [{"requirement_id": "MICS-EXAMPLELAND-SYS:2.1.1", "status": "gap", "evidence_refs": [], "note": "none"}]
    (tmp / "f.json").write_text(json.dumps(f))
    err, out = call(srv, "build_regulator_package", {"scope": {"standards": ["Exampleland SYS"]},
                                                     "findings_path": "f.json", "output_dir": "out"})
    assert not err, out
    res = json.loads(out)
    assert len(res["written"]) == 6 and res["key_files"]["regulator_pdf"] in res["written"]
    assert Path(res["key_files"]["regulator_pdf"]).read_bytes()[:5] == b"%PDF-"
    rel = res["key_files"]["recheck_report_json"].replace(str(tmp) + "/", "")
    err, out = call(srv, "start_recheck", {"previous_report_path": rel})
    rc = json.loads(out)
    assert not err and rc["signature_verified"] and "regulator_text" in rc["items_to_recheck"][0]
    # GLI scope can't be passed as MICS, and hosted mode can't ingest
    err, out = call(srv, "build_regulator_package", {"scope": {"standards": ["GLI-19"]}, "findings": f})
    assert err
    err, out = call(build_server(CAT, SIGNER, mics_directory=str(lib_dir)), "ingest_mics",
                    {"pdf_path": "x.pdf", "jurisdiction": "X", "document_id": "Y", "title": "t", "version": "1"})
    assert err and "locally" in out


@pytest.mark.skipif(not (shutil.which("tesseract") and shutil.which("pdftoppm")), reason="tesseract not installed")
def test_scanned_pdf_goes_through_ocr(tmp_path):
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("L", (1240, 1754), 255)
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 30)
    except OSError:
        pytest.skip("no TrueType font for the scan fixture")
    for i, line in enumerate(["2 SYSTEM REQUIREMENTS", "2.1 Access",
                              "1. The system shall record every login attempt."]):
        d.text((120, 200 + i * 60), line, fill=0, font=font)
    pdf = tmp_path / "scan.pdf"
    img.save(pdf, "PDF", resolution=150)
    res = import_mics(pdf, tmp_path / "lib", "Exampleland", "SCAN", "Scan", "1.0")
    assert res["method"] == "ocr-tesseract"
    lib = load_mics(tmp_path / "lib")
    assert lib.records["MICS-EXAMPLELAND-SCAN:2.1.1"]["text"] == "The system shall record every login attempt."
