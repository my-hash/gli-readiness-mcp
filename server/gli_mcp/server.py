"""GLI readiness MCP server.

Read-only library of GLI requirements plus a report builder. The server never reads user code and
stores nothing between calls: the user's AI client sends findings, and earlier results come back
as a signed report.json.
"""
from __future__ import annotations

import base64
import functools
import hmac
import json
import logging
import os
import time
from pathlib import Path
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations
from pydantic import Field

from . import assessment as A
from . import reports as R
from .catalogue import Catalogue, CatalogueError

log = logging.getLogger("gli_mcp")

INSTRUCTIONS = f"""GLI readiness MCP: look up GLI gaming standards and build readiness reports.
This helps prepare for a GLI audit. It is NOT GLI certification and never decides pass or fail.
Jurisdictional MICS are not covered.

Typical review:
1. suggest_scope -> show the user and get them to confirm the standards.
2. build_checklist (page through with offset) -> read the user's code/documents for each requirement.
3. Record one finding per requirement; validate_findings; fix rejections.
4. build_gap_report, build_evidence_pack, or build_submission_package (the full package to submit to GLI).
Re-check: if the user gives an earlier report.json, call start_recheck with it, re-examine the items,
then pass previous_report to build_gap_report / build_submission_package.

Local mode (server running on the user's machine): for big reviews, write findings to a JSON file and pass
findings_path; pass previous_report_path for an earlier report.json; pass output_dir to have the server write
the files itself. Paths must be inside the server's working folder.

Always quote GLI text exactly as returned (gli_text). The 'interpretation' block is Claude's interpretation,
not GLI text; say so if you use it. Never describe anything as compliant, passed or certified."""

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
BUILD = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=False, open_world_hint=False)

Findings = Annotated[list[dict[str, Any]] | None, Field(description=(
    "One object per requirement: {requirement_id, status (appears_addressed|partial|gap|needs_evidence|"
    "not_applicable|not_reviewed), evidence_refs: [{type: code|config|document|inspection|report|test|other, ref}], "
    "note, suggested_fix?}"))]
Scope = Annotated[dict[str, Any], Field(description=(
    "Confirmed scope: {standards: ['GLI-19', ...], chapters?: {'GLI-19': ['2','3']}, ids?: [...], exclude_ids?: [...], "
    "max_gig?: 'GIG1'|'GIG2'|'GIG3', domains?: ['code','process',...], include_informative?: false}"))]
Product = Annotated[dict[str, Any] | None, Field(description=(
    "{name, version (version or commit reviewed), reviewed_by?, ai_client?}"))]
PreviousReport = Annotated[str | dict[str, Any] | None, Field(description=(
    "Optional: the full contents of an earlier report.json from this MCP, to show what changed."))]

FindingsPath = Annotated[str | None, Field(description=(
    "Local mode only: path to a JSON file holding the findings list (or {findings: [...]}), instead of findings"))]
PrevPath = Annotated[str | None, Field(description="Local mode only: path to an earlier report.json")]
OutDir = Annotated[str | None, Field(description=(
    "Local mode only: folder to write the files into. Then only paths and counts are returned"))]


