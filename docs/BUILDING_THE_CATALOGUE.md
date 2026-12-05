# Building the catalogue

The server works from a **catalogue**: machine-readable, word-for-word JSON records of the GLI standards. The GLI
and CIS text is copyrighted, so it is not in this repository. You build the catalogue on your own machine from
PDFs you download yourself.

## 1. What you need

- Python 3.10 or later, with `pdfplumber` and `jsonschema` (`pip install pdfplumber jsonschema`)
- poppler (`pdftotext`, `pdfinfo`): `sudo apt install poppler-utils` or `brew install poppler`
- tesseract OCR, for GLI-20, GLI-33 and Composite Submission Requirements (see below): `sudo apt install tesseract-ocr` or `brew install tesseract`

## 2. Download the PDFs

GLI publishes its standards free of charge on its website (gaminglabs.com, under Standards). Put these files in
one folder. The build script expects these exact file names, which are the names GLI used at the time of writing.
If GLI has renamed a file, rename your copy to match, or edit `scripts/build_catalogue.sh`.

| Document | File | Revision history (optional) |
| --- | --- | --- |
| GLI-11 v3.0 | `GLI-11-Gaming-Devices-V3-0.pdf` | `GLI-11-V3-0-Revision-History.pdf` |
| GLI-12 v3.0 | `GLI-12-v3-0-FINAL.pdf` | `GLI-12-v3-0-Revision-History.pdf` |
| GLI-13 v3.0 | `GLI-13-Monitoring-and-Control-Systems-and-Validation-Systems-v3-0.pdf` | `GLI-13-v3-0-Revision-History.pdf` |
| GLI-14 v2.2 | `GLI-14-v2-2-Standard.pdf` | `GLI-14-v-2-Revision-History.pdf` |
| GLI-15 v1.3 | `GLI-15-v1-3.pdf` | `GLI-15-v1-3-Revision-History.pdf` |
| GLI-16 v3.0 | `GLI-16-Cashless-Systems-and-Technologies-v3-0.pdf` | `GLI-16-v3-0-Revision-History.pdf` |
| GLI-17 v1.3 | `GLI-17-v1-3-Standard.pdf` | `GLI-17-v1-3-Revision-History.pdf` |
| GLI-18 v2.1 | `GLI-18-v2-1-Standard.pdf` | `GLI-18-v2-1-Revision-History.pdf` |
| GLI-19 v4.0 | `GLI-19-v4.0-Standards-for-Interactive-Gaming-Systems.pdf` | `GLI-19_v4-0-Revision-History.pdf` |
| GLI-20 v2.0 | `GLI-20-Kiosks-v2.0.pdf` | |
| GLI-21 v2.2 | `GLI-21-v2-2-Standard-Final.pdf` | `GLI-21-v2-2-Revision-History.pdf` |
| GLI-24 v1.3 | `GLI-24-v1-3-Standard.pdf` | `GLI-24-v1-3-Revision-History.pdf` |
| GLI-25 v1.2 | `GLI-25-v1-2-Standard.pdf` | `GLI-25-v1-2-Revision-History.pdf` |
| GLI-26 v2.0 | `GLI-26-Wireless-Systems-Standard-2-0.pdf` | |
| GLI-28 v1.0 | `GLI-28-Player-User-Interface-Systems-v1-0.pdf` | |
| GLI-29 v1.0 | `GLI-29-Card-Shufflers-and-Dealer-Shoes-v1-0-Final-2012-07-16.pdf` | |
| GLI-31 v1.1 | `GLI-31-Electronic-Raffle-Systems-v1-1.pdf` | `GLI-31-Revision-History-v1-1.pdf` |
| GLI-33 v2.0 | `GLI-33-v2.0-Standards-for-Event-Wagering-Systems.pdf` | `GLI-33-v2-0-Revision-History.pdf` |
| GLI-GSF-1 v1.1 | `GLI-GSF-1-v1.1-Gaming-Information-Security-GIS-Common-Controls-Audit-FINAL.pdf` | |
| GLI-GSF-2 v1.0 | `GLI-GSF-2-v1.0-Gaming-Technical-Security-GTS-Assessment-Final.pdf` | |
| GLI-GSF-3 v1.0 | `GLI-GSF-3-v1.0-Gaming-Information-Security-GIS-Vendors-Audit-FINAL.pdf` | |
| GLI-GSF-4 v1.0 | `GLI-GSF-4-v1.0-Gaming-Information-Security-GIS-Landbased-Audit-FINAL.pdf` | |
| GLI-GSF-5 v1.0 | `GLI-GSF-5-v1.0-Gaming-Information-Security-GIS-Online-Audit-FINAL.pdf` | |
| GLI-LGS v1.0 | `GLI-LGS-v1.0-Live-Gaming-Studio-Guide.pdf` | `GLI-LGS-v1-0-Revision-History.pdf` |
| Change Management Program Guide v1.0 (GLI-CMP) | `GLI-Change-Management-Program-Guide-v1.0.pdf` | |
| Composite Submission Requirements v2.0 (GLI-CSR) | `GLI-Composite-Submission-Requirements-V2.0.pdf` | |
| ISO/IEC 27001 Audit Process Policy (GLI-PC-PS-003) | `ISO_IEC-27001-Audit-Process-Policy-PC-PS-003.pdf` | |
| Impartiality Policy (GLI-PC-PS-001) | `Impartiality-Policy-PC-PS-001.pdf` | |
| Complaint and Appeals Procedure (GLI-WI-PS-008) | `Complaint-and-Appeals-Procedure-WI-PS-008.pdf` | |
| Rules for use of Certification Mark and Logo (GLI-WI-PS-010) | `Rules-for-use-of-Certification-Mark-and-Logo-Notification-Approval-WI-PS-010.pdf` | |
| Candidate Privacy Notice (GLI-FM-HR-163) | `GLI-Candidate-Privacy-Notice.pdf` | |

