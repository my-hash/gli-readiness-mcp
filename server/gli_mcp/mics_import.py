"""Import a jurisdiction's MICS or technical standard (a PDF from the regulator) into word-for-word records.

The output has the same record format as the GLI catalogue, plus the jurisdiction and hashes:

- `source.sha256`: SHA-256 of the PDF the records came from.
- each record's `text_sha256`: SHA-256 of its text, so any later edit is detected.
- `records_sha256`: SHA-256 over every record, checked again each time the server loads the document.

Text comes from the PDF's text layer. A scanned PDF with no text layer is OCR'd page by page with Tesseract,
and every word Tesseract was unsure of is listed in the review file for a person to check against the page.
Fixes go in a corrections file (find/replace per page, each with a reason), so every change to the extracted
text is recorded and repeatable. Nothing here makes up or rewords requirement text.

Requires poppler-utils (pdftotext, pdftoppm) and, for scanned PDFs, tesseract-ocr.
"""
from __future__ import annotations

import difflib
import hashlib
import html
import json
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path

from .catalogue import sha256_text

TOOL_VERSION = "1.0"
LOW_CONFIDENCE = 80  # Tesseract word confidence below this is listed for review

CHAPTER_RE = re.compile(r"^(\d{1,2})\s+([A-Z][A-Z0-9 /&\-,()'’]+)$")
SECTION_RE = re.compile(r"^(\d{1,2})\.(\d{1,2})\s+([A-Z][^.;:]{1,90})$")
ITEM_RE = re.compile(r"^(\d{1,3})[.)]\s+(\S.*)$")
SUB_RE = re.compile(r"^(?:[a-z]|[ivx]{1,4})[.)]\s+\S")
PAGE_FOOTER_RE = re.compile(r"page\s+\d+\s+of\s+\d+", re.IGNORECASE)
MARGIN_RE = re.compile(r"^\s*[—_]{1,4}\s+(?=\S)")
UNNUMBERED_HEADING_RE = re.compile(r"^[A-Z][A-Z /&\-]{3,40}$")
MODAL_RE = re.compile(r"\b(shall|must|should|may|required|requires|(?:is|are) to be)\b", re.IGNORECASE)


class ImportError_(ValueError):
    pass


def slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").upper()


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def records_sha256(records: list[dict]) -> str:
    body = json.dumps(records, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(body.encode()).hexdigest()


def _need(tool: str) -> None:
    if not shutil.which(tool):
        raise ImportError_(f"'{tool}' is not installed. Install poppler-utils and tesseract-ocr.")


# ------------------------------------------------------------------ extraction
def extract_pages(pdf: Path, dpi: int = 300, lang: str = "eng") -> tuple[list[str], str, list[dict]]:
    """Return (text per page, method, low-confidence words). Uses the text layer if there is one, else OCR."""
    _need("pdftotext")
    n = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", str(pdf)], check=False, capture_output=True,
                                                         text=True).stdout).group(1))
    pages = [_text_layer_page(pdf, i) for i in range(1, n + 1)]
    if sum(len(p.split()) for p in pages) > 20 * n:
        return pages, "text-layer", []
    _need("pdftoppm")
    _need("tesseract")
    pages, low = [], []
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pdftoppm", "-r", str(dpi), "-gray", "-png", str(pdf), f"{tmp}/p"], check=True)
        for i, img in enumerate(sorted(Path(tmp).glob("p-*.png")), start=1):
            out = subprocess.run(["tesseract", str(img), "-", "-l", lang, "--psm", "4", "tsv"], check=False,
                                 capture_output=True, text=True).stdout
            lines: dict[tuple, list] = {}
            for row in out.splitlines()[1:]:
                c = row.split("\t")
                if len(c) < 12 or c[11].strip() == "":
                    continue
                key = (int(c[2]), int(c[3]), int(c[4]))  # block, paragraph, line
                lines.setdefault(key, []).append((c[11], float(c[10]), int(c[7])))
            text_lines, prev_par = [], None
            for key in sorted(lines):
                words = lines[key]
                if prev_par is not None and key[:2] != prev_par:
                    text_lines.append("")
                prev_par = key[:2]
                line = " ".join(w for w, _, _ in words)
                text_lines.append(line)
                for w, conf, top in words:
                    if 0 <= conf < LOW_CONFIDENCE and re.search(r"[A-Za-z0-9]", w):
                        low.append({"page": i, "word": w, "confidence": round(conf), "line": line, "top_px": top})
            pages.append("\n".join(text_lines))
    return pages, "ocr-tesseract", low