def build_server(catalogue: Catalogue | None = None, signer: A.Signer | None = None,
                 local_workdir: str | None = None) -> MCPServer:
    """local_workdir: enables file paths (local mode), limited to this folder."""
    cat = catalogue or Catalogue()
    workdir = Path(local_workdir).resolve() if local_workdir else None
    sig = signer or A.Signer()
    mcp = MCPServer(name="gli-readiness", title="GLI readiness", instructions=INSTRUCTIONS, version="0.1.0")

    def tool(annotations=READ_ONLY):
        def wrap(fn):
            @functools.wraps(fn)
            def inner(*a, **kw):
                t = time.monotonic()
                try:
                    return fn(*a, **kw)
                except CatalogueError as e:
                    raise ToolError(str(e)) from None
                finally:
                    # Log the tool name and timing only, never the request contents.
                    log.info("tool=%s ms=%d", fn.__name__, (time.monotonic() - t) * 1000)
            return mcp.tool(annotations=annotations)(inner)
        return wrap

    # ----------------------------------------------------------- look up
    @tool()
    def list_standards() -> dict:
        """List the GLI standards loaded, their versions and dates, and what is not covered."""
        return {
            "standards": [{"id": s.id, "title": s.title, "version": s.version, "date": s.date,
                           "date_label": s.date_label, "records": len(s.records), "glossary_terms": len(s.glossary)}
                          for s in cat.standards.values()],
            "cis_controls": cat.cis_meta or None,
            "not_covered": ["Jurisdictional MICS (Minimum Internal Control Standards)",
                            "External standards named by GLI clauses (ISO/IEC, FIPS, OWASP, PCI DSS and others): "
                            "named where cited, but their text is not in the catalogue"],
            "disclaimer": A.DISCLAIMER,
        }

    @tool()
    def search_requirements(
        query: Annotated[str, Field(description="Words to search for, e.g. 'RNG seeding' or 'session timeout'")] = "",
        standards: Annotated[list[str] | None, Field(description="Limit to these standards, e.g. ['GLI-19']")] = None,
        domain: Literal["code", "hardware", "process", "mixed", "n/a"] | None = None,
        applicability: Literal["requirement", "conditional", "informative"] | None = None,
        verification: Literal["code_review", "functional_test", "configuration_review", "hardware_inspection",
                              "documentation_review", "process_audit", "report_review"] | None = None,
        max_gig: Literal["GIG1", "GIG2", "GIG3"] | None = None,
        chapter: Annotated[str | None, Field(description="Chapter number, e.g. '2' or 'A'")] = None,
        normative_only: bool = False,
        limit: Annotated[int, Field(ge=1, le=50)] = 20,
        offset: Annotated[int, Field(ge=0)] = 0,
    ) -> dict:
        """Search GLI requirements by words and filters. Returns short hits; use get_requirement for the full text.
        domain/applicability/verification filters use Claude's interpretation notes."""
        ids, total = cat.search(query, standards, domain, applicability, verification, max_gig, chapter,
                                normative_only, limit, offset)
        hits = []
        for i in ids:
            r = cat.records[i]
            a = cat.annotations.get(i) or {}
            text = r["text"] or (cat.cis.get(r["ref"], {}).get("text", "") if r["ref"].startswith("CIS-") else "")
            hits.append({**cat.citation(i), "snippet": text[:240] + ("…" if len(text) > 240 else ""),
                         "domain_interpretation": a.get("domain")})
        return {"total": total, "offset": offset, "hits": hits,
                "next_offset": offset + limit if offset + limit < total else None}

    @tool()
    def get_requirement(
        requirement_id: Annotated[str | None, Field(description="e.g. 'GLI-19:6.5.8' or 'GLI-GSF-1:CIS-4.1'")] = None,
        standard: Annotated[str | None, Field(description="Standard, if not giving requirement_id")] = None,
        clause: Annotated[str | None, Field(description="GLI clause number, if not giving requirement_id")] = None,
        include_interpretation: bool = True,
    ) -> dict:
        """Get one requirement: verbatim GLI text, page, section and version, external standards it names,
        the full CIS safeguard text for GSF-1 CIS controls, and (separately labelled) Claude's interpretation."""
        rid = cat.resolve_id(requirement_id, standard, clause)
        return cat.full_record(rid, include_interpretation)

    @tool()
    def get_glossary_term(term: str, standard: str | None = None) -> dict:
        """Look up a defined term in the GLI glossaries, word for word, with the standard and version."""
        hits = cat.glossary(term, standard)
        return {"term": term, "definitions": hits,
                "note": None if hits else "No glossary entry found. GLI-18 and GLI-29 have no glossary."}

    @tool()
    def compare_versions(standard: str, from_version: str, to_version: str) -> dict:
        """Show what changed between two loaded versions of a standard (added, removed, changed records)."""
        std = cat.normalise_standard(standard)
        path = cat.dir / std / f"diff-{from_version}-to-{to_version}.json"
        if not path.exists():
            return {"standard": std, "available_versions": cat.standards[std].versions,
                    "message": f"No comparison between {from_version} and {to_version} is loaded. "
                               f"Only these versions are loaded: {', '.join(cat.standards[std].versions)}."}
        return json.loads(path.read_text())

    # ------------------------------------------------------------- scope
    @tool()
    def suggest_scope(
        components: Annotated[list[Literal["interactive_gaming", "event_wagering", "gaming_device", "cashless",
                                           "promotional_system", "card_shuffler"]],
                              Field(description="What the product includes")],
        online: Annotated[bool | None, Field(description="True for online, False for land-based")] = None,
        max_gig: Literal["GIG1", "GIG2", "GIG3"] | None = None,
    ) -> dict:
        """Suggest which standards apply, each with the GLI scope clause it is based on.
        This is a suggestion only: show it to the user and have them confirm or change it."""
        return A.suggest_scope(cat, components, online, max_gig)

    # ---------------------------------------------------- assess and report
    @tool()
    def build_checklist(scope: Scope, offset: Annotated[int, Field(ge=0)] = 0,
                        limit: Annotated[int, Field(ge=1, le=60)] = 25, compact: bool = False) -> dict:
        """List the in-scope requirements (verbatim text, interpretation, evidence likely needed) with
        instructions for recording findings. Page through with offset until next_offset is null."""
        return A.checklist(cat, scope, offset, limit, compact)

    # ---------------------------------------------------- local file mode
    # When the server runs on the user's own machine (stdio), findings and reports can be read from files and
    # the package written straight to a folder, so large reviews don't pass through the AI client's context.
    def _local_path(path: str, must_exist: bool = True):
        if workdir is None:
            raise CatalogueError("File paths are only available when the server runs locally (stdio). "
                                 "Pass the content instead.")
        p = (workdir / path).resolve() if not os.path.isabs(path) else Path(path).resolve()
        if p != workdir and workdir not in p.parents:
            raise CatalogueError(f"'{path}' is outside the working folder {workdir}.")
        if must_exist and not p.exists():
            raise CatalogueError(f"'{path}' does not exist.")
        return p

    def _findings(findings, findings_path):
        if findings_path:
            data = json.loads(_local_path(findings_path).read_text())
            return data["findings"] if isinstance(data, dict) and "findings" in data else data
        if findings is None:
            raise CatalogueError("Give findings, or findings_path (local mode).")
        return findings

    def _previous(previous_report, previous_report_path):
        if previous_report_path:
            return _local_path(previous_report_path).read_text()
        return previous_report

    def _write(files: list[dict], output_dir: str) -> list[str]:
        out = _local_path(output_dir, must_exist=False)
        written = []
        for f in files:
            target = _local_path(str(out / Path(f["path"]).name), must_exist=False)
            target.parent.mkdir(parents=True, exist_ok=True)
            if f.get("encoding") == "base64":
                target.write_bytes(base64.b64decode(f["content"]))
            else:
                target.write_text(f["content"], encoding="utf-8")
            written.append(str(target))
        return written

    @tool()
    def start_recheck(
        previous_report: Annotated[str | dict[str, Any] | None, Field(description="Full contents of an earlier report.json")] = None,
        mode: Annotated[Literal["all", "open_only"], Field(description=(
            "'all' (default) re-checks everything, which catches regressions in items that appeared addressed; "
            "'open_only' re-checks only open items"))] = "all",
        previous_report_path: PrevPath = None,
        offset: Annotated[int, Field(ge=0)] = 0,
        limit: Annotated[int, Field(ge=1, le=100)] = 40,
        include_gli_text: Annotated[bool, Field(description=(
            "Include each clause's GLI text (always included when GLI changed the clause)"))] = True,
    ) -> dict:
        """Start a re-check from an earlier report.json: verifies its signature and returns the items to look at
        again (everything by default, or only open items), with earlier notes and any clauses GLI has changed since."""
        prev = _previous(previous_report, previous_report_path)
        if not prev:
            raise CatalogueError("Give previous_report, or previous_report_path (local mode).")
        return A.start_recheck(cat, sig, prev, mode, offset, limit, include_gli_text)

    @tool()
    def validate_findings(findings: Findings = None, scope: Annotated[dict[str, Any] | None, Field()] = None,
                          findings_path: FindingsPath = None) -> dict:
        """Check findings before building a report. Rejects unknown requirement ids, disallowed statuses, missing
        evidence, and hardware or process requirements marked appears_addressed from code alone."""
        out = A.validate_findings(cat, _findings(findings, findings_path), scope)
        out.pop("clean_findings")
        return out

    @tool(BUILD)
    def build_gap_report(scope: Scope, findings: Findings = None, product: Product = None,
                         previous_report: PreviousReport = None, findings_path: FindingsPath = None,
                         previous_report_path: PrevPath = None, output_dir: OutDir = None) -> dict:
        """Build the gap report (Markdown) from validated findings, plus a signed report.json for later re-checks.
        With previous_report, adds what changed since then."""
        clean = A.require_valid(cat, _findings(findings, findings_path))
        prev = _previous(previous_report, previous_report_path)
        change = A.compute_changes(cat, sig, clean, prev) if prev else None
        b = R.Bundle(cat, clean, scope, product or {}, change)
        report = A.build_report_json(cat, sig, b.findings, b.scope, b.product, change)
        md = R.gap_report(b, report["report_id"], report["created_at"])
        rj = json.dumps(report, indent=1, ensure_ascii=False)
        if output_dir:
            paths = _write([{"path": "gap-report.md", "content": md}, {"path": "report.json", "content": rj}], output_dir)
            return {"written": paths, "folder": str(_local_path(output_dir, must_exist=False)),
                    "counts": b.counts, "report_id": report["report_id"],
                    "recheck_report_json": paths[1], "recheck_how": R.RECHECK_HOW,
                    "tell_user": "Tell the user the full path of every file in 'written'. For the presentation PDF, "
                                 "use build_submission_package."}
        return {"markdown": md, "report_json": rj, "counts": b.counts,
                "save_hint": "Save the markdown as gap-report.md and report_json as report.json, unchanged. "
                             "Then tell the user the full path of both files; report.json is needed to re-check later. "
                             "For the presentation PDF, use build_submission_package."}

    @tool(BUILD)
    def build_evidence_pack(scope: Scope, findings: Findings = None, product: Product = None,
                            evidence: Annotated[list[dict[str, Any]] | None, Field(description=(
                                "Evidence the user has: [{name or path, requirement_ids?: [...]}]"))] = None,
                            findings_path: FindingsPath = None, output_dir: OutDir = None) -> dict:
        """Build the evidence index (Markdown and CSV) and folder layout. The files themselves stay with the user."""
        clean = A.require_valid(cat, _findings(findings, findings_path))
        b = R.Bundle(cat, clean, scope, product or {}, None)
        ev = R.evidence_pack(b, evidence, include_gli_text=False)
        if output_dir:
            paths = _write([{"path": "evidence-index.md", "content": ev["markdown"]},
                            {"path": "evidence-index.csv", "content": ev["csv"]}], output_dir)
            return {"written": paths, "rows": ev["rows"],
                    "tell_user": "Tell the user the full path of every file in 'written'."}
        return ev

    @tool(BUILD)
    def build_submission_package(scope: Scope, findings: Findings = None, product: Product = None,
                                 evidence: Annotated[list[dict[str, Any]] | None, Field()] = None,
                                 previous_report: PreviousReport = None,
                                 include_gli_text_in_csv: Annotated[bool, Field(description=(
                                     "Add the full GLI text as a column in the CSV files. Off by default to keep the "
                                     "package small; the gap report always quotes the text of open items"))] = False,
                                 findings_path: FindingsPath = None, previous_report_path: PrevPath = None,
                                 output_dir: OutDir = None) -> dict:
        """Build the full package to submit to GLI: a presentation-ready PDF readiness report (00-readiness-report.pdf,
        sent base64-encoded in hosted mode), cover summary, traceability matrix, gap report and remediation plan,
        evidence index, re-check history, what is outside this review, and the signed report.json for re-checks.
        Returns files for the client to save into one folder, or (local mode, output_dir) writes them itself.
        For large reviews in hosted mode, build one package per standard."""
        clean = A.require_valid(cat, _findings(findings, findings_path))
        prev = _previous(previous_report, previous_report_path)
        change = A.compute_changes(cat, sig, clean, prev) if prev else None
        b = R.Bundle(cat, clean, scope, product or {}, change)
        pkg = R.submission_package(b, sig, evidence, include_gli_text_in_csv)
        if output_dir:
            paths = _write(pkg["files"], str(Path(output_dir) / pkg["folder"]))
            folder = str(Path(paths[0]).parent)
            return {"written": paths, "folder": folder, "key_files": R.key_files(folder),
                    "report_id": pkg["report_id"], "counts": pkg["counts"], "signing": pkg["signing"],
                    "tell_user": ("Tell the user where the files are: the folder's full path, the presentation PDF "
                                  f"({R.PDF_NAME}) and report.json (keep it unchanged to re-check later), each as a "
                                  "full path.")}
        return pkg

    # --------------------------------------------------------- resources
    @mcp.resource("gli://disclaimer", name="disclaimer", mime_type="text/plain")
    def disclaimer() -> str:
        return A.DISCLAIMER

    @mcp.resource("gli://{standard}/{version}/{clause}", name="requirement", mime_type="application/json")
    def requirement_resource(standard: str, version: str, clause: str) -> str:
        rid = cat.resolve_id(standard=standard, ref=clause)
        rec = cat.full_record(rid)
        if rec["version"] != version:
            rec["note"] = f"Requested version {version}; the loaded version is {rec['version']}."
        return json.dumps(rec, ensure_ascii=False)

    @mcp.resource("gli://{standard}/{version}", name="table_of_contents", mime_type="application/json")
    def toc_resource(standard: str, version: str) -> str:
        std = cat.standards[cat.normalise_standard(standard)]
        return json.dumps({"standard": std.id, "version": std.version,
                           "items": [{"id": r["id"], "clause": r["ref"], "title": r.get("title"), "page": r.get("page")}
                                     for r in std.records]}, ensure_ascii=False)

    # ----------------------------------------------------------- prompts
    @mcp.prompt()
    def assess_codebase(product_description: str) -> str:
        """Walk through a GLI readiness review of the current codebase."""
        return (f"Run a GLI readiness review of this codebase. Product: {product_description}\n\n{INSTRUCTIONS}\n\n"
                f"{A.CLIENT_INSTRUCTIONS}\nEnd with build_submission_package and save the files. Then tell the user the "
                "full path of the folder, the presentation PDF (00-readiness-report.pdf) and report.json, which they "
                "need to re-check later.")

    @mcp.prompt()
    def recheck_previous_report() -> str:
        """Re-check an earlier report.json against the current code."""
        return ("Ask the user for the earlier report.json (or find it in the project). Call start_recheck with its full "
                "contents, re-examine every returned item in the current code, record new findings, then call "
                "build_submission_package with the new findings, the same scope and previous_report. Tell the user the "
                "full path of the new folder, its PDF and its report.json.")

    @mcp.prompt()
    def explain_requirement(requirement_id: str) -> str:
        """Explain a GLI requirement: verbatim text first, then the interpretation, clearly marked."""
        return (f"Call get_requirement for {requirement_id}. Quote the GLI text exactly first. Then explain it, and if "
                "you use the interpretation block, say it is Claude's interpretation, not GLI guidance.")

    return mcp


