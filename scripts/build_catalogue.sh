#!/usr/bin/env bash
# Builds the GLI requirements catalogue from your own copies of the GLI and CIS PDFs.
# GLI publishes its standards free of charge at https://gaminglabs.com ; CIS publishes the
# CIS Controls guide at https://www.cisecurity.org . Their text is copyrighted and is NOT in this repo.
#
# Usage: scripts/build_catalogue.sh <folder with the PDFs> [<CIS Controls v8.1.2 guide: .pdf or text export>]
set -euo pipefail
PDFS="${1:?folder with the GLI PDFs}"
CIS_PDF="${2:-}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T="$ROOT/tools"
need() { [ -f "$PDFS/$1" ] || { echo "Missing $PDFS/$1 (download it from gaminglabs.com)"; exit 1; }; }
imp() { # std pdf title version date date-label [revision-history] [extra flags]
  need "$2"
  local args=(--pdf "$PDFS/$2" --std "$1" --title "$3" --version "$4" --date "$5" --date-label "$6")
  if [ -n "${7:-}" ] && [ -f "$PDFS/$7" ]; then args+=(--revision-history "$PDFS/$7"); fi
  python3 "$T/import_standard.py" "${args[@]}" ${8:-}
}
imp GLI-11 GLI-11-Gaming-Devices-V3-0.pdf "Gaming Devices" 3.0 2016-09-21 "Release Date" GLI-11-V3-0-Revision-History.pdf
imp GLI-16 GLI-16-Cashless-Systems-and-Technologies-v3-0.pdf "Standards for Cashless Systems and Technologies" 3.0 2024-07-31 "Revision Date" GLI-16-v3-0-Revision-History.pdf
imp GLI-18 GLI-18-v2-1-Standard.pdf "Promotional Systems in Casinos" 2.1 2011-09-06 "Release Date" GLI-18-v2-1-Revision-History.pdf
imp GLI-19 GLI-19-v4.0-Standards-for-Interactive-Gaming-Systems.pdf "Standards for Interactive Gaming Systems" 4.0 2026-11-03 "Revision Date" GLI-19_v4-0-Revision-History.pdf
imp GLI-29 GLI-29-Card-Shufflers-and-Dealer-Shoes-v1-0-Final-2012-07-16.pdf "Card Shufflers and Dealer Shoes" 1.0 2012-07-20 "Release Date"
imp GLI-33 GLI-33-v2.0-Standards-for-Event-Wagering-Systems.pdf "Standards for Event Wagering Systems" 2.0 2026-11-03 "Revision Date" GLI-33-v2-0-Revision-History.pdf --ocr-clause-numbers
imp GLI-GSF-1 GLI-GSF-1-v1.1-Gaming-Information-Security-GIS-Common-Controls-Audit-FINAL.pdf "Gaming Information Security (GIS) Controls Audit – Common Controls" 1.1 2025-09-30 "Published"
imp GLI-GSF-2 GLI-GSF-2-v1.0-Gaming-Technical-Security-GTS-Assessment-Final.pdf "Gaming Technical Security (GTS) Assessment" 1.0 2025-02-07 "Published"
imp GLI-GSF-4 GLI-GSF-4-v1.0-Gaming-Information-Security-GIS-Landbased-Audit-FINAL.pdf "Gaming Information Security (GIS) Audit – Landbased Gaming Controls" 1.0 2025-09-30 "Published"
imp GLI-GSF-5 GLI-GSF-5-v1.0-Gaming-Information-Security-GIS-Online-Audit-FINAL.pdf "Gaming Information Security (GIS) Controls Audit – Online Gaming Controls" 1.0 2025-09-30 "Published"
if [ -n "$CIS_PDF" ]; then
  mkdir -p "$ROOT/catalogue/CIS-Controls"
  if [[ "$CIS_PDF" == *.pdf || "$CIS_PDF" == *.PDF ]]; then
    TXT="$(mktemp)"; pdftotext "$CIS_PDF" "$TXT"   # untested path: see docs/BUILDING_THE_CATALOGUE.md
  else
    TXT="$CIS_PDF"                                  # a text export of the guide (the tested path)
  fi
  python3 "$T/import_cis.py" "$TXT" 8.1.2 "$ROOT/catalogue/CIS-Controls/8.1.2.json"
else
  echo "No CIS guide given: GSF-1 CIS controls will show titles only."
fi
# Check every interpretation note matches its clause (stale notes are flagged)
python3 "$T/review_annotations.py" || true
echo "Catalogue built in $ROOT/catalogue"
