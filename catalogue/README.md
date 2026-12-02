# Catalogue

This folder holds the GLI requirements catalogue the server works from.

**In the repository:**

- `schema/gli-standard.schema.json`: the JSON Schema every catalogue file must pass.
- `annotations/<STD>/<version>.json`: interpretation notes (applicability, code or process, how it would likely be
  verified, evidence to prepare). They contain no GLI text, only record ids, a hash of the clause text each note
  was written for, and the notes themselves.

**Built on your machine (git-ignored):** `index.json`, `GLI-*/<version>.json` and `CIS-Controls/8.1.2.json`. These
hold GLI and CIS text, which is copyrighted, so they are never committed. Build them with:

```bash
scripts/build_catalogue.sh <folder with the GLI PDFs> [<CIS Controls v8.1.2 guide>]
```

See [docs/BUILDING_THE_CATALOGUE.md](../docs/BUILDING_THE_CATALOGUE.md) for the PDFs to download, the checks the
build runs, the record format and how to import a new GLI revision.