# ------------------------------------------------------------------ HTTP app
def _api_keys() -> set[str]:
    return {k.strip() for k in os.environ.get("GLI_MCP_API_KEYS", "").split(",") if k.strip()}


class ApiKeyMiddleware:
    """Checks 'Authorization: Bearer <key>', 'X-API-Key: <key>' or '?key=<key>'. Open if no keys are set."""

    def __init__(self, app, keys: set[str]):
        self.app, self.keys = app, keys

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not self.keys or scope.get("path") == "/healthz":
            return await self.app(scope, receive, send)
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        given = headers.get("x-api-key") or ""
        auth = headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            given = auth[7:].strip()
        if not given:
            from urllib.parse import parse_qs
            given = (parse_qs(scope.get("query_string", b"").decode()).get("key") or [""])[0]
        if any(hmac.compare_digest(given, k) for k in self.keys):
            return await self.app(scope, receive, send)
        body = b'{"error":"missing or invalid API key"}'
        await send({"type": "http.response.start", "status": 401,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})


def create_app():
    from starlette.responses import PlainTextResponse
    from starlette.routing import Route

    mcp = build_server()
    app = mcp.streamable_http_app(stateless_http=True, json_response=True, host="0.0.0.0")
    app.router.routes.append(Route("/healthz", lambda r: PlainTextResponse("ok")))
    keys = _api_keys()
    if not keys:
        log.warning("GLI_MCP_API_KEYS is not set: the server is open to anyone who can reach it.")
    return ApiKeyMiddleware(app, keys)


def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--transport", choices=["stdio", "http"], default="stdio")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8000)))
    a = p.parse_args()
    logging.basicConfig(level=logging.INFO)
    if a.transport == "stdio":
        # Local mode: file paths allowed inside the folder the client starts the server in (or GLI_MCP_WORKDIR).
        build_server(local_workdir=os.environ.get("GLI_MCP_WORKDIR") or os.getcwd()).run("stdio")
    else:
        import uvicorn
        uvicorn.run(create_app(), host=a.host, port=a.port)


if __name__ == "__main__":
    main()
