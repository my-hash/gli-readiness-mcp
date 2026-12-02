# GLI Readiness MCP

An open-source [Model Context Protocol](https://modelcontextprotocol.io) server that helps developers, suppliers and
gaming operators get ready for a GLI audit. Your AI assistant (for example Claude) uses it to:

1. **Look up GLI requirements**, quoted word for word with clause number, page and version.
2. **Review your code and documents** against them and record gaps, with suggested fixes.
3. **Build a submission package** of evidence and documentation to hand to GLI, led by a presentation-ready PDF
   report of what appears to meet the GLI text and what does not meet it yet.
4. **Re-check** a later version of your code against an earlier report and show what was resolved, what is still
   open and what regressed.
5. **Overlay a regulator's MICS** (Minimum Internal Control Standards) or technical standard: import the
   regulator's PDF under a jurisdiction name, then build a line-by-line response to every clause for the regulator,
   with the third-party documents it relies on, combined with the GLI review into one report.

> **You supply the standards.** This repository contains no MICS, GLI, CIS or ISO document text, because those
> documents are copyrighted. It is the operator's responsibility to obtain the **latest** versions of the
> jurisdiction's MICS or technical standards, the GLI standards, the CIS Controls and any ISO/IEC or other standards
> they reference, and to make them available to the tool (see [NOTICE.md](NOTICE.md)). The tool reviews only against
> the versions you load and cannot tell whether a newer one has been issued.

> **This is not GLI certification.** The tool never says pass, fail or compliant. It prepares a readiness review
> and evidence; only GLI or an independent test laboratory can test and certify. The same applies to a MICS response: only the
> regulator decides whether its standard is met.

## Standards covered

| Standard | Title | Version |
| --- | --- | --- |
| GLI-11 | Gaming Devices | 3.0 |
| GLI-16 | Cashless Systems and Technologies | 3.0 |
| GLI-18 | Promotional Systems in Casinos | 2.1 |
| GLI-19 | Interactive Gaming Systems | 4.0 |
| GLI-29 | Card Shufflers and Dealer Shoes | 1.0 |
| GLI-33 | Event Wagering Systems | 2.0 |
| GLI-GSF-1 | GIS Controls Audit: Common Controls (with CIS Controls v8.1.2) | 1.1 |
| GLI-GSF-2 | Gaming Technical Security (GTS) Assessment | 1.0 |
| GLI-GSF-4 | GIS Audit: Landbased Gaming Controls | 1.0 |
| GLI-GSF-5 | GIS Controls Audit: Online Gaming Controls | 1.0 |

**The GLI and CIS text is not in this repository**, because it is copyrighted (see [NOTICE.md](NOTICE.md)). GLI
publishes its standards free of charge. You download the PDFs, and one script builds the catalogue on your machine.

## Quick start

```bash
git clone <this repo> gli-readiness-mcp && cd gli-readiness-mcp
python3 -m pip install -r server/requirements.txt pdfplumber jsonschema   # plus poppler-utils (pdftotext); tesseract for GLI-33

# 1. Build the catalogue from your own copies of the PDFs
scripts/build_catalogue.sh ~/Downloads/gli-pdfs  ~/Downloads/CIS_Controls_Guide_v8.1.2.pdf

# 2. Check it
cd server && python3 -m pytest -q tests && cd ..

# 3. Connect it to Claude Code, from the project you want to review
claude mcp add gli-readiness \
  -e PYTHONPATH="$PWD/server" -e GLI_CATALOGUE_DIR="$PWD/catalogue" \
  -e GLI_MCP_WORKDIR=/path/to/your/project -e GLI_MCP_SIGNING_KEYS="local:$(openssl rand -hex 32)" \
  -- python3 -m gli_mcp.server
```

Then ask Claude, in your project:

> Run a GLI readiness review of this codebase. It's an online casino platform with a player wallet.
> Use the gli-readiness tools and write the submission package to `./gli-review`.

Full instructions, including Claude Desktop setup and every tool: **[docs/USAGE.md](docs/USAGE.md)**.

### Add a jurisdiction's MICS

```bash
# 1. Import the regulator's PDF (your own copy) under a jurisdiction name: processed, hashed, written to the library
python3 tools/import_mics.py --pdf ~/Downloads/regulator-standard.pdf --jurisdiction Macau --doc CMS \
    --title "Casino Management System Technical Standards" --version 1.0 --issuer DICJ
# 2. Check the records against the PDF using the .review.md file it writes, fix with --corrections, import again
# 3. Make sure the server sees the same library folder: add -e GLI_MICS_DIR=/abs/path/mics to `claude mcp add`
```

The server loads and re-verifies the library on every call, so no restart or rebuild is needed. Then ask:

> Prepare a response to the Macau CMS technical standard for this system, using the gli-readiness MICS tools,
> and write the package to `./regulator-response`.

The assistant asks for any third-party documents the response relies on, and gives you the full paths of the
regulator PDF (`00-regulator-report.pdf`) and `mics-report.json` (keep it for re-checks). Step-by-step guide:
**[docs/MICS.md](docs/MICS.md)**.

## Documentation

| Document | What it covers |
| --- | --- |
| [docs/USAGE.md](docs/USAGE.md) | Install, connect to Claude Code or Claude Desktop, run a review, re-check, every tool with examples |
| [docs/BUILDING_THE_CATALOGUE.md](docs/BUILDING_THE_CATALOGUE.md) | Which PDFs to download, building and verifying the catalogue, importing a new GLI revision |
| [docs/MICS.md](docs/MICS.md) | Loading a jurisdiction's MICS step by step, running a MICS review, third-party documents, outputs and re-checks |
| [docs/DESIGN.md](docs/DESIGN.md) | How it works, the ground rules, finding statuses, the report and `report.json` formats |
| [server/README.md](server/README.md) | Server configuration and deployment (Docker) |
| [examples/sample-casino](examples/sample-casino) | A small test codebase with planted gaps, and an end-to-end test script |
| [CONTRIBUTING.md](CONTRIBUTING.md) | How to contribute |

## Repository layout

```
server/        the MCP server (Python), tests, Dockerfile
tools/         PDF import tools: parsers, word-for-word verifier, OCR helper, annotation tools, import_mics.py
scripts/       build_catalogue.sh
catalogue/     schema/ and annotations/ (interpretation notes); the built catalogue goes here too (git-ignored)
examples/      sample-casino test fixture
mics/          your MICS library (git-ignored: it holds the regulator's text)
docs/          documentation
```

## Licence

MIT, see [LICENSE](LICENSE). Fork it and use it as you like. The licence covers this repository's code and notes,
not the MICS, GLI, CIS or ISO documents.