The script stops at the first missing file and names it. To build without a document, comment out its line in
`scripts/build_catalogue.sh`.

Optional, for GSF-1: the **CIS Controls v8.1.2 guide** from the Center for Internet Security (cisecurity.org).
GSF-1 lists CIS safeguards by number and title only; with the guide, the catalogue also holds the full safeguard
wording. Without it, GSF-1's CIS controls show titles only.

> **Licence check.** The CIS Controls guide is published under CC BY-NC-ND 4.0, and CIS requires prior approval
> for commercial use. GLI's PDFs carry an "All Rights Reserved" notice. Check that your use fits their terms. See
> [NOTICE.md](../NOTICE.md).

## 3. Build

```bash
scripts/build_catalogue.sh ~/Downloads/gli-pdfs ~/Downloads/CIS_Controls_Guide_v8.1.2.pdf
```

The script imports each standard with `tools/import_standard.py`, imports the CIS guide with
`tools/import_cis.py`, then runs `tools/review_annotations.py` to check the interpretation notes against the text
you built. The output goes into `catalogue/` (git-ignored):

```
catalogue/
  index.json                  which standards and versions are loaded; "current" is the highest version
  schema/                     JSON Schema every file must pass (in the repo)
  annotations/                interpretation notes (in the repo, no GLI text)
  GLI-19/4.0.json             one file per standard and version (built, not in the repo)
  CIS-Controls/8.1.2.json     CIS safeguards (built, not in the repo)
```

**About the CIS guide format.** The tested path is a plain-text export of the guide. Passing the PDF runs
`pdftotext` on it first. That path has not been tested against every printing of the guide, so if
`import_cis.py` reports missing or mismatched safeguards, export the guide to text yourself and pass the `.txt`
file instead.

**About clause numbers drawn as images (GLI-20, GLI-33, Composite Submission Requirements).** These PDFs draw
their clause numbers as small images, not text. The script imports them with `--ocr-clause-numbers`, which uses
`tools/ocr_clause_numbers.py` (tesseract) to read the numbers back in. For GLI-33 the import refuses to save if any
number is malformed or out of sequence within its section. GLI-20 and Composite Submission Requirements also use
`--infer-clause-numbers`: where OCR cannot read a number, it is taken from the clause's position in its section
(GLI numbers clauses 1, 2, 3 ... within each section), and every such number is listed in the file's
`extraction.verification.note`. Composite Submission Requirements uses tiny low-resolution images, so most of its
numbers come from the sequence: check them against the PDF before you cite one.

**About misprinted clause numbers.** GLI-15 v1.3 prints clause 1.3.1 as "13.1", and GLI-17 v1.3 prints the first
clause of section 2.4 as "3.4.1". The script passes `--misprint 13.1=1.3.1` and `--misprint 3.4.1=2.4.1`, which
read them as 1.3.1 and 2.4.1 and record the correction. The clause text is unchanged.

**About the guides and policies.** GLI-LGS and the Change Management Program Guide use the GSF layout and are
imported with `--parser gsf`. The five policies and notices have no clause or version numbers: `--parser reference`
(`tools/parse_reference.py`) makes one record per headed paragraph, keyed `p<page>.<n>`, and the file is versioned
by the document's revision date (for example `catalogue/GLI-PC-PS-003/2026-03-12.json`).

## 4. Verify

Every import checks itself:

1. **Word for word.** Every word of the PDF body is compared with the records. The import refuses to save if the
   output contains any word that is not in the PDF.
2. **Schema.** Each file is validated against `catalogue/schema/gli-standard.schema.json`.
3. **Notes.** `review_annotations.py` confirms every record has exactly one interpretation note whose
   `text_sha256` matches the text you built. A note that doesn't match is flagged **stale**.

