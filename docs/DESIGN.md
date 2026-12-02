# Design

## What it is, and what it is not

The GLI Readiness MCP is a **reference library and report builder** for an AI assistant. The assistant reads your
code and documents; the server supplies the GLI requirements, checks the assistant's findings against the ground
rules, and writes the reports.

It is **not** certification. Only GLI or an independent test laboratory can test and certify. Every report says so,
and says that jurisdictional MICS are not covered by the GLI review. A regulator's MICS can be overlaid as a
separate library with its own line-by-line regulator report: see [MICS.md](MICS.md).

## How it works

```
 your code + documents
          │  read by
          ▼
   AI assistant (e.g. Claude) ──── MCP ────►  GLI Readiness MCP server
     · decides the scope                       · catalogue (built from your GLI PDFs)
     · reads the code                          · search / get requirement / glossary
     · writes findings                         · scope rules, checklist
          │                                    · validates findings (ground rules)
          │  findings JSON                     · builds reports, signs report.json
          ▼                                    · re-check against an earlier report
   submission package  ◄───────────────────────┘
```

1. **Scope.** `suggest_scope` maps what the product does (online casino, event wagering, gaming device, cashless,
   promotions, card shuffler) to standards, each with the GLI clause that sets the scope. The assistant or the user
   confirms it.
2. **Checklist.** `build_checklist` expands the scope into the list of requirements to review, with each clause's
   text and its interpretation note (evidence needed, code or process).
3. **Review.** The assistant reads the code and documents and writes one finding per requirement.
4. **Validate.** `validate_findings` checks the findings against the ground rules below.
5. **Report.** `build_submission_package` writes the package and a signed `report.json`.
6. **Re-check.** Later, `start_recheck` takes the earlier `report.json` and returns what to look at again. The new
   package shows what was resolved, what is still open and what regressed.

### Stateless

The server keeps nothing between calls: no projects, no stored findings. Your history lives in the `report.json`
files you keep. The only secret the server holds is the signing key. This keeps hosting simple and keeps your
findings on your side.

### The server never reads your code

In both modes the assistant reads the code. In local (stdio) mode the server can read and write files inside
`GLI_MCP_WORKDIR`, but only the findings file, the earlier report and the output folder you name. This lets big
reviews skip the assistant's context.

## Ground rules

These are enforced in code and covered by tests (`server/tests/test_rules.py`).

1. **Only GLI's words.** Requirement text is quoted word for word from the catalogue, with standard, version,
   clause and page. A finding must name a requirement id that exists in the catalogue. Unknown ids are rejected.
2. **Interpretation is labelled.** The notes on evidence and code-versus-process are always returned under a
   separate, labelled `interpretation` field, never mixed with GLI's text.
3. **No pass or fail.** Statuses describe readiness (below). Wording such as "certified", "compliant" or "passed"
   in a finding's note or suggested fix produces a warning.
4. **Evidence for non-code requirements.** A hardware or process requirement can only be `appears_addressed` with
   at least one `document`, `inspection` or `report` evidence reference. Code alone doesn't show that a procedure
   is followed.
5. **Disclaimer on every output.** Every report file, and `report.json`, carries the disclaimer.
6. **Referenced standards are listed, not assumed.** Where a GLI clause names another standard (ISO/IEC, FIPS,
   OWASP and so on), the report lists it under "Outside this review" so you can obtain it. The tool doesn't
   check against documents it doesn't have.

## Finding statuses

| Status | Meaning |
| --- | --- |
| `appears_addressed` | The reviewer found code or evidence that appears to meet the requirement (evidence required) |
| `partial` | Some of the requirement is met, some is not (evidence and a note required) |
| `gap` | Nothing found that meets it (note required) |
| `needs_evidence` | Can't be judged from code; a document, inspection or report is needed (note required) |
| `not_applicable` | Doesn't apply to this product (reason required; a warning if the clause is unconditional) |
| `not_reviewed` | In scope but not looked at in this review |

`gap`, `partial` and `needs_evidence` are **open**. A requirement whose interpretation note says `mixed` can be
`appears_addressed` with code alone, but gets a warning suggesting a document or report.

## Re-check change labels

| Label | Meaning |
| --- | --- |
| `resolved` | Was open (`gap`, `partial`, `needs_evidence`), now `appears_addressed` |
| `improved` | `gap` to `partial` |
| `still_open` | Same open status as before |
| `regressed` | `appears_addressed` to `gap` or `partial`, or `partial` to `gap` |
| `unchanged` | Same closed status as before |
| `changed` | Any other status change (for example `needs_evidence` to `not_applicable`) |
| `not_rechecked` | Carried over from the earlier report without being looked at again |
| `new_in_scope` | Not in the earlier report |

Separately, `clause_changed` is set when the GLI text of a requirement differs from the text the earlier finding
was made against (compared by SHA-256), for example after a new GLI revision.

