# Supported standards

This page lists every GLI document the project works with. `scripts/build_catalogue.sh` imports all of them into
the catalogue from your own copies of the PDFs ([BUILDING_THE_CATALOGUE.md](BUILDING_THE_CATALOGUE.md) lists the
file names). No GLI, CIS or ISO text is in this repository (see [NOTICE.md](../NOTICE.md)).

What "catalogued" gives you, for every document below: each requirement (or, for policies, each headed paragraph)
quoted word for word with its number, page and version, checked word for word against the PDF when it is imported.
The MCP tools can look it up, search it, review against it and put it in a submission package.

What differs between documents is the **interpretation notes** (applicability, code or process, how it would
likely be verified, evidence to prepare). These are written separately and labelled as interpretation. Documents
without notes can still be reviewed: the tools quote the GLI text and you, or your assistant, judge the evidence
against it, but the checklist has no pre-written "evidence likely needed" hints.

The language column records the languages listed by the maintainers for GLI's published editions. The catalogue
is built from the **English** PDFs only.

## GLI technical standards

| Standard | Title | Version | Languages | Interpretation notes |
| --- | --- | --- | --- | --- |
| GLI-11 | Gaming Devices | 3.0 | | Yes |
| GLI-12 | Progressive Jackpots | 3.0 | EN/ES | Yes |
| GLI-13 | Monitoring and Control Systems and Validation Systems | 3.0 | | Yes |
| GLI-14 | Finite Scratch Ticket and Pull-Tab Systems | 2.2 | EN/ES/PT | Yes |
| GLI-15 | Electronic Bingo and Keno Systems | 1.3 | | Yes |
| GLI-16 | Cashless Systems and Technologies | 3.0 | | Yes |
| GLI-17 | Bonusing Systems in Casinos | 1.3 | | Yes |
| GLI-18 | Promotional Systems in Casinos | 2.1 | | Yes |
| GLI-19 | Interactive Gaming Systems | 4.0 | English only | Yes |
| GLI-20 | Kiosks | 2.0 | | Yes |
| GLI-21 | Client-Server Systems | 2.2 | | Yes |
| GLI-24 | Electronic Table Game Systems | 1.3 | | Yes |
| GLI-25 | Dealer Controlled Electronic Table Games | 1.2 | | Yes |
| GLI-26 | Wireless Systems | 2.0 | | Yes |
| GLI-28 | Player User Interface Systems | 1.0 | | Yes |
| GLI-29 | Card Shufflers and Dealer Shoes | 1.0 | | Yes |
| GLI-31 | Electronic Raffle Systems | 1.1 | | Yes |
| GLI-33 | Event Wagering Systems | 2.0 | English only | Yes |
| GLI-LGS | Live Gaming Studio Guide | 1.0 | | Yes |

## GLI Gaming Security Framework (GSF)

| Module | Title | Version | Languages | Interpretation notes |
| --- | --- | --- | --- | --- |
| GLI-GSF-1 | GIS Common Controls Audit (with CIS Controls v8.1.2 safeguard wording) | 1.1 | EN/ES/PT | Yes |
| GLI-GSF-2 | Gaming Technical Security (GTS) Assessment | 1.0 | EN/ES/PT | Yes |
| GLI-GSF-3 | GIS Vendors Audit | 1.0 | EN/ES | Yes |
| GLI-GSF-4 | GIS Land-based Audit | 1.0 | EN/ES | Yes |
| GLI-GSF-5 | GIS Online Audit | 1.0 | EN/ES/PT | Yes |

## GLI guides and policies

| Document | Catalogue key | Version | Languages | Interpretation notes |
| --- | --- | --- | --- | --- |
| Change Management Program Guide | GLI-CMP | 1.0 | EN/ES | Yes |
| Composite Submission Requirements | GLI-CSR (this tool's key: GLI gives the document no short designation) | 2.0 | EN/ES | Yes (see the clause-number caveat below) |
| ISO/IEC 27001 Audit Process Policy | GLI-PC-PS-003 | revised 2026-03-12 | | No: reference only |
| Impartiality Policy | GLI-PC-PS-001 | revised 2026-03-12 | | No: reference only |
| Complaint and Appeals Procedure | GLI-WI-PS-008 | revised 2026-03-12 | | No: reference only |
| Rules for use of Certification Mark and Logo | GLI-WI-PS-010 | revised 2023-12-14 | | No: reference only |
| Candidate Privacy Notice | GLI-FM-HR-163 | dated 2022-03-30 | | No: reference only |

The guides are imported like the standards. The five policies and notices have no clause or version numbers, so
each is keyed by GLI's document ID and versioned by its revision date, and each headed paragraph is a record keyed
`p<page>.<n>` (the PDF page and the order of the heading on it). They describe how GLI runs its ISO/IEC 27001
certification and recruiting, so they are reference material rather than requirements a product is reviewed
against, and `suggest_scope` never suggests them.

Composite Submission Requirements notes describe what to include in a submission to GLI. 42 of its 52 clause
numbers were inferred from their position (see below), so each note is keyed to the catalogue's number, not
necessarily the number printed in the PDF: check the clause number against the PDF before citing it.

## Other

| Document | Version | How it is used |
| --- | --- | --- |
| CIS Critical Security Controls | 8.1.2 | Full safeguard wording behind GSF-1's CIS controls (optional second argument to the build script) |

## How some documents are read

A few PDFs need help to read, and the build records every case in the catalogue file's
`extraction.verification.note`:

- **Clause numbers drawn as images** (GLI-20, GLI-33, Composite Submission Requirements): the numbers are read by
  OCR (tesseract). Where OCR cannot read a number reliably, it is taken from its position in the section, because
  GLI numbers clauses 1, 2, 3 ... within each section. Each such number is listed. For Composite Submission
  Requirements most numbers are small, low-resolution images, so most are taken from the sequence: check them
  against the PDF before relying on a clause number.
- **Clause numbers GLI misprinted**: GLI-15 v1.3 prints clause 1.3.1 as "13.1", and GLI-17 v1.3 prints the first
  clause of section 2.4 as "3.4.1". They are read as 1.3.1 and 2.4.1; the clause text is unchanged.
- **Text under a section heading before its first clause** (for example an introduction or a "General Note") is
  kept word for word as a section record keyed by the section number, such as `GLI-25:2.1`.

## Not covered

- Jurisdictional MICS and regulator technical standards are not GLI documents. Load them yourself with the MICS
  overlay ([MICS.md](MICS.md)).
- ISO/IEC and other external standards named in GLI clauses are named, but none of their text is held.
