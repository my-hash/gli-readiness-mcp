"""Process and hash a regulator's MICS or technical standard PDF into the MICS library.

  python3 tools/import_mics.py --pdf macau-cms.pdf --jurisdiction Macau --doc CMS \
      --title "Casino Management System Technical Standards" --version 1.0 --issuer DICJ \
      --page-offset 4 --skip-pages 1 3 4 --stop-heading GLOSSARY --informative-chapters ES 1 \
      [--corrections fixes.json] [--glossary glossary.json] [--verified-by "J. Smith, 2026-12-02"]

Writes <library>/<JURISDICTION>/<DOC>/<version>.json and a .review.md beside it (default library: ./mics, or
GLI_MICS_DIR). Uses the PDF's text layer if it has one, otherwise OCR (tesseract). Read the review file, check the
records against the PDF, put fixes in the corrections file and run again. The library holds the regulator's text:
keep it out of public repositories unless the regulator's terms allow it.
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from gli_mcp.mics import mics_dir
from gli_mcp.mics_import import ImportError_, import_mics

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--pdf", required=True)
ap.add_argument("--jurisdiction", required=True)
ap.add_argument("--doc", required=True, help="short document id, e.g. CMS -> MICS-MACAU-CMS")
ap.add_argument("--title", required=True)
ap.add_argument("--version", required=True)
ap.add_argument("--issuer", default="")
ap.add_argument("--issue-date", default="")
ap.add_argument("--source-url", default="")
ap.add_argument("--page-offset", type=int, default=0, help="printed page = PDF page minus this")
ap.add_argument("--skip-pages", type=int, nargs="*", default=[], help="PDF pages to leave out (cover, contents)")
ap.add_argument("--stop-heading", help="chapter heading to stop at, e.g. GLOSSARY")
ap.add_argument("--informative-chapters", nargs="*", default=[], help="chapters quoted but needing no response")
ap.add_argument("--corrections", help="JSON list of {page, find, replace, reason, count?}")
ap.add_argument("--glossary", help="JSON list of {term, definition, page}")
ap.add_argument("--verified-by", default="")
ap.add_argument("--verification-note", default="")
ap.add_argument("--library", default=os.environ.get("GLI_MICS_DIR") or str(mics_dir()))
ap.add_argument("--ocr-cache", help="folder to cache OCR output between runs")
a = ap.parse_args()

load = lambda p: json.loads(Path(p).read_text()) if p else None
try:
    res = import_mics(a.pdf, a.library, a.jurisdiction, a.doc, a.title, a.version, a.issuer, a.issue_date,
                      a.source_url, load(a.corrections), load(a.glossary), a.page_offset, a.skip_pages,
                      a.stop_heading, a.verified_by, a.verification_note, cache_dir=a.ocr_cache,
                      informative_chapters=a.informative_chapters)
except (ImportError_, ValueError) as e:
    sys.exit(f"Import refused: {e}")
print(json.dumps(res, indent=2, ensure_ascii=False))
print(f"\nCheck the records against the PDF, starting with {res['review_file']}")
