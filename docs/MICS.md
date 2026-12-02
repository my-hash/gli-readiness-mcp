# Jurisdictional MICS and technical standards

Besides the GLI catalogue, the server can hold a **MICS library**: a regulator's Minimum Internal Control Standards
or technical standard, imported from the regulator's PDF under a jurisdiction name. For each MICS document you get
a separate, line-by-line response for the regulator: every clause quoted word for word, the response to it, and
where it is met. Where the response relies on documents from a third party (a hosting provider, a test laboratory,
a supplier), the assistant asks you for them and they are listed in the same report. A signed GLI review can be
attached, so the regulator gets one unified report.

> The output is a readiness response, not an approval. Only the regulator decides whether its standard is met.
> The reports never say pass, fail, compliant or certified.

## 1. The library and its rules

- One JSON file per document version: `<GLI_MICS_DIR>/<JURISDICTION>/<DOCUMENT>/<version>.json` (default folder
  `<repo>/mics`). Document ids look like `MICS-MACAU-CMS`, clause ids like `MICS-MACAU-CMS:4.1.10`.
- Every record stores the regulator's text word for word, its SHA-256, its clause number and its page. The file
  stores the source PDF's SHA-256 and a hash over all records.
- **Loaded at call time.** Nothing is built into the server. Every MICS tool call loads the folder and re-checks
  every hash; a file edited after import is refused (`list_mics` shows it under `refused`). The folder is re-read
  only when a file in it changes.
- Clauses with a modal verb (shall, must, should, may, required) need a response. Others, and any chapter you mark
  as informative (for example an introduction), are quoted in the report but need no response.
- **The library holds the regulator's text.** Regulators' documents are usually copyrighted. `mics/` is
  git-ignored: keep the library out of public repositories unless the regulator's terms allow it.

## 2. Import a document

Requirements: `poppler-utils` (`pdftotext`, `pdfinfo`, `pdftoppm`), and `tesseract-ocr` for scanned PDFs.

From the command line:

```bash
python3 tools/import_mics.py --pdf ~/Downloads/regulator-standard.pdf \
    --jurisdiction Macau --doc CMS --title "Casino Management System Technical Standards" --version 1.0 \
    --issuer DICJ --page-offset 4 --skip-pages 1 3 4 --stop-heading GLOSSARY --informative-chapters ES 1 \
    --ocr-cache /tmp/ocr-cache
```

or, in local mode, ask the assistant to call `ingest_mics` with the same values (the PDF must be inside the working
folder).

| Option | Meaning |
| --- | --- |
| `--page-offset` | Printed page number = PDF page minus this (4 when PDF page 5 is printed "Page 1") |
| `--skip-pages` | PDF pages to leave out: cover, contents, blank pages |
| `--stop-heading` | Chapter heading to stop at, for example the glossary |
| `--informative-chapters` | Chapters quoted but needing no response |
| `--corrections` | JSON list of `{page, find, replace, reason, count?}` fixes to the extracted text |
| `--glossary` | JSON list of `{term, definition, page}` |
| `--verified-by`, `--verification-note` | Who checked the records against the PDF, once checked |

**How the text is extracted.** If the PDF has a text layer it is used directly. Otherwise each page is OCR'd at
300 dpi, and every word OCR was less than 80% sure of is listed. Running headers and footers are removed. Numbered
items become records (`4.1.10`); unnumbered paragraphs become `4.1-P1`, `4.1-P2`; lettered sub-items stay inside
their parent clause.

**Check before you rely on it.** The import writes a `.review.md` beside the JSON: the uncertain words, a word
count check (every word on the page is either in a record, a heading, or a removed header), the removed lines and
every record. Compare the records with the PDF, above all for OCR. Fix mistakes with a corrections file, never by
editing the JSON (that breaks the hashes and the file is refused). Each correction must match exactly once (or
`count` times), or the import stops. Then run the import again and record who verified it with `--verified-by`.

## 3. Build the regulator response

Ask the assistant, for example:

> Prepare a response to the Macau CMS technical standard for this system, using the gli-readiness MICS tools.
> Write it to `./regulator-response` and add the GLI review in `./gli-review/.../report.json`.

The assistant then:

1. `list_mics`: shows the loaded documents, versions and hash checks.
2. `mics_checklist` (`{"jurisdiction": "Macau"}`): the clauses that need a response, word for word, page by page.
   `get_mics_requirement` and `search_mics` look up single clauses.
3. Reviews your code and documents and records one finding per clause, in the same format as for GLI
   ([USAGE.md section 7](USAGE.md#7-findings-format-and-statuses)), with one addition: `third_party_needed`, a list
   of `{document, provider?, reason?}` for documents only a third party can supply.
4. `validate_mics_findings`: checks the findings and returns `outstanding_third_party`, each with an `ask_user`
   sentence. **The assistant asks you for each document.** You give its name, file name or location, date, and the
   clauses it covers; the assistant passes them as `third_party_documents`:
   `[{"name": "Access control attestation 2026", "provider": "Hosting Co", "reference": "docs/attest.pdf",
   "date": "2026-10-01", "covers": ["MICS-MACAU-CMS:3.1.2"]}]`.
5. `build_regulator_package` with the scope (`{"standards": ["MICS-MACAU-CMS"]}`), findings, product, third-party
   documents and, optionally, `gli_report_path` (or `gli_report`) and `previous_report_path` for a re-check.

## 4. The package

Written to `<output_dir>/regulator-response-<jurisdiction>-<product>-<date>/`. The tool returns the full paths in
`key_files`.

| File | What it is |
| --- | --- |
| `00-regulator-report.pdf` | The presentation-ready report: summary with document and hash table; a line-by-line response to every clause (the regulator's text quoted, the response, where it is met, the reviewer's note, what is still needed, third-party documents); the third-party register and what is outstanding; open items; the GLI appendix if a GLI report was given; files and how to re-check |
| `01-response-matrix.csv` / `.md` | One row per clause, informative ones included |
| `02-third-party-documents.md` | Documents supplied, the clauses each covers, and documents still outstanding |
| `03-open-items-and-remediation.md` | Clauses that do not meet the text yet or need evidence, with suggested fixes |
| `mics-report.json` | Signed report: findings, the MICS documents' source and records hashes, third-party lists, the GLI summary. Keep it for the re-check |

Responses read "Appears to meet", "Partly meets", "Does not meet yet", "Evidence needed", "Not applicable" or "Not
reviewed".

## 5. Re-check

Pass the earlier `mics-report.json` to `start_recheck`, then to `build_regulator_package` as
`previous_report_path`. The re-check works as for GLI (resolved, still open, regressed, clause changed). If the
regulator issues a new version, import it as a new version file: the library loads the latest version and the
re-check marks clauses whose text changed.

## 6. Tools

| Tool | Purpose |
| --- | --- |
| `list_mics` | Loaded MICS documents, hash checks, refused files |
| `mics_checklist` | Clauses needing a response, by jurisdiction or document id, paged |
| `get_mics_requirement` | One clause word for word, with page and hash |
| `search_mics` | Word search across loaded MICS documents |
| `validate_mics_findings` | Checks findings, lists third-party documents still needed with an `ask_user` prompt |
| `build_regulator_package` | Builds the package above |
| `ingest_mics` | Imports a PDF into the library (local mode only) |
