"""Local file mode: read findings/reports from files, write the package, refuse paths outside the folder."""
import asyncio
import json

from mcp import Client

from gli_mcp import assessment as A
from gli_mcp.catalogue import Catalogue
from gli_mcp.server import build_server

CAT = Catalogue()
SIGNER = A.Signer("t:secret")
RID = A.expand_scope(CAT, {"standards": ["GLI-19"], "domains": ["code"]})[0]
FINDINGS = [{"requirement_id": RID, "status": "gap", "evidence_refs": [], "note": "missing", "suggested_fix": "add it"}]
SCOPE = {"ids": [RID], "standards": []}


def call(server, name, args):
    async def go():
        async with Client(server) as c:
            r = await c.call_tool(name, args)
            return r.is_error, (r.content[0].text if r.content else "")
    return asyncio.run(go())


def test_local_mode_writes_package_and_rechecks_from_file(tmp_path):
    srv = build_server(CAT, SIGNER, local_workdir=str(tmp_path))
    (tmp_path / "findings.json").write_text(json.dumps({"findings": FINDINGS}))
    err, out = call(srv, "build_submission_package", {"scope": SCOPE, "findings_path": "findings.json",
                                                      "product": {"name": "T"}, "output_dir": "pkg"})
    assert not err, out
    res = json.loads(out)
    assert len(res["written"]) == 10 and "content" not in out
    import os
    pdf = res["key_files"]["presentation_pdf"]
    assert os.path.isabs(pdf) and pdf in res["written"] and open(pdf, "rb").read(5) == b"%PDF-"
    assert os.path.isabs(res["folder"]) and res["key_files"]["recheck_report_json"] in res["written"]
    assert "full path" in res["tell_user"]
    report = [p for p in res["written"] if p.endswith("report.json")][0]
    rel = str(__import__("pathlib").Path(report).relative_to(tmp_path))
    err, out = call(srv, "start_recheck", {"previous_report_path": rel})
    assert not err and json.loads(out)["signature_verified"]


def test_paths_outside_workdir_are_refused(tmp_path):
    srv = build_server(CAT, SIGNER, local_workdir=str(tmp_path / "inner"))
    (tmp_path / "inner").mkdir()
    (tmp_path / "secret.json").write_text("[]")
    err, out = call(srv, "validate_findings", {"findings_path": "../secret.json"})
    assert err and "outside the working folder" in out
    err, out = call(srv, "build_gap_report", {"scope": SCOPE, "findings": FINDINGS, "output_dir": "/etc"})
    assert err and "outside the working folder" in out


def test_hosted_mode_refuses_paths():
    srv = build_server(CAT, SIGNER)
    err, out = call(srv, "validate_findings", {"findings_path": "f.json"})
    assert err and "only available when the server runs locally" in out