Then run the tests:

```bash
cd server && python3 -m pytest -q tests
```

**Expected "missing words".** The word-for-word check lists words from heading lines and table column headers,
such as "REQUIREMENTS", "Term", "Descriptions" and "DEFINITIONS OF TERMS". These are kept in chapter and section
titles, not in record text, so they are expected. Any other missing word means the parser needs fixing.

**If notes come up stale** right after a fresh build, your PDF is probably a different printing from the one the
notes were written for. Compare the `source.sha256` field in your built file with the PDF you used, and check
GLI's site for a newer revision.

**Known oddities in GLI's own PDFs** (not extraction errors): in GSF-1, GIS-5.7.8 ends mid-sentence, and GIS-4.4.6
lists only items c. and d.

## 5. Record format

| Field | Source | Meaning |
| --- | --- | --- |
| `id` | built | `<standard>:<ref>`, for example `GLI-19:6.5.8` or `GLI-GSF-1:GIS-1.2.3`. Stays the same across versions, which is how revisions are compared |
| `ref` | GLI | GLI's own number: `2.7.2`, `A.2.3`, `GIS-1.2.3`, `CIS-6.3`, `LGIS-1.1.1` |
| `kind` | built | `clause` (GLI series), `section` (numbered GSF section), `control` (one row of a GSF control table), `control_heading`, `definition_table_row` |
| `chapter`, `section`, `group` | GLI | Where the record sits in the document |
| `title`, `text` | GLI, word for word | GLI's heading and wording. Sub-items (a, b, i, ii) and NOTEs start on new lines |
| `page` | GLI | Printed page number for the GLI series, PDF page for GSF modules |
| `applies_to_gig` | GLI | GSF-1 only: the Gaming Implementation Group (GIG1, GIG2, GIG3) |
| `normative` | derived | True if the text contains "shall" or "must", or if it is a GSF control. A filter, not a judgement |
| `references` | derived | Other standards named in the text (GLI-xx, ISO/IEC, FIPS, OWASP, CVSS and so on) |

Each file also records the source PDF's SHA-256, page count, extraction date and the result of the word-for-word
check.

### Interpretation notes (`catalogue/annotations/<STD>/<version>.json`)

These are **interpretation**, written by the project's contributors (drafted with an AI assistant and checked
with `review_annotations.py`), and kept apart from GLI's text. They are always labelled as interpretation in tool
output. Each entry is keyed by record `id`:

- `applicability`: `requirement`, `conditional` (with a `condition` drawn from the clause) or `informative`
- `domain`: `code`, `hardware`, `process`, `mixed` or `n/a`
- `verification`: how a test lab or auditor would likely check it (code_review, functional_test,
  configuration_review, hardware_inspection, documentation_review, process_audit, report_review)
- `evidence_needed`: what to prepare, drawn only from the clause wording
- `text_sha256`: hash of the GLI text the note was written for

Where the GLI text leaves a call unclear, the note is marked `informative` or `conditional` as a judgement call.
These are the first notes to revisit, and corrections are welcome (see [CONTRIBUTING.md](../CONTRIBUTING.md)).

## 6. Importing a new GLI revision

```bash
python3 tools/import_standard.py --pdf <new.pdf> --std GLI-19 \
  --title "Standards for Interactive Gaming Systems" --version 4.1 \
  --date 2027-05-01 --date-label "Revision Date" --revision-history <history.pdf>
```

The tool parses the PDF (`tools/parse_gli_v2.py` for the GLI series, `tools/parse_gsf.py` for GSF modules), runs
the word-for-word and schema checks, compares the result with the latest version already loaded, writes
`catalogue/GLI-19/diff-4.0-to-4.1.json` (records added, removed and changed, with old and new text) and updates
`index.json`. Re-running the import for a version that is already loaded overwrites it. `--force` overrides the
import's refusals (words not in the PDF, OCR problems): use it only to inspect output, never for a catalogue you
rely on.

Then:

1. Run `python3 tools/review_annotations.py`. Notes for changed clauses are now stale. Rewrite them in
   `catalogue/annotations/GLI-19/4.1.json` (copy the 4.0 file as a start; `tools/build_annotations.py` helps).
2. Use the `compare_versions` tool to see the change list from your AI assistant.
3. Clause numbers can change between versions. Read "removed" and "added" together, and confirm against GLI's
   revision history PDF.

Older reports keep working: findings carry the version and text hash they were made against, and a re-check
flags any clause whose text changed (`clause_changed`).

A new standard that this project doesn't yet cover needs a line in `scripts/build_catalogue.sh`, annotations, and
possibly a scope rule in `server/gli_mcp/assessment.py`. The parsers were written against the GLI series and GSF
layouts; a document with a different layout may need parser changes.
