"""End-to-end run over HTTP: v1 review -> package -> re-check of v2 -> package; compare with expected."""
import asyncio, base64, json, os, sys
from pathlib import Path
from mcp import Client

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
URL = sys.argv[1]
OUT = ROOT / "output"


def data(r):
    if r.is_error:
        raise SystemExit("TOOL ERROR: " + r.content[0].text)
    return json.loads(r.content[0].text)


def save(pkg, sub):
    for f in pkg["files"]:
        p = OUT / sub / Path(f["path"]).name
        p.parent.mkdir(parents=True, exist_ok=True)
        if f.get("encoding") == "base64":
            p.write_bytes(base64.b64decode(f["content"]))
        else:
            p.write_text(f["content"])
    print(f"saved {sub}:", OUT / sub, "| PDF:", OUT / sub / "00-readiness-report.pdf")


async def main():
    exp1 = json.loads((ROOT / "expected/expected_findings.json").read_text())
    exp2 = json.loads((ROOT / "expected/expected_findings_v2.json").read_text())
    product = {"name": "Sample casino", "version": "v1", "reviewed_by": "Claude (test run)", "ai_client": "MCP test client"}
    async with Client(URL) as c:
        scope_s = data(await c.call_tool("suggest_scope", {"components": ["interactive_gaming"], "online": True}))
        print("suggested:", [s["standard"] for s in scope_s["standards"]])
        scope = exp1["scope"]
        cl = data(await c.call_tool("build_checklist", {"scope": scope, "limit": 60}))
        print("checklist items:", cl["total"])
        f1 = json.loads((HERE / "findings_v1.json").read_text())
        v = data(await c.call_tool("validate_findings", {"findings": f1, "scope": scope}))
        print("validate v1:", v["accepted"], "accepted,", len(v["rejected"]), "rejected,", v["warnings"])
        pkg1 = data(await c.call_tool("build_submission_package", {"findings": f1, "scope": scope, "product": product}))
        save(pkg1, "v1")
        rep1 = next(f["content"] for f in pkg1["files"] if f["path"].endswith("report.json"))

        rc = data(await c.call_tool("start_recheck", {"previous_report": rep1, "mode": "all"}))
        print("recheck: verified", rc["signature_verified"], "items", len(rc["items_to_recheck"]))
        rc_open = data(await c.call_tool("start_recheck", {"previous_report": rep1, "mode": "open_only"}))
        print("recheck open_only items:", len(rc_open["items_to_recheck"]))
        tampered = json.loads(rep1); tampered["findings"][0]["status"] = "appears_addressed"
        rt = data(await c.call_tool("start_recheck", {"previous_report": json.dumps(tampered)}))
        print("tampered report verified?", rt["signature_verified"], "-", rt["signature_message"])

        f2 = json.loads((HERE / "findings_v2.json").read_text())
        pkg2 = data(await c.call_tool("build_submission_package", {
            "findings": f2, "scope": scope, "product": {**product, "version": "v2"}, "previous_report": rep1}))
        save(pkg2, "v2")
        rep2 = json.loads(next(f["content"] for f in pkg2["files"] if f["path"].endswith("report.json")))

    ok = True
    got1 = {f["requirement_id"]: f["status"] for f in json.loads(rep1)["findings"]}
    print("\nv1 status check")
    for rid, e in exp1["expected"].items():
        m = got1.get(rid) == e["status"]; ok &= m
        print(f"  {'OK ' if m else 'BAD'} {rid:16} expected {e['status']:18} got {got1.get(rid)}")
    got2 = {f["requirement_id"]: (f["status"], f.get("change")) for f in rep2["findings"]}
    print("\nv2 status + change check")
    for rid, e in exp2["expected"].items():
        g = got2.get(rid, (None, None)); m = g == (e["status"], e["change"]); ok &= m
        print(f"  {'OK ' if m else 'BAD'} {rid:16} expected {e['status']}/{e['change']:14} got {g[0]}/{g[1]}")
    print("\nchain:", rep2["previous_report_id"] == json.loads(rep1)["report_id"], "history", len(rep2["history"]))
    print("package files:", [Path(f["path"]).name for f in pkg2["files"]])
    print("sizes (KB):", {Path(f["path"]).name: round(len(f["content"]) / 1024, 1) for f in pkg2["files"]})
    print("\nRESULT:", "ALL MATCH" if ok else "MISMATCHES")


asyncio.run(main())
