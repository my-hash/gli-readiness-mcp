# Jurisdictional MICS and technical standards

Besides the GLI catalogue, the server can hold a **MICS library**: a regulator's Minimum Internal Control Standards
or technical standard, imported from the regulator's PDF under a jurisdiction name. For each MICS document you get
a separate, line-by-line response for the regulator: every clause quoted word for word, the response to it, and
where it is met. Where the response relies on documents from a third party (a hosting provider, a test laboratory,
a supplier), the assistant asks you for them and they are listed in the same report. A signed GLI review can be
attached, so the regulator gets one unified report.

> **You must supply the standards yourself.** No MICS, GLI, CIS or ISO document text is included in this repository,
> because those documents are copyrighted. It is the operator's responsibility to obtain the **latest** version of
> each MICS or technical standard from the regulator, and the latest GLI standards, CIS Controls and any ISO/IEC or
> other standards they reference, from their publishers, and to load them into the tool. The tool cannot tell
> whether a newer version has been issued: it only reviews against the versions you give it. Check each publisher
> for updates before every review. See [NOTICE.md](../NOTICE.md).

> The output is a readiness response, not an approval. Only the regulator decides whether its standard is met.
> The reports never say pass, fail, compliant or certified.

## Contents

1. [How the library works](#1-how-the-library-works)
2. [Load a jurisdictional MICS package, step by step](#2-load-a-jurisdictional-mics-package-step-by-step)
3. [Run a MICS review, step by step](#3-run-a-mics-review-step-by-step)
4. [The package and where the files are](#4-the-package-and-where-the-files-are)
5. [Re-check after changes](#5-re-check-after-changes)
6. [Import options](#6-import-options)
7. [Tools](#7-tools)
8. [Troubleshooting](#8-troubleshooting)

## 1. How the library works

- **One JSON file per document version:** `<GLI_MICS_DIR>/<JURISDICTION>/<DOCUMENT>/<version>.json`. The default
  folder is `<repo>/mics`. A jurisdiction can hold several documents (for example a CMS standard and a separate
  MICS); each is imported on its own under the same jurisdiction name. Document ids look like `MICS-MACAU-CMS`
  and clause ids like `MICS-MACAU-CMS:4.1.10`. The jurisdiction and document names are upper-cased, and anything
  other than letters and digits becomes `-`.
- **Hashed.** Every record stores the regulator's text word for word, its SHA-256, its clause number and its page.
  The file also stores the source PDF's SHA-256 and a hash over all records.
- **Loaded at call time.** Nothing is built into the server and there is no restart. Every MICS tool call looks at
  the library folder and re-checks every hash. A file edited after import is refused and shown under `refused` by
  `list_mics`. The folder is only re-read when a file in it changes.
- **Latest version wins.** If a document has several version files, the highest version is loaded. The others are
  listed under `versions_loaded`.
- **What needs a response.** Clauses with a modal verb (shall, must, should, may, required) need a response.
  Other clauses, and any chapter you mark as informative (for example an introduction), are quoted in the report
  but need no response.
- **The library holds the regulator's text.** Regulators' documents are usually copyrighted. `mics/` and
  `*.review.md` are git-ignored. Keep the library out of public repositories unless the regulator's terms allow it.

## 2. Load a jurisdictional MICS package, step by step

### Step 1. Get the current document from the regulator

Download the latest version of each MICS or technical standard the jurisdiction applies to your product, from the
regulator's own website or from the regulator directly. Note its title, version, issuer, issue date and the URL
you got it from: they go into the import and appear in the report. Check the regulator's terms on copying the
document.

### Step 2. Install the PDF tools

`poppler-utils` (`pdftotext`, `pdfinfo`, `pdftoppm`) is always needed. `tesseract-ocr` is also needed if the PDF is
scanned (has no text layer).

```bash
# Debian/Ubuntu
sudo apt install poppler-utils tesseract-ocr
# macOS
brew install poppler tesseract
```

### Step 3. Choose the library folder

Use the default `<repo>/mics`, or pick a private folder and set `GLI_MICS_DIR` to it. **Use the same folder for the
import and for the server.** The import tool reads `GLI_MICS_DIR` (or `--library`), and the server reads
`GLI_MICS_DIR`, so add it to your MCP client configuration too, for example:

```bash
claude mcp add gli-readiness \
  -e PYTHONPATH=/abs/path/gli-readiness-mcp/server \
  -e GLI_CATALOGUE_DIR=/abs/path/gli-readiness-mcp/catalogue \
  -e GLI_MICS_DIR=/abs/path/private/mics-library \
  -e GLI_MCP_WORKDIR=/abs/path/your-project \
  -e GLI_MCP_SIGNING_KEYS=local:<64 hex characters> \
  -- python3 -m gli_mcp.server
```

For Claude Desktop, add `"GLI_MICS_DIR": "/abs/path/private/mics-library"` to the `env` block shown in
[USAGE.md section 3](USAGE.md#claude-desktop).

### Step 4. Look at the PDF and pick the import options

Open the PDF and note:

- **Page offset:** the PDF page number minus the printed page number. If PDF page 5 is printed "Page 1", the offset
  is 4.
- **Pages to skip:** cover, contents and blank pages, as PDF page numbers.
- **Stop heading:** a chapter heading after which the text is not requirements, such as `GLOSSARY`.
- **Informative chapters:** chapters to quote but not respond to, such as an executive summary (`ES`) or
  introduction (`1`).

All options are listed in [section 6](#6-import-options).

### Step 5. Import it under the jurisdiction name

From the command line, at the repository root:

```bash
python3 tools/import_mics.py --pdf ~/Downloads/regulator-standard.pdf \
    --jurisdiction Macau --doc CMS --title "Casino Management System Technical Standards" --version 1.0 \
    --issuer DICJ --issue-date 2017-01-01 --source-url "https://<regulator site>/<document>" \
    --page-offset 4 --skip-pages 1 3 4 --stop-heading GLOSSARY --informative-chapters ES 1 \
    --ocr-cache /tmp/ocr-cache
```

Or, in local mode, ask the assistant to call `ingest_mics` with the same values (`pdf_path`, `jurisdiction`,
`document_id`, `title`, `version`, and so on). The PDF must be inside the working folder (`GLI_MCP_WORKDIR`).
`ingest_mics` is not available when the server runs over HTTP; on a hosted server, run `tools/import_mics.py` on
the server's machine into its `GLI_MICS_DIR`.

**What the import does:**

1. Hashes the source PDF (SHA-256).
2. Extracts the text. If the PDF has a text layer it is used directly. Otherwise each page is OCR'd at 300 dpi
   with tesseract, and every word OCR was less than 80% sure of is listed.
3. Removes running headers and footers, and leaves out the skipped pages and everything after the stop heading.
4. Splits the text into records. Numbered items become records (`4.1.10`); unnumbered paragraphs become `4.1-P1`,
   `4.1-P2`; lettered sub-items stay inside their parent clause.
5. Applies any corrections you supplied. Each must match exactly once (or `count` times), or the import stops.
6. Hashes each record's text and then all records together.
7. Writes `<library>/<JURISDICTION>/<DOC>/<version>.json` and a review file, `<version>.review.md`, beside it.

The command prints a summary: the file and review file paths, the number of records, the extraction method, the
number of low-confidence words, corrections applied, words missing or added by the word-count check, and both hashes.

### Step 6. Check the records against the PDF

Open the `.review.md` file. It lists the words OCR was unsure of, a word-count check (every word on the page is
either in a record, a heading, or a removed header or footer), the removed lines and every record. Compare the
records with the PDF, above all when the text came from OCR, starting with the uncertain words and anything in
`missing_words`.

### Step 7. Fix mistakes with a corrections file, then import again

Never edit the JSON by hand: that breaks the hashes and the file is refused. Put fixes in a corrections file:

```json
[
  {"page": 12, "find": "rnust", "replace": "must", "reason": "OCR misread"},
  {"page": 30, "find": "Sectlon", "replace": "Section", "reason": "OCR misread", "count": 2}
]
```

Run the same import again with `--corrections fixes.json` (or `corrections_path` for `ingest_mics`). A glossary can
be added with `--glossary glossary.json`, a list of `{term, definition, page}`.

### Step 8. Record who verified it

Once the records match the PDF, run the import one last time with
`--verified-by "Name, 2026-12-02"` and, if useful, `--verification-note "Checked all records against the PDF"`.
This is shown by `list_mics` and in the report.

### Step 9. Confirm it is loaded

Ask the assistant to call `list_mics`. Each document shows its jurisdiction, version, number of clauses and of
clauses needing a response, source and records hashes, `hash_check: passed`, the extraction method and who verified
it. Anything under `refused` failed its hash check and is not used. No restart is needed: the next tool call
picks up new or changed files.

### Updating to a new version

When the regulator issues a new version, import it as a new version file (same `--jurisdiction` and `--doc`, new
`--version`). The library then loads the highest version. A re-check against an earlier `mics-report.json` compares
each clause with the text hash stored in that report and marks clauses whose text changed. Keeping the old version
file is optional, for your own records.

## 3. Run a MICS review, step by step

Ask the assistant in plain words, for example:

> Prepare a response to the Macau CMS technical standard for this system, using the gli-readiness MICS tools.
> Write the findings to `regulator-response/findings.json` and the package to `./regulator-response`. Add the GLI
> review in `./gli-review/.../report.json`.

The assistant then:

1. **Checks the library.** `list_mics` shows the loaded documents, versions and hash checks. Confirm they are the
   versions you expect.
2. **Gets the checklist.** `mics_checklist` (`{"jurisdiction": "Macau"}`, or `{"documents": ["MICS-MACAU-CMS"]}`)
   returns the clauses that need a response, word for word, page by page, 30 at a time (`offset` and `limit`).
   `include_informative: true` also lists the informative clauses. `get_mics_requirement` and `search_mics` look up
   single clauses.
3. **Reviews your code and documents** and records one finding per clause, in the same format as for GLI
   ([USAGE.md section 7](USAGE.md#7-findings-format-and-statuses)), with one addition: `third_party_needed`, a list
   of `{document, provider?, reason?}` for documents only a third party can supply, such as a test laboratory
   report, a data centre's access-control certificate or a supplier's change log.
4. **Checks the findings.** `validate_mics_findings` reports any invalid findings and returns
   `outstanding_third_party`: each document still needed, with an `ask_user` sentence.
5. **Asks you for each third-party document.** For each one, give the document's name, provider, file name or
   location, date, and the clauses it covers. The assistant passes them as `third_party_documents`, for example:

   ```json
   [{"name": "Access control attestation 2026", "provider": "Hosting Co", "reference": "docs/attest.pdf",
     "date": "2026-10-01", "covers": ["MICS-MACAU-CMS:3.1.2"], "summary": "Data centre physical access controls"}]
   ```

   If you don't have a document yet, say so. The package is still built, and the document is listed as
   outstanding in the PDF and in `02-third-party-documents.md`.
6. **Builds the package.** `build_regulator_package` with the scope (`{"standards": ["MICS-MACAU-CMS"]}`), the
   findings (or `findings_path`), the product, the third-party documents and `output_dir`. Optionally:
   `gli_report_path` (or `gli_report`) to add a signed GLI review as an appendix, and `previous_report_path` (or
   `previous_report`) for a re-check.
7. **Tells you where the files are.** In local mode the tool returns the folder, every file written and
   `key_files`, and the assistant gives you the full paths of the folder, the PDF and `mics-report.json`. If any
   third-party documents are still outstanding, it asks for them again.

Findings that are invalid (unknown clause id, missing status, a third-party document that covers an unknown clause)
stop the build with a list of problems. Outstanding third-party documents do not.

## 4. The package and where the files are

Written to `<output_dir>/regulator-response-<jurisdiction>-<product>-<date>/`. In local mode the tool returns the
full paths in `written` and `key_files` (`regulator_pdf`, `recheck_report_json`, and what a re-check needs). In
hosted mode the files come back as content (the PDF base64-encoded) and the assistant saves them and tells you
where.

| File | What it is |
| --- | --- |
| `00-regulator-report.pdf` | **The presentation-ready report.** Summary with document and hash table; a line-by-line response to every clause (the regulator's text quoted, the response, where it is met, the reviewer's note, what is still needed, third-party documents); the third-party register and what is outstanding; open items; the GLI appendix if a GLI report was given; files and how to re-check |
| `01-response-matrix.csv` / `.md` | One row per clause, informative ones included |
| `02-third-party-documents.md` | Documents supplied, the clauses each covers, and documents still outstanding |
| `03-open-items-and-remediation.md` | Clauses that do not meet the text yet or need evidence, with suggested fixes |
| `mics-report.json` | Signed report: findings, the MICS documents' source and records hashes, third-party lists, the GLI summary. **Keep it unchanged for the re-check** |

Responses read "Appears to meet", "Partly meets", "Does not meet yet", "Evidence needed", "Not applicable" or "Not
reviewed".

**Files you need to re-check later:**

- `mics-report.json` from this package, unchanged
- the same signing key (`GLI_MCP_SIGNING_KEYS`) on the server that runs the re-check
- the same MICS document version in the MICS library (or the new version, to see which clauses changed)
- the same scope

Keep the whole folder anyway, and keep the third-party documents you referenced.

## 5. Re-check after changes

> Re-check this system against the earlier Macau response in `regulator-response/.../mics-report.json` and write
> a new package to `./regulator-response`.

The assistant passes the earlier `mics-report.json` to `start_recheck` (`previous_report_path`), which verifies its
signature and returns every earlier clause to look at again (or only open ones with `mode: "open_only"`), with the
earlier response and the third-party documents supplied last time. It then calls `build_regulator_package` with
the new findings, the same scope, the third-party documents again (plus any new ones) and the earlier report as
`previous_report_path`. Changes are labelled as for GLI: resolved, improved, still open, regressed, not
re-checked, new in scope, clause changed ([USAGE.md section 5](USAGE.md#5-re-check-after-changes)).

## 6. Import options

| `tools/import_mics.py` | `ingest_mics` | Meaning |
| --- | --- | --- |
| `--pdf` | `pdf_path` | The regulator's PDF (for `ingest_mics`, inside the working folder) |
| `--jurisdiction` | `jurisdiction` | Jurisdiction name, for example `Macau` |
| `--doc` | `document_id` | Short document id, for example `CMS` gives `MICS-MACAU-CMS` |
| `--title`, `--version` | `title`, `version` | Document title and version (required) |
| `--issuer`, `--issue-date`, `--source-url` | `issuer`, `issue_date`, `source_url` | Shown in the report |
| `--page-offset` | `page_offset` | Printed page number = PDF page minus this |
| `--skip-pages` | `skip_pages` | PDF pages to leave out: cover, contents, blank pages |
| `--stop-heading` | `stop_heading` | Chapter heading to stop at, for example the glossary |
| `--informative-chapters` | `informative_chapters` | Chapters quoted but needing no response |
| `--corrections` | `corrections_path` | JSON list of `{page, find, replace, reason, count?}` fixes to the extracted text |
| `--glossary` | `glossary_path` | JSON list of `{term, definition, page}` |
| `--verified-by`, `--verification-note` | `verified_by`, `verification_note` | Who checked the records against the PDF, once checked |
| `--library` | (uses `GLI_MICS_DIR`) | Library folder. Defaults to `GLI_MICS_DIR`, else `<repo>/mics` |
| `--ocr-cache` | (none) | Folder to keep OCR output between runs, so a re-import after corrections is quick |

## 7. Tools

| Tool | Purpose |
| --- | --- |
| `list_mics` | Loaded MICS documents, hash checks, refused files |
| `mics_checklist` | Clauses needing a response, by jurisdiction or document id, paged |
| `get_mics_requirement` | One clause word for word, with page and hash |
| `search_mics` | Word search across loaded MICS documents, optionally for one jurisdiction |
| `validate_mics_findings` | Checks findings, lists third-party documents still needed with an `ask_user` prompt |
| `build_regulator_package` | Builds the package above |
| `start_recheck` | Shared with GLI: given a `mics-report.json`, returns the clauses to look at again |
| `ingest_mics` | Imports a PDF into the library (local mode only) |

## 8. Troubleshooting

| Problem | Fix |
| --- | --- |
| `'pdftotext' is not installed` or `'tesseract' is not installed` | Install `poppler-utils` and `tesseract-ocr` (step 2) |
| `Import refused: Correction on page ... matched N times` | A correction's `find` text did not match exactly once (or `count` times) on its page. Check the page number and the exact text in the review file |
| `list_mics` shows no documents | The server's `GLI_MICS_DIR` is not the folder you imported into. Set it in the MCP client configuration and restart the client |
| A document is listed under `refused` | The file was changed after import, so its hashes no longer match. Import it again from the PDF; never edit the JSON |
| `No MICS documents loaded for '<name>'` | The jurisdiction name doesn't match any loaded document. `list_mics` shows the loaded jurisdictions |
| `ingest_mics only runs when the server runs locally` | The server is in HTTP mode. Run `tools/import_mics.py` on the server's machine instead |
| `'<path>' is outside the working folder` | Move the PDF (or corrections file) inside `GLI_MCP_WORKDIR`, or use the command-line import |
| Re-check says the earlier report could not be verified | `GLI_MCP_SIGNING_KEYS` changed since that report, or the file was edited. Keep old keys listed after the new one |
