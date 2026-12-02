# Contributing

Thanks for helping. Fixes, new standards, better interpretation notes and better docs are all welcome.

## Ground rules

1. **Never commit GLI or CIS text.** That includes built catalogue files, PDFs, text extracted from them, and
   long quotes in issues, notes, tests or docs. `.gitignore` covers the built files; check `git status` before you
   commit. Refer to a clause by its id (for example `GLI-19:2.5.2`).
2. **Never invent requirements.** Everything the tool says GLI requires must come from the catalogue built from
   GLI's own PDFs. Interpretation stays in `catalogue/annotations/`, labelled as interpretation.
3. **No certification language.** The tool prepares readiness reviews. It never says pass, fail, compliant or
   certified.

## Setup

```bash
python3 -m pip install -r server/requirements.txt pdfplumber jsonschema pytest
scripts/build_catalogue.sh <your GLI PDFs folder> [<CIS guide>]
cd server && python3 -m pytest -q tests
```

The tests need a built catalogue; without one they are skipped. The end-to-end example in
`examples/sample-casino/run/review_run.py` runs the full tool flow over HTTP.

## Interpretation notes

Notes live in `catalogue/annotations/<STD>/<version>.json`, one entry per record id. When you change one:

- Base `evidence_needed` and `condition` on the clause wording only. Don't add numbers or limits that aren't in
  the clause; `tools/review_annotations.py` flags numbers that don't appear in the clause text.
- Keep `text_sha256` equal to the SHA-256 of the clause text you wrote the note for.
- Run `python3 tools/review_annotations.py` and make sure nothing new is flagged.
- In the pull request, say which clause and why, without pasting the clause text.

## Code changes

- Keep the server stateless and read-only towards user code.
- Add a test in `server/tests/` for any change to the ground rules, statuses, re-check logic or report format.
- If you change `report.json`, bump `REPORT_FORMAT_VERSION` in `server/gli_mcp/assessment.py` and keep older
  reports readable for re-checks.

## New GLI revisions and standards

See [docs/BUILDING_THE_CATALOGUE.md](docs/BUILDING_THE_CATALOGUE.md#6-importing-a-new-gli-revision).

## Licence

By contributing you agree that your contribution is licensed under the MIT licence in [LICENSE](LICENSE).
