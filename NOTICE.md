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

## Regulators' MICS and ISO standards are not included either

- **Jurisdictional MICS and technical standards** are usually copyright the regulator that issues them. The
  repository ships only the import tool (`tools/import_mics.py`). Your MICS library (`mics/`, or the folder in
  `GLI_MICS_DIR`) holds the regulator's text and is excluded by `.gitignore`. Do not commit it to a public fork
  unless the regulator's terms allow it.
- **ISO/IEC and other external standards** named by GLI clauses (for example ISO/IEC 27001) are sold by their
  publishers. The tool names them where a GLI clause cites them, but holds none of their text.

## The operator's responsibility

It is the operator's responsibility to obtain the **latest** versions of the MICS or technical standards for each
jurisdiction, the GLI standards, the CIS Controls and any ISO/IEC or other referenced standards, from the regulator
or publisher, under that publisher's terms, and to load them into the tool before each review. The tool reviews
only against the versions it is given and cannot tell whether a newer version has been issued. A review against an
out-of-date document can miss requirements.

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
