#!/usr/bin/env bash
# Builds the GLI requirements catalogue from your own copies of the GLI and CIS PDFs.
# GLI publishes its standards free of charge at https://gaminglabs.com ; CIS publishes the
# CIS Controls guide at https://www.cisecurity.org . Their text is copyrighted and is NOT in this repo.
#
# Usage: scripts/build_catalogue.sh <folder with the PDFs> [<CIS Controls v8.1.2 guide: .pdf or text export>]
# Every document listed in docs/STANDARDS.md is imported. A missing PDF stops the build with its file name.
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
# ---- GLI Standard Series
imp GLI-11 GLI-11-Gaming-Devices-V3-0.pdf "Gaming Devices" 3.0 2016-09-21 "Release Date" GLI-11-V3-0-Revision-History.pdf
imp GLI-12 GLI-12-v3-0-FINAL.pdf "Standards for Progressive Jackpots" 3.0 2026-01-23 "Revision Date" GLI-12-v3-0-Revision-History.pdf
imp GLI-13 GLI-13-Monitoring-and-Control-Systems-and-Validation-Systems-v3-0.pdf "Standards for Monitoring and Control Systems and Validation Systems" 3.0 2024-07-31 "Revision Date" GLI-13-v3-0-Revision-History.pdf
imp GLI-14 GLI-14-v2-2-Standard.pdf "Finite Scratch Ticket and Pull-Tab Systems" 2.2 2011-09-06 "Release Date" GLI-14-v-2-Revision-History.pdf
# GLI-15 v1.3 prints clause 1.3.1 as "13.1": read it as 1.3.1
imp GLI-15 GLI-15-v1-3.pdf "Electronic Bingo and Keno Systems" 1.3 2011-09-06 "Release Date" GLI-15-v1-3-Revision-History.pdf "--misprint 13.1=1.3.1"
imp GLI-16 GLI-16-Cashless-Systems-and-Technologies-v3-0.pdf "Standards for Cashless Systems and Technologies" 3.0 2024-07-31 "Revision Date" GLI-16-v3-0-Revision-History.pdf
# GLI-17 v1.3 prints the first clause of section 2.4 (Financial Reports) as "3.4.1": read it as 2.4.1
imp GLI-17 GLI-17-v1-3-Standard.pdf "Bonusing Systems in Casinos" 1.3 2011-09-06 "Release Date" GLI-17-v1-3-Revision-History.pdf "--misprint 3.4.1=2.4.1"
imp GLI-18 GLI-18-v2-1-Standard.pdf "Promotional Systems in Casinos" 2.1 2011-09-06 "Release Date" GLI-18-v2-1-Revision-History.pdf
imp GLI-19 GLI-19-v4.0-Standards-for-Interactive-Gaming-Systems.pdf "Standards for Interactive Gaming Systems" 4.0 2026-11-03 "Revision Date" GLI-19_v4-0-Revision-History.pdf
# GLI-20 draws clause numbers as images (OCR, as GLI-33)
imp GLI-20 GLI-20-Kiosks-v2.0.pdf "Standards for Kiosks" 2.0 2019-05-14 "Revision Date" "" "--ocr-clause-numbers --infer-clause-numbers"
imp GLI-21 GLI-21-v2-2-Standard-Final.pdf "Client-Server Systems" 2.2 2011-09-06 "Release Date" GLI-21-v2-2-Revision-History.pdf
imp GLI-24 GLI-24-v1-3-Standard.pdf "Electronic Table Game Systems" 1.3 2011-09-06 "Release Date" GLI-24-v1-3-Revision-History.pdf
imp GLI-25 GLI-25-v1-2-Standard.pdf "Dealer Controlled Electronic Table Games" 1.2 2011-09-06 "Release Date" GLI-25-v1-2-Revision-History.pdf
imp GLI-26 GLI-26-Wireless-Systems-Standard-2-0.pdf "Wireless Systems Standard" 2.0 2015-02-24 "Release Date"
imp GLI-28 GLI-28-Player-User-Interface-Systems-v1-0.pdf "Player User Interface Systems" 1.0 2011-02-14 "Date"
imp GLI-29 GLI-29-Card-Shufflers-and-Dealer-Shoes-v1-0-Final-2012-07-16.pdf "Card Shufflers and Dealer Shoes" 1.0 2012-07-20 "Release Date"
imp GLI-31 GLI-31-Electronic-Raffle-Systems-v1-1.pdf "Electronic Raffle Systems" 1.1 2015-07-24 "Release Date" GLI-31-Revision-History-v1-1.pdf
imp GLI-33 GLI-33-v2.0-Standards-for-Event-Wagering-Systems.pdf "Standards for Event Wagering Systems" 2.0 2026-11-03 "Revision Date" GLI-33-v2-0-Revision-History.pdf --ocr-clause-numbers
# ---- GLI Gaming Security Framework
imp GLI-GSF-1 GLI-GSF-1-v1.1-Gaming-Information-Security-GIS-Common-Controls-Audit-FINAL.pdf "Gaming Information Security (GIS) Controls Audit – Common Controls" 1.1 2025-09-30 "Published"
imp GLI-GSF-2 GLI-GSF-2-v1.0-Gaming-Technical-Security-GTS-Assessment-Final.pdf "Gaming Technical Security (GTS) Assessment" 1.0 2025-02-07 "Published"
imp GLI-GSF-3 GLI-GSF-3-v1.0-Gaming-Information-Security-GIS-Vendors-Audit-FINAL.pdf "Gaming Information Security (GIS) Controls Audit – Vendor Controls" 1.0 2025-09-30 "Published"
imp GLI-GSF-4 GLI-GSF-4-v1.0-Gaming-Information-Security-GIS-Landbased-Audit-FINAL.pdf "Gaming Information Security (GIS) Audit – Landbased Gaming Controls" 1.0 2025-09-30 "Published"
imp GLI-GSF-5 GLI-GSF-5-v1.0-Gaming-Information-Security-GIS-Online-Audit-FINAL.pdf "Gaming Information Security (GIS) Controls Audit – Online Gaming Controls" 1.0 2025-09-30 "Published"
# ---- GLI guides (GSF-style layout)
imp GLI-LGS GLI-LGS-v1.0-Live-Gaming-Studio-Guide.pdf "Live Gaming Studio Guide for Live Gaming Operations" 1.0 2026-11-03 "Published" GLI-LGS-v1-0-Revision-History.pdf "--parser gsf --family guide"
imp GLI-CMP GLI-Change-Management-Program-Guide-v1.0.pdf "Change Management Program Guide for Systems within the Gambling Industry" 1.0 2020-05-06 "Published" "" "--parser gsf --family guide"
# Composite Submission Requirements: GLI gives it no short designation; GLI-CSR is this tool's key. Clause numbers are images.
imp GLI-CSR GLI-Composite-Submission-Requirements-V2.0.pdf "Composite Submission Requirements Document" 2.0 2020-03-23 "Revision Date" "" "--family guide --ocr-clause-numbers --infer-clause-numbers"
# ---- GLI policies and notices (no clause numbers or version numbers: keyed by GLI's document ID, versioned by revision date)
imp GLI-PC-PS-003 ISO_IEC-27001-Audit-Process-Policy-PC-PS-003.pdf "ISO/IEC 27001 Audit Process Policy" 2026-03-12 2026-03-12 "Revision Date" "" "--parser reference"
imp GLI-PC-PS-001 Impartiality-Policy-PC-PS-001.pdf "Impartiality Policy" 2026-03-12 2026-03-12 "Revision Date" "" "--parser reference"
imp GLI-WI-PS-008 Complaint-and-Appeals-Procedure-WI-PS-008.pdf "Complaint and Appeals Procedure" 2026-03-12 2026-03-12 "Revision Date" "" "--parser reference"
imp GLI-WI-PS-010 Rules-for-use-of-Certification-Mark-and-Logo-Notification-Approval-WI-PS-010.pdf "Rules for use of Certification Mark and Logo Notification / Approval" 2023-12-14 2023-12-14 "Revision Date" "" "--parser reference"
imp GLI-FM-HR-163 GLI-Candidate-Privacy-Notice.pdf "GLI Candidate Privacy Notice" 2022-03-30 2022-03-30 "Date" "" "--parser reference"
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
