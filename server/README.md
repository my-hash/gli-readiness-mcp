# GLI readiness MCP server

Read-only library of the GLI requirements catalogue plus a report builder. It never reads user code and
stores nothing between calls. Build the catalogue first ([docs/BUILDING_THE_CATALOGUE.md](../docs/BUILDING_THE_CATALOGUE.md)).
Full usage: [docs/USAGE.md](../docs/USAGE.md). Design: [docs/DESIGN.md](../docs/DESIGN.md).

## Run locally

```
pip install -r server/requirements.txt
cd server
python -m gli_mcp.server                      # stdio, for local MCP clients
python -m gli_mcp.server --transport http     # Streamable HTTP on http://127.0.0.1:8000/mcp
```

Environment:

| Variable | Purpose |
| --- | --- |
| `GLI_CATALOGUE_DIR` | Catalogue folder (default `../catalogue`) |
| `GLI_MICS_DIR` | MICS library folder (default `../mics`). Loaded and hash-checked on every MICS tool call; see [docs/MICS.md](../docs/MICS.md). On a hosted server, import documents into it with `tools/import_mics.py` on the server's machine (`ingest_mics` is local mode only) |
| `GLI_MCP_API_KEYS` | Comma-separated API keys. Clients send `Authorization: Bearer <key>`, `X-API-Key`, or `?key=` in the URL. If unset the server is open (local use only) |
| `GLI_MCP_SIGNING_KEYS` | `keyid:secret[,keyid:secret]` used to sign report.json. The first key signs; all keys verify, so old reports still verify after a key rotation. If unset, a temporary key is used and signatures stop verifying after a restart |
| `PORT` | HTTP port |

## Local mode (recommended for now)

Run over stdio on the user's own machine. Then the tools also accept file paths, so big reviews don't pass
through the AI client's context:

- `findings_path`: a JSON file with the findings list (validate_findings, build_gap_report, build_evidence_pack,
  build_submission_package)
- `previous_report_path`: an earlier report.json (start_recheck, build_gap_report, build_submission_package)
- `output_dir`: the server writes the files itself and returns only paths and counts

Paths must be inside the working folder: `GLI_MCP_WORKDIR` if set, otherwise the folder the server starts in.
Set `GLI_MCP_WORKDIR` to the project being reviewed. Set `GLI_MCP_SIGNING_KEYS` too, or re-checks of earlier
reports won't verify after a restart.

Example for Claude Code (check the current `claude mcp add` syntax in the Claude Code docs):

```
claude mcp add gli-readiness \
  -e PYTHONPATH=/path/to/gli-readiness-mcp/server -e GLI_CATALOGUE_DIR=/path/to/gli-readiness-mcp/catalogue \
  -e GLI_MCP_WORKDIR=/path/to/project -e GLI_MCP_SIGNING_KEYS=local:<long random secret> \
  -- python3 -m gli_mcp.server
```

`build_submission_package` writes `00-readiness-report.pdf` (the presentation-ready report) with the other files,
and returns `folder` and `key_files` (the PDF, `report.json`, and what a re-check needs) as full paths so the
client can tell the user exactly where everything is. In hosted mode the PDF comes back base64-encoded
(`"encoding": "base64"`) for the client to decode and save.

Size check: a full online-casino scope (GLI-19, GLI-16, GSF-1 to GIG3, GSF-2, GSF-5; 818
requirements) writes a 2.1 MB package locally, and the tool response is about 1 KB. Re-checks are paged
(40 items per call by default).

## Tools

list_standards, search_requirements, get_requirement, get_glossary_term, compare_versions, suggest_scope,
build_checklist, start_recheck, validate_findings, build_gap_report, build_evidence_pack, build_submission_package.
Resources: `gli://disclaimer`, `gli://{standard}/{version}/{clause}`, `gli://{standard}/{version}`.
Prompts: assess_codebase, recheck_previous_report, explain_requirement.

## Tests

```
cd server && python -m pytest -q tests          # ground-rule and local-mode tests (23)
python ../examples/sample-casino/run/review_run.py "http://127.0.0.1:8000/mcp?key=<key>"   # end-to-end run
```

## Deploy

`docker build -f server/Dockerfile -t gli-readiness-mcp .` from the repository root, then run it on any
container host with `GLI_MCP_API_KEYS` and `GLI_MCP_SIGNING_KEYS` set as secrets, behind HTTPS.
The server uses stateless Streamable HTTP, so it can run as several replicas if they share the signing keys.