`start_recheck` defaults to mode `all`: every earlier finding is re-checked, including closed ones, because
re-checking only open items misses regressions. Mode `open_only` is available for a quick pass. Results are paged
(40 per call by default).

## The submission package

| File | Contents |
| --- | --- |
| `00-readiness-report.pdf` | Presentation-ready report (`pdf_report.py`, ReportLab): results at a glance, by standard, open items in detail with the GLI text quoted, remediation plan, appears-to-meet and evidence-needed tables, files and re-check steps. Sent base64-encoded (`"encoding": "base64"`) in hosted mode |
| `01-cover-summary.md` | Product, scope and basis clauses, counts by status, disclaimer |
| `02-traceability-matrix.csv` / `.md` | One row per requirement: clause, status, evidence, note |
| `03-gap-report-and-remediation.md` | Open items, with GLI's text quoted and suggested fixes |
| `04-evidence-index.md` / `.csv` | Every evidence reference, grouped by type, with what's still needed |
| `05-recheck-history.md` | Change labels against the earlier report, and the report chain |
| `06-outside-this-review.md` | MICS, referenced external standards, and anything not reviewed |
| `report.json` | Signed, machine-readable record of the whole review; the input to the next re-check |

The PDF uses readiness wording mapped from the statuses: appears_addressed is "Appears to meet", partial is
"Partly meets", gap is "Does not meet yet", needs_evidence is "Evidence needed". It never says pass, fail,
compliant or certified. A test checks the template's own text for those words.

Every build tool tells the client to give the user the full path of the folder, the PDF and `report.json`. In
local mode the response carries them (`folder`, `key_files.presentation_pdf`, `key_files.recheck_report_json`,
`key_files.recheck_how`).

GLI text is quoted in the Markdown files for open items only, and left out of the CSVs by default, to keep the
package a manageable size.

## `report.json`

```json
{
  "format": "gli-readiness-report",
  "format_version": "1.0",
  "report_id": "uuid",
  "created_at": "2026-12-02T10:00:00+00:00",
  "previous_report_id": "uuid or null",
  "history": [ { "report_id": "...", "created_at": "...", "counts": { } } ],
  "product": { "name": "...", "version": "..." },
  "scope": { "standards": ["GLI-19", "GLI-GSF-1"], "chapters": { }, "ids": [ ], "exclude_ids": [ ],
             "max_gig": "GIG2", "domains": null, "include_informative": false },
  "catalogue": { "GLI-19": "4.0" },
  "counts": { "gap": 3, "partial": 1 },
  "findings": [
    {
      "requirement_id": "GLI-19:2.5.2",
      "status": "gap",
      "evidence_refs": [ { "type": "code", "ref": "src/wallet.py:120" } ],
      "note": "...",
      "suggested_fix": "...",
      "version": "4.0",
      "gli_text_sha256": "...",
      "change": "still_open"
    }
  ],
  "disclaimer": "...",
  "previous_report_verified": true,
  "signature": { "alg": "HMAC-SHA256", "key_id": "local", "value": "base64url" }
}
```

The example is abridged. `product` holds whatever you pass to the tool (for example name and version).

### Signing

`report.json` is signed with HMAC-SHA256 over its canonical JSON (keys sorted, no whitespace, `signature`
removed). Keys come from `GLI_MCP_SIGNING_KEYS` as `keyid:secret[,keyid:secret]`. The first key signs and every
listed key verifies, so you can rotate keys and still re-check older reports. With no key set, the server uses a
temporary key and signatures stop verifying after a restart.

The signature shows that a report came from a server holding the key and hasn't been edited since. It is an
integrity check for your own workflow, not a GLI seal. A re-check of an unverified report still runs, and the new
report records `previous_report_verified: false`.

## Transports

- **stdio** (local mode): for Claude Code, Claude Desktop and other local clients. File parameters are allowed
  inside `GLI_MCP_WORKDIR`.
- **Streamable HTTP**: stateless, JSON responses, API key from `GLI_MCP_API_KEYS` (Bearer, `X-API-Key` or `?key=`),
  `/healthz` for health checks. File parameters are refused. See [server/README.md](../server/README.md).

## Code map

| File | Role |
| --- | --- |
| `server/gli_mcp/catalogue.py` | Loads the catalogue, annotations and CIS safeguards; SQLite FTS5 search |
| `server/gli_mcp/assessment.py` | Scope rules, checklist, finding validation, signing, re-check logic, `report.json` |
| `server/gli_mcp/reports.py` | Gap report, evidence pack, submission package |
| `server/gli_mcp/mics_import.py` | Imports a regulator's PDF (text layer or OCR) into hashed MICS records |
| `server/gli_mcp/mics.py` | Loads and re-verifies the MICS library at call time; same interface as the catalogue |
| `server/gli_mcp/mics_reports.py` | Third-party document requests and the regulator package (line-by-line PDF) |
| `server/gli_mcp/server.py` | MCP tools, resources and prompts; stdio and HTTP transports |