def _text_layer_page(pdf: Path, page: int) -> str:
    """One page of the PDF's text layer, line by line, with a blank line wherever the vertical gap is clearly
    wider than the page's usual line spacing (a paragraph break). Plain pdftotext output loses those breaks."""
    xml = subprocess.run(["pdftotext", "-bbox-layout", "-f", str(page), "-l", str(page), str(pdf), "-"],
                         check=False, capture_output=True, text=True).stdout
    rows = []
    for m in re.finditer(r'<line [^>]*yMin="([\d.]+)"[^>]*>(.*?)</line>', xml, re.DOTALL):
        words = [html.unescape(w) for w in re.findall(r"<word [^>]*>(.*?)</word>", m.group(2), re.DOTALL)]
        if words:
            rows.append((float(m.group(1)), " ".join(words)))
    rows.sort(key=lambda r: r[0])
    steps = sorted(b[0] - a[0] for a, b in pairwise(rows) if b[0] - a[0] > 1)
    pitch = steps[len(steps) // 2] if steps else 0
    out, prev = [], None
    for y, text in rows:
        if prev is not None and pitch and y - prev > 1.4 * pitch:
            out.append("")
        out.append(text)
        prev = y
    return "\n".join(out)


def _norm(line: str) -> str:
    return re.sub(r"[^a-z]+", "", line.lower())


def strip_headers_footers(pages: list[list[str]] | list[str]) -> tuple[list[list[str]], list[str]]:
    """Remove running headers and footers: lines (and OCR noise above or below them) that repeat on most pages.

    OCR reads the same header slightly differently on each page, so lines are compared by similarity.
    Also removes margin marks OCR picks up at the start of a line (dashes and underscores from punch holes).
    """
    split = [p.split("\n") if isinstance(p, str) else list(p) for p in pages]
    split = [[MARGIN_RE.sub("", l) for l in lines] for lines in split]
    bands = []
    for lines in split:
        nb = [l for l in lines if l.strip()]
        k = max(6, len(nb) // 5)
        bands.append({_norm(l) for l in nb[:k] + nb[-k:] if len(_norm(l)) >= 8})
    threshold = max(2, int(len(split) * 0.4))

    def similar(a, b):
        return a == b or difflib.SequenceMatcher(None, a, b).ratio() > 0.8

    repeated = set()
    for band in bands:
        for n in band:
            if n not in repeated and sum(any(similar(n, m) for m in other) for other in bands) >= threshold:
                repeated.add(n)

    def is_rep(line):
        n = _norm(line)
        if PAGE_FOOTER_RE.search(line):
            return True
        return len(n) >= 8 and any(similar(n, r) for r in repeated)

    removed, out = [], []
    for lines in split:
        nonblank = [i for i, l in enumerate(lines) if l.strip()]
        if not nonblank:
            out.append([])
            continue
        head_n = max(6, len(nonblank) // 5)
        top = [i for i in nonblank[:head_n] if is_rep(lines[i])]
        bottom = [i for i in nonblank[-head_n:] if is_rep(lines[i])]
        start = top[-1] + 1 if top else 0
        end = bottom[0] if bottom else len(lines)
        removed += [l for l in lines[:start] + lines[end:] if l.strip()]
        out.append(lines[start:end])
    return out, removed


def apply_corrections(pages: list[list[str]], corrections: list[dict]) -> list[dict]:
    """Apply find/replace fixes per page (1-based). Every fix must match exactly once, or the import stops."""
    applied = []
    for c in corrections:
        p = int(c["page"]) - 1
        text = "\n".join(pages[p])
        hits = text.count(c["find"])
        if hits != c.get("count", 1):
            raise ImportError_(f"Correction on page {c['page']} ({c['find']!r}) matched {hits} times, expected "
                               f"{c.get('count', 1)}. Check the corrections file.")
        pages[p] = text.replace(c["find"], c["replace"]).split("\n")
        applied.append({**c, "applied": True})
    return applied


# --------------------------------------------------------------------- parsing
def parse(pages: list[list[str]], doc_id: str, version: str,
          skip_pages: set[int] | None = None, stop_heading: str | None = None,
          allow_duplicates: bool = False, accounting: dict | None = None) -> list[dict]:
    """Turn cleaned page lines into records: numbered items (with their sub-items) and unnumbered paragraphs."""
    skip_pages = skip_pages or set()
    records: list[dict] = []
    chapter = section = None
    cur: dict | None = None
    para_n: dict[str, int] = {}
    blank_before = False
    stopped = False
    acc = accounting if accounting is not None else {}
    acc.setdefault("headings", []); acc.setdefault("after_stop", [])

    def new(ref, kind, text, page, title=None):
        nonlocal cur
        cur = {"id": f"{doc_id}:{ref}", "standard": doc_id, "version": version, "ref": ref, "kind": kind,
               "chapter": chapter, "section": section, "group": None, "title": title, "text": text,
               "page": page, "seq": len(records) + 1, "normative": None, "references": []}
        records.append(cur)

    for pi, lines in enumerate(pages, start=1):
        if pi in skip_pages:
            continue
        if stopped:
            acc["after_stop"] += lines
            continue
        for li, raw in enumerate(lines):
            line = raw.strip()
            if not line:
                blank_before = True
                continue
            m_ch, m_sec, m_item = CHAPTER_RE.match(line), SECTION_RE.match(line), ITEM_RE.match(line)
            if m_ch and len(line) < 70:
                if stop_heading and m_ch.group(2).strip().upper().startswith(stop_heading.upper()):
                    stopped = True
                    acc["after_stop"] += lines[li:]
                    break
                acc["headings"].append(line)
                chapter = {"number": m_ch.group(1), "title": m_ch.group(2).strip().title()}
                section, cur = None, None
            elif m_sec and str(m_sec.group(1)) == (chapter or {}).get("number"):
                acc["headings"].append(line)
                section = {"id": f"{m_sec.group(1)}.{m_sec.group(2)}", "title": m_sec.group(3).strip()}
                cur = None
            elif chapter is None and UNNUMBERED_HEADING_RE.match(line):
                acc["headings"].append(line)
                abbr = "".join(w[0] for w in line.split())
                chapter = {"number": abbr, "title": line.title()}
                section, cur = None, None
            elif m_item and chapter:
                parent = section["id"] if section else chapter["number"]
                new(f"{parent}.{m_item.group(1)}", "clause", m_item.group(2), pi)
            elif SUB_RE.match(line) and cur is not None:
                cur["text"] += "\n" + line
            elif cur is not None and not (blank_before and re.search(r"[.;:]$", cur["text"]) and line[:1].isupper()):
                joiner = ("\n" if cur["text"].endswith(":") and line[:1].isupper() and blank_before
                          else "" if re.search(r"[A-Za-z]-$", cur["text"]) else " ")
                cur["text"] += joiner + line
            elif chapter:
                parent = section["id"] if section else chapter["number"]
                has_items = any(r["ref"].startswith(parent + ".") and r["ref"].count(".") == parent.count(".") + 1
                                and r["ref"].rsplit(".", 1)[1].isdigit() for r in records)
                if not has_items and not para_n.get(parent):
                    para_n[parent] = 1
                    new(parent, "clause", line, pi, title=(section or {}).get("title"))
                else:
                    para_n[parent] = para_n.get(parent, 0) + 1
                    new(f"{parent}-P{para_n[parent]}", "clause", line, pi, title="Unnumbered paragraph")
            blank_before = False
    for r in records:
        r["text"] = re.sub(r"[ \t]+", " ", r["text"]).strip()
        r["normative"] = bool(MODAL_RE.search(r["text"]))
        if not r["normative"]:
            r["kind"] = "informative"
        r["text_sha256"] = sha256_text(r["text"])
    seen = Counter(r["id"] for r in records)
    dups = [k for k, v in seen.items() if v > 1]
    if dups and not allow_duplicates:
        raise ImportError_(f"Duplicate clause numbers after parsing: {', '.join(dups[:10])}. Fix the clause "
                           "numbers with a correction (OCR often misreads them) and import again.")
    return records


def word_check(pages: list[list[str]], records: list[dict], accounting: dict) -> dict:
    """Every word read from the kept pages must be in a record, a heading, or the part after the stop heading."""
    words = lambda lines: Counter(w for l in lines for w in re.findall(r"[A-Za-z0-9]+", l))
    src = words(l for lines in pages for l in lines)
    accounted = words(accounting.get("headings", [])) + words(accounting.get("after_stop", []))
    markers = Counter()
    for r in records:
        tail = r["ref"].rsplit(".", 1)[-1]
        if tail.isdigit():
            markers[tail] += 1
    rec = words(r["text"] for r in records)
    missing = {w: c - rec[w] - accounted[w] - markers[w] for w, c in src.items()
               if c - rec[w] - accounted[w] - markers[w] > 0}
    added = {w: c - src[w] for w, c in rec.items() if c > src[w]}
    return {"method": f"word-for-word count comparison ({sum(src.values())} source words after header/footer "
                      f"removal; {sum(rec.values())} in records, {sum(accounted.values())} in headings or after "
                      "the stop heading)",
            "missing_words": missing, "added_words": added,
            "note": "Item numbers are counted as accounted for. Anything left in missing_words was not captured "
                    "in any record and needs a look."}


# ------------------------------------------------------------------- top level
def import_mics(pdf_path: str | Path, out_dir: str | Path, jurisdiction: str, document_id: str, title: str,
                version: str, issuer: str = "", issue_date: str = "", source_url: str = "",
                corrections: list[dict] | None = None, glossary: list[dict] | None = None,
                page_offset: int = 0, skip_pages: list[int] | None = None, stop_heading: str | None = None,
                verified_by: str = "", verification_note: str = "", cache_dir: str | Path | None = None,
                debug_pages_path: str | Path | None = None, informative_chapters: list[str] | None = None) -> dict:
    """Process and hash one MICS document. Writes <out>/<JURISDICTION>/<DOC>/<version>.json and a review file.

    page_offset: printed page number = PDF page number minus this (e.g. 4 when PDF page 5 is printed "Page 1"). skip_pages: PDF pages (1-based)
    to leave out, such as the cover and contents. stop_heading: a chapter heading to stop at (e.g. GLOSSARY),
    whose content goes in `glossary` instead of records. informative_chapters: chapter numbers (or front-matter
    abbreviations such as ES) whose records are kept and quoted but need no response, such as an introduction.
    """
    pdf = Path(pdf_path)
    if not pdf.exists():
        raise ImportError_(f"{pdf} does not exist.")
    jur = slug(jurisdiction)
    doc = f"MICS-{jur}-{slug(document_id)}"
    sha = file_sha256(pdf)
    cache = Path(cache_dir) / f"{sha}.extract.json" if cache_dir else None
    if cache and cache.exists():
        raw_pages, method, low = json.loads(cache.read_text())
    else:
        raw_pages, method, low = extract_pages(pdf)
        if cache:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps([raw_pages, method, low], ensure_ascii=False))
    pages, removed = strip_headers_footers(raw_pages)
    applied = apply_corrections(pages, corrections or [])
    if debug_pages_path:
        Path(debug_pages_path).write_text("\n".join(f"===== PDF PAGE {i}\n" + "\n".join(l)
                                                     for i, l in enumerate(pages, start=1)))
    skip = set(skip_pages or [])
    accounting: dict = {}
    records = parse(pages, doc, version, skip_pages=skip, stop_heading=stop_heading,
                    allow_duplicates=bool(debug_pages_path), accounting=accounting)
    info = {str(c) for c in informative_chapters or []}
    for r in records:
        if str((r.get("chapter") or {}).get("number")) in info:
            r["kind"] = "informative"
        r["pdf_page"] = r["page"]
        r["page"] = r["page"] - page_offset if r["page"] > page_offset else None  # front matter: no printed number
        r["jurisdiction"] = jurisdiction
    kept = [lines for i, lines in enumerate(pages, start=1) if i not in skip]
    check = word_check(kept, records, accounting)
    kept_lines = {(i, l.strip()) for i, lines in enumerate(pages, start=1) for l in lines}
    review_low = [w for w in low if w["page"] not in skip
                  and (w["page"], MARGIN_RE.sub("", w["line"]).strip()) in kept_lines]
    payload = {
        "schema_version": "1.0",
        "library": "mics",
        "standard": {"id": doc, "title": title, "version": version, "date": issue_date, "date_label": "Issue Date",
                     "family": "Jurisdictional MICS", "jurisdiction": jurisdiction, "issuer": issuer},
        "source": {"file": pdf.name, "sha256": sha, "pages": len(raw_pages), "url": source_url},
        "extraction": {
            "tool": "gli_mcp/mics_import.py", "tool_version": TOOL_VERSION, "date": datetime.now(UTC).date().isoformat(),
            "method": method, "corrections": applied, "low_confidence_words": len(review_low),
            "skipped_pages": sorted(skip), "informative_chapters": sorted(info), "verification": check,
            "verified_by": verified_by or None, "verification_note": verification_note or None,
        },
        "records": records,
        "glossary": glossary or [],
    }
    payload["records_sha256"] = records_sha256(records)
    target = Path(out_dir) / jur / slug(document_id) / f"{version}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=1, ensure_ascii=False))
    review = target.with_suffix(".review.md")
    review.write_text(review_markdown(payload, review_low, removed))
    return {"document": doc, "file": str(target), "review_file": str(review), "records": len(records),
            "method": method, "low_confidence_words": len(review_low), "corrections_applied": len(applied),
            "missing_words": check["missing_words"], "added_words": check["added_words"],
            "source_sha256": payload["source"]["sha256"], "records_sha256": payload["records_sha256"]}


def review_markdown(payload: dict, low: list[dict], removed: list[str]) -> str:
    s, x = payload["standard"], payload["extraction"]
    out = [f"# Import review: {s['id']} ({s['title']} v{s['version']}, {s['jurisdiction']})", "",
           f"- Source: {payload['source']['file']} (SHA-256 {payload['source']['sha256']})",
           f"- Extraction: {x['method']}; {len(payload['records'])} records; {len(x['corrections'])} corrections applied",
           f"- Records hash: {payload['records_sha256']}", "",
           ("Check every record against the PDF before relying on it, above all when the text came from OCR. "
            "Put fixes in the corrections file and import again; never edit the JSON by hand (the hashes would "
            "stop matching and the server would refuse the document)."), "",
           "## Words OCR was unsure of", ""]
    if low:
        out += ["| Page | Word | Confidence | Line |", "| --- | --- | --- | --- |"]
        out += [f"| {w['page']} | {w['word']} | {w['confidence']} | {w['line'].replace('|', '/')} |" for w in low]
    else:
        out.append("None (or the PDF has a text layer).")
    out += ["", "## Word check", "", x["verification"]["method"], "",
            f"Missing from records: {json.dumps(x['verification']['missing_words'], ensure_ascii=False)}", "",
            f"Added in records: {json.dumps(x['verification']['added_words'], ensure_ascii=False)}", "",
            "## Header and footer lines removed", ""]
    out += [f"- {l}" for l in sorted(set(removed))[:200]]
    out += ["", "## Records", ""]
    for r in payload["records"]:
        out += [f"### {r['ref']} (page {r['page']}, PDF page {r['pdf_page']}, {r['kind']})", "", r["text"], ""]
    return "\n".join(out)
