# Notices

## Third-party standards are not included

This repository does **not** contain the text of any GLI standard or of the CIS Critical Security Controls.

- **GLI standards** (GLI-11, GLI-16, GLI-18, GLI-19, GLI-29, GLI-33 and the GLI Gaming Security Framework
  modules GSF-1, GSF-2, GSF-4 and GSF-5) are copyright Gaming Laboratories International, LLC, all rights
  reserved. GLI makes them available free of charge from its website. Download them yourself and build the
  catalogue locally with `scripts/build_catalogue.sh` (see `docs/BUILDING_THE_CATALOGUE.md`).
- **CIS Critical Security Controls** are copyright the Center for Internet Security, Inc., licensed
  CC BY-NC-ND 4.0. Commercial use needs CIS's permission. Download the guide from CIS yourself.

The built catalogue (`catalogue/index.json`, `catalogue/GLI-*/`, `catalogue/CIS-Controls/`) is excluded by
`.gitignore`. Do not commit it to a public fork.

## What is included

- Source code, import tools and the catalogue JSON schema (MIT licence).
- `catalogue/annotations/`: interpretation notes written with an AI (Claude), one per GLI clause, keyed by clause id.
  They are **not** GLI text or GLI guidance. Each note stores a hash of the clause text it was written for, so a
  note is flagged as stale if GLI revises the clause. MIT licence.

## Not affiliated

This project is independent and is not affiliated with, endorsed by or certified by Gaming Laboratories
International, LLC or the Center for Internet Security. "GLI" and "CIS" are used only to identify the documents
the tool works with. Using this tool is not GLI certification and does not replace testing by GLI or any
independent test laboratory.
