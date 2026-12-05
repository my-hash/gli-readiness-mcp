# Using the GLI Readiness MCP

This guide covers installing the server, connecting it to an AI assistant, running a review, re-checking later,
and every tool in detail.

> Reminder: the output is a readiness review, not GLI certification. For jurisdictional MICS (loading a
> jurisdiction's package and running a MICS review), see [MICS.md](MICS.md).

> **You supply the standards.** No MICS, GLI, CIS or ISO text is included, because it is copyrighted. The operator
> is responsible for obtaining the latest versions from the regulator or publisher and loading them: the GLI and
> CIS PDFs through the catalogue build (section 2), and MICS through the MICS import ([MICS.md](MICS.md)). The tool
> cannot tell whether a newer version has been issued, so check before each review.

## Contents

1. [Requirements](#1-requirements)
2. [Install and build the catalogue](#2-install-and-build-the-catalogue)
3. [Connect it to your AI assistant](#3-connect-it-to-your-ai-assistant)
4. [Run a review](#4-run-a-review)
5. [Re-check after changes](#5-re-check-after-changes)
6. [Tool reference](#6-tool-reference)
7. [Findings: format and statuses](#7-findings-format-and-statuses)
8. [Prompts and resources](#8-prompts-and-resources)
9. [Large reviews](#9-large-reviews)
10. [Troubleshooting](#10-troubleshooting)

## 1. Requirements

- Python 3.11 or later (tested on 3.13)
- `poppler-utils` (`pdftotext`, `pdfinfo`) and the Python packages `pdfplumber` and `jsonschema`, to build the catalogue
- `tesseract`, for GLI-20, GLI-33 and Composite Submission Requirements (their PDFs draw clause numbers as images)
- An MCP client: Claude Code or Claude Desktop are described below; any client that can launch a stdio MCP server
  should work

## 2. Install and build the catalogue

```bash
git clone <this repo> gli-readiness-mcp && cd gli-readiness-mcp
python3 -m venv .venv && . .venv/bin/activate
pip install -r server/requirements.txt pdfplumber jsonschema
# Debian/Ubuntu: sudo apt install poppler-utils tesseract-ocr   macOS: brew install poppler tesseract

scripts/build_catalogue.sh /path/to/folder-with-gli-pdfs /path/to/CIS-guide.pdf
cd server && python -m pytest -q tests      # all tests should pass
```

[BUILDING_THE_CATALOGUE.md](BUILDING_THE_CATALOGUE.md) lists the exact PDF file names, and explains the word-for-word check and how to import new GLI revisions.

## 3. Connect it to your AI assistant

The server runs on your own machine over stdio ("local mode"). In local mode it can read and write files inside
one working folder, which is normally the project you are reviewing.

### Environment variables

| Variable | Required | Purpose |
| --- | --- | --- |
| `PYTHONPATH` | yes | `<repo>/server`, so Python finds the `gli_mcp` package |
| `GLI_CATALOGUE_DIR` | if not run from the repo | `<repo>/catalogue` |
| `GLI_MCP_WORKDIR` | recommended | The project being reviewed. File paths given to tools must be inside it. Defaults to the folder the server starts in |
| `GLI_MCP_SIGNING_KEYS` | recommended | `keyid:secret`, used to sign `report.json`. Keep it the same between runs, or re-checks of earlier reports can't verify them. Generate one with `openssl rand -hex 32`. If you rotate keys, list the new one first and keep the old one: `new:secret2,old:secret1` |
| `GLI_MICS_DIR` | optional | The MICS library folder ([MICS.md](MICS.md)). Defaults to `<repo>/mics` |
| `GLI_MCP_API_KEYS` | hosted mode only | Comma-separated API keys for HTTP mode |

### Claude Code

Run this once, from anywhere. Check the current `claude mcp add` syntax in the Claude Code documentation if it
fails, since CLI options can change.

```bash
claude mcp add gli-readiness \
  -e PYTHONPATH=/abs/path/gli-readiness-mcp/server \
  -e GLI_CATALOGUE_DIR=/abs/path/gli-readiness-mcp/catalogue \
  -e GLI_MCP_WORKDIR=/abs/path/your-project \
  -e GLI_MCP_SIGNING_KEYS=local:<64 hex characters> \
  -- python3 -m gli_mcp.server
```

Start Claude Code in your project and run `/mcp`. `gli-readiness` should be listed as connected with 19 tools (12 for GLI, 7 for MICS).

### Claude Desktop

Add this to `claude_desktop_config.json` (Settings → Developer → Edit Config), then restart Claude Desktop:

```json
{
  "mcpServers": {
    "gli-readiness": {
      "command": "python3",
      "args": ["-m", "gli_mcp.server"],
      "env": {
        "PYTHONPATH": "/abs/path/gli-readiness-mcp/server",
        "GLI_CATALOGUE_DIR": "/abs/path/gli-readiness-mcp/catalogue",
        "GLI_MCP_WORKDIR": "/abs/path/your-project",
        "GLI_MCP_SIGNING_KEYS": "local:<64 hex characters>"
      }
    }
  }
}
```

If you use a virtual environment, set `command` to its Python, e.g. `/abs/path/gli-readiness-mcp/.venv/bin/python`.

### Other clients and hosted mode

The server can also run over Streamable HTTP (`python -m gli_mcp.server --transport http`, or the Docker image;
see [server/README.md](../server/README.md)). In HTTP mode, file paths are disabled and results come back as
content. Clients send an API key as `Authorization: Bearer <key>`, `X-API-Key: <key>`, or `?key=<key>` in the URL.
Support for remote MCP servers in ChatGPT, Gemini and others varies and changes often, so check each client's
current documentation.

## 4. Run a review

Ask in plain words. The server's instructions tell the assistant the steps. For example:

> Run a GLI readiness review of this repository. It's an online casino platform (RNG slots and table games) with a
> player wallet. Suggest the scope first. Write the findings to `gli-review/findings.json` and the submission
> package to `gli-review/`.

What happens:

1. **Scope.** The assistant calls `suggest_scope` and shows you the suggested standards, each with the GLI scope
   clause it is based on. Confirm or adjust (for example "only GLI-19 chapters 2 to 6, and GSF-1 up to GIG2").
2. **Checklist.** It calls `build_checklist` and works through the requirements page by page, reading your code.
3. **Findings.** It records one finding per requirement (format in section 7) and checks them with `validate_findings`.
4. **Package.** It calls `build_submission_package`, which writes the package into a folder:

| File | Contents |
| --- | --- |
| `00-readiness-report.pdf` | **The presentation-ready report.** For each requirement in scope, whether it appears to meet the GLI text, partly meets it, does not meet it yet, or needs evidence. Every open item quotes the GLI text word for word, with the finding, the evidence looked at and a suggested fix. Also has results by standard, a remediation plan, what is outside the review, and how to re-check |
| `01-cover-summary.md` | Product, version reviewed, standards and versions, confirmed scope, results at a glance |
| `02-traceability-matrix.csv` / `.md` | Every in-scope requirement: status, evidence, notes |
| `03-gap-report-and-remediation.md` | Open items with the GLI text quoted, the finding, the suggested fix, and a remediation plan with owner and date columns |
| `04-evidence-index.md` / `.csv` | Evidence likely needed per requirement (labelled as interpretation), evidence supplied, folder layout |
| `05-recheck-history.md` | Changes since earlier reports, when built from one |
| `06-outside-this-review.md` | MICS, hardware inspection, lab testing, external standards named but not covered |
| `report.json` | Signed, machine-readable record of every finding. Keep it unchanged: the next re-check uses it |

When the package is written, the assistant tells you the full path of the folder, of the PDF and of
`report.json`. In local mode the tool returns these paths itself (`folder` and `key_files`). In hosted mode the
assistant saves the files and reports where it saved them. The PDF wording is "Appears to meet", "Partly meets",
"Does not meet yet" and "Evidence needed". It never says pass, fail, compliant or certified, because only GLI or
an independent test laboratory can certify.

**Files you need to re-check later:** `report.json` from the package, unchanged; the same signing key
(`GLI_MCP_SIGNING_KEYS`) on the server that runs the re-check; and the same scope. Keep the whole folder anyway.

Useful narrower requests:

- "Which GLI-19 requirements cover player session timeouts? Quote them."
- "Review only our RNG module against GLI-19 chapter 5."
- "Build just the gap report for GSF-1 GIG1 controls, based on our policies in `docs/security/`."

## 5. Re-check after changes

Keep `report.json` from the earlier review. After fixing things, ask:

> Re-check this codebase against the earlier GLI report in `gli-review/2026-12-02/report.json` and write a new
> package to `gli-review/`.

The assistant calls `start_recheck`, which checks the report's signature and returns the items to look at again,
then builds a new package with a change column:

| Change | Meaning |
| --- | --- |
| Resolved | Was a gap, partial or needs evidence; now appears addressed, with new evidence |
| Improved | Was a gap; now partial |
| Still open | Same open status as before |
| Regressed | Appeared addressed before; now partial or a gap (or partial before, now a gap) |
| Not re-checked | In the earlier report but not looked at this time; carried over with its earlier date |
| New in scope | Not in the earlier review |
| Clause changed | GLI revised the clause since the earlier report; judge it again against the new text |

By default the re-check covers every earlier item (`mode: "all"`), which catches regressions in items that looked
fine before. `mode: "open_only"` looks only at open items. If the earlier report was edited, or signed with a key
the server doesn't hold, the new package says "earlier report could not be verified".

## 6. Tool reference

All tools return JSON. Errors (unknown clause, invalid findings, paths outside the working folder) come back as tool
errors with a plain explanation.

### Look up

**`list_standards`** (no arguments). Lists the loaded standards, versions, dates, record counts, and what is not covered.
Each entry also gives the document family (standard, GSF module, guide or policy) and whether interpretation notes
exist for it. Every document in [STANDARDS.md](STANDARDS.md) is listed once the catalogue is built.

**`search_requirements`**: search by words and filters. Use `get_requirement` for the full text.

```json
{"query": "session inactivity re-authenticate", "standards": ["GLI-19"], "domain": "code", "limit": 10}
```

Filters: `standards`, `chapter`, `domain` (code | hardware | process | mixed | n/a), `applicability`
(requirement | conditional | informative), `verification` (code_review, functional_test, configuration_review,
hardware_inspection, documentation_review, process_audit, report_review), `max_gig` (GIG1 to GIG3, GSF-1),
`normative_only`, `limit`, `offset`. The domain, applicability and verification filters use the interpretation notes.

**`get_requirement`**: one requirement in full.

```json
{"requirement_id": "GLI-19:3.3.4"}
```
or `{"standard": "GLI-19", "clause": "3.3.4"}`. Returns `gli_text` (verbatim), page, section, version,
`external_standards_named`, the full CIS safeguard for GSF-1 `CIS-x.y` controls, and a separate `interpretation`
block (applicability, condition, domain, likely verification, evidence likely needed). The interpretation is
labelled as AI interpretation, not GLI text.

**`get_glossary_term`**: `{"term": "Remote Player Device", "standard": "GLI-19"}`. Definitions word for word.

**`compare_versions`**: `{"standard": "GLI-19", "from_version": "4.0", "to_version": "4.1"}`. Added, removed and
changed records, once two versions are imported.

### Scope

**`suggest_scope`**: suggests standards from what the product includes.

```json
{"components": ["interactive_gaming", "cashless"], "online": true, "max_gig": "GIG2"}
```

Components and the standard each suggests:

| Component | Standard | Component | Standard |
| --- | --- | --- | --- |
| `interactive_gaming` | GLI-19 | `kiosk` | GLI-20 |
| `event_wagering` | GLI-33 | `client_server` | GLI-21 |
| `gaming_device` | GLI-11 | `electronic_table_game` (no live dealer) | GLI-24 |
| `cashless` | GLI-16 | `dealer_table_game` (live dealer) | GLI-25 |
| `promotional_system` | GLI-18 | `wireless` (supplementary) | GLI-26 |
| `card_shuffler` | GLI-29 | `player_user_interface` | GLI-28 |
| `progressive_jackpot` | GLI-12 | `raffle_system` | GLI-31 |
| `monitoring_system` | GLI-13 | `live_gaming_studio` | GLI-LGS |
| `finite_ticket_system` | GLI-14 | `vendor_ancillary` | GLI-GSF-3 (with GSF-1) |
| `bingo_keno` | GLI-15 | `change_management_program` | GLI-CMP (guide) |
| `bonusing_system` | GLI-17 | `gli_submission` | GLI-CSR (what to send GLI) |

GSF-1 is also suggested when the chosen standard's own text points to the Gaming Security Framework (GLI-12,
GLI-13, GLI-16, GLI-19, GLI-33, GLI-LGS, GSF-3) or when `online` is given. Every suggestion quotes the scope clause it is
based on. It is a suggestion; the user confirms. The five GLI policies are reference only and are never suggested.

### Assess and report

**`build_checklist`**: the in-scope requirements with text, interpretation and instructions. Page with `offset`
until `next_offset` is null.

```json
{"scope": {"standards": ["GLI-19", "GLI-GSF-1"], "chapters": {"GLI-19": ["2", "3", "5", "6"]}, "max_gig": "GIG2"},
 "offset": 0, "limit": 25}
```

Scope fields: `standards`, `chapters` (per standard), `ids` (extra requirement ids), `exclude_ids`, `max_gig`
(GSF-1 controls up to that group; GIG2 includes GIG1), `domains` (e.g. `["code"]`), `include_informative`
(default false: background clauses are left out).

**`validate_findings`**: checks findings without building anything.
`{"findings": [...], "scope": {...}}` or, locally, `{"findings_path": "gli-review/findings.json"}`.

**`start_recheck`**: `{"previous_report_path": "gli-review/.../report.json"}` (local) or
`{"previous_report": "<report.json contents>"}`. Optional `mode` (`all` | `open_only`), `offset`, `limit` (40 by
default), `include_gli_text`.

**`build_gap_report`**: gap report (Markdown) plus a signed `report.json`.
`{"scope": {...}, "findings_path": "...", "product": {"name": "...", "version": "..."}, "output_dir": "gli-review"}`.
Optional `previous_report` or `previous_report_path`.

**`build_evidence_pack`**: evidence index (Markdown and CSV) and folder layout. Optional `evidence`:
`[{"name": "Change management policy v3.pdf", "requirement_ids": ["GLI-GSF-1:GIS-2.1.1"]}]`.

**`build_submission_package`**: the full package (section 4).

```json
{"scope": {"standards": ["GLI-19"]},
 "findings_path": "gli-review/findings.json",
 "product": {"name": "Aurora Casino", "version": "git 3f2c1ab", "reviewed_by": "J. Smith", "ai_client": "Claude Code"},
 "evidence": [{"name": "RNG statistical test report.pdf", "requirement_ids": ["GLI-19:5.2.3"]}],
 "previous_report_path": "gli-review/gli-readiness-Aurora-2026-11-01/report.json",
 "output_dir": "gli-review"}
```

`include_gli_text_in_csv: true` adds the GLI text as a CSV column (off by default to keep files small).

### Jurisdictional MICS

`list_mics`, `mics_checklist`, `get_mics_requirement`, `search_mics`, `validate_mics_findings`,
`build_regulator_package` and `ingest_mics` (local mode only) load a regulator's MICS from the MICS library and
build a line-by-line regulator response. `start_recheck` also accepts a `mics-report.json`. See
[MICS.md](MICS.md) for the step-by-step guide and every option.

## 7. Findings: format and statuses

```json
{
  "requirement_id": "GLI-19:3.3.4",
  "status": "partial",
  "evidence_refs": [{"type": "code", "ref": "src/auth/session.py:12-40"}],
  "note": "Re-authentication after inactivity exists, but the timeout is 60 minutes, not 30.",
  "suggested_fix": "Set SESSION_TIMEOUT to 30 minutes or make it configurable per jurisdiction."
}
```

| Status | Use when | Rules |
| --- | --- | --- |
| `appears_addressed` | Code or documents seem to meet the clause | Needs at least one evidence ref. Hardware and process requirements need a `document`, `inspection` or `report` ref, not code alone |
| `partial` | Part of the clause is met | Needs evidence and a note saying what is missing |
| `gap` | Nothing found that meets it | Needs a note |
| `needs_evidence` | Can't be judged from what the assistant can see | Needs a note. The usual status for hardware and procedures |
| `not_applicable` | The clause doesn't apply | Needs a reason |
| `not_reviewed` | Deliberately left out | |

Evidence `type`: `code`, `config`, `document`, `inspection`, `report`, `test`, `other`. Only requirement ids that
exist in the catalogue are accepted, and one finding per requirement. Notes that say "compliant", "passed" or
"certified" get a warning.

## 8. Prompts and resources

MCP prompts (Claude Code may show them as slash commands; check the client's documentation for how prompts appear):

- `assess_codebase(product_description)`: a full review from scope to package
- `recheck_previous_report`: a re-check from an earlier report.json
- `explain_requirement(requirement_id)`: verbatim text first, then the interpretation, clearly marked

Resources: `gli://disclaimer`, `gli://{standard}/{version}/{clause}` (for example `gli://GLI-19/4.0/3.3.4`), and
`gli://{standard}/{version}` (a table of contents).

## 9. Large reviews

A full online-casino scope (GLI-19, GLI-16, GSF-1 to GIG3, GSF-2, GSF-5) is about 818 requirements. To keep that
manageable:

- Review in parts (one standard or chapter at a time) and add findings to one `findings.json` file as you go.
- Use `findings_path` and `output_dir` so the findings and the package (about 2 MB at that scope) don't pass
  through the assistant's context. The tool response is then about 1 KB.
- `build_checklist` and `start_recheck` are paged. Use `compact: true` on the checklist for shorter pages.
- In hosted mode (no file paths), build one package per standard.

## 10. Troubleshooting

| Problem | Fix |
| --- | --- |
| Server not listed or fails to start | Run the command in a terminal: `PYTHONPATH=<repo>/server python3 -m gli_mcp.server`, and read the error |
| `FileNotFoundError ... index.json` | The catalogue isn't built, or `GLI_CATALOGUE_DIR` is wrong |
| "outside the working folder" | Set `GLI_MCP_WORKDIR` to the project folder, and use paths inside it |
| "File paths are only available when the server runs locally" | You're in HTTP mode: pass contents instead of paths |
| Re-check says the earlier report could not be verified | `GLI_MCP_SIGNING_KEYS` changed since that report, or the file was edited. Keep old keys listed after the new one |
| Interpretation marked `stale: true` | GLI revised that clause after the note was written. Treat the note with care and update it (see BUILDING_THE_CATALOGUE.md) |
