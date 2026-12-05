"""Parser for GLI policies and notices that have no clause numbers (for example the ISO/IEC 27001 Audit Process
Policy PC-PS-003, the Impartiality Policy PC-PS-001, the Complaint and Appeals Procedure WI-PS-008, the Rules for
use of the Certification Mark WI-PS-010 and the Candidate Privacy Notice FM-HR-163).

One record per heading. GLI gives these documents no clause numbers, so each record is keyed p<page>.<n>: the PDF
page where its heading appears and the heading's order on that page. Text is verbatim; only the page header block
(document ID, revision date, approver, "Page: x of y", the centred title repeated on each page) and the
"maintained on the GLI Intranet" page footer are removed, and wrapped lines joined.

Usage: parse_reference.py <pdf> <STD-ID> <out.json>
Also provides verify(pdf, parsed) for import_standard.py: a word-for-word count comparison."""
import collections, json, re, subprocess, sys

PAGE_LINE = re.compile(r"\bPage:\s*\d+\s+of\s+\d+\s*$")
FOOTER_START = re.compile(r"^\s*NOTE:.*\b(GLI Intranet|master copy)\b", re.I)
HEADING = re.compile(r"^(\d+(?:\.\d+)*\.?\s+[A-Z][^.;:]{1,70}|[A-Z][A-Z0-9 ,&/()'’-]{2,70}|[A-Z][^.;:]{2,80}\?)$")


def body_lines(pdf_path):
    """[(pdf_page, line)] of body text, header and footer removed."""
    n = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", pdf_path], capture_output=True, text=True).stdout).group(1))
    out, title_lines = [], None
    for pg in range(1, n + 1):
        lines = subprocess.run(["pdftotext", "-layout", "-f", str(pg), "-l", str(pg), pdf_path, "-"],
                               capture_output=True, text=True).stdout.rstrip("\f").split("\n")
        start = next((i + 1 for i, l in enumerate(lines[:12]) if PAGE_LINE.search(l)), 0)
        rest = lines[start:]
        # centred title lines straight after the header block, repeated on every page
        top = []
        for l in rest:
            if not l.strip():
                if top: break
                continue
            if len(l) - len(l.lstrip()) >= 15: top.append(l.strip())
            else: break
        if title_lines is None:
            title_lines = top
        drop = len(top) if top and top == title_lines[:len(top)] and pg > 1 else 0
        kept = 0
        for l in rest:
            if FOOTER_START.match(l): break
            if l.strip() and kept < drop and l.strip() in title_lines:
                kept += 1; continue
            out.append((pg, l.rstrip()))
    return out


def parse(pdf_path, std_id):
    records, cur, per_page = [], None, collections.Counter()
    for pg, l in body_lines(pdf_path):
        s = l.strip()
        if not s:
            if cur is not None: cur["_lines"].append("")
            continue
        if HEADING.match(s) and not re.match(r"^[•▪\-–]", s):
            per_page[pg] += 1
            cur = {"clause": f"p{pg}.{per_page[pg]}", "kind": "paragraph", "chapter": None, "section": None,
                   "title": re.sub(r"\s{2,}", " ", s), "page": pg, "_lines": []}
            records.append(cur); continue
        if cur is None:  # text before the first heading (e.g. the document title and opening statement)
            per_page[pg] += 1
            cur = {"clause": f"p{pg}.{per_page[pg]}", "kind": "paragraph", "chapter": None, "section": None,
                   "title": "", "page": pg, "_lines": []}
            records.append(cur)
        cur["_lines"].append(s)
    ITEM = re.compile(r"^([a-z]{1,2}\)|\d{1,2}[.)]|[ivxl]+[.)]|NOTE:|•|▪)\s*")
    for i, r in enumerate(records):
        out, buf = [], ""
        for s in r.pop("_lines"):
            if not s:
                if buf: out.append(buf); buf = ""
            elif ITEM.match(s) and buf:
                out.append(buf); buf = s
            elif buf and re.search(r"[A-Za-z]-$", buf):
                buf += s
            else:
                buf = (buf + " " + s) if buf else s
        if buf: out.append(buf)
        t = "\n".join(re.sub(r"\s{2,}", " ", x) for x in out)
        r.update({"id": f"{std_id}:{r['clause']}", "text": t, "seq": i + 1,
                  "normative": bool(re.search(r"\b(shall|must)\b", t, re.I)),
                  "references": sorted(set(re.findall(r"\bISO/IEC\s?\d+(?:-\d+)?(?::\d{4})?", t + " " + r["title"])))})
    return {"records": records, "glossary": [], "unassigned_lines": [], "toc": {}}


def verify(pdf_path, d):
    W = lambda s: re.findall(r"[A-Za-z0-9’']+", s)
    src = collections.Counter(w for _, l in body_lines(pdf_path) for w in W(l))
    rec = collections.Counter(w for r in d["records"] for w in W(r["title"] + " " + r["text"]))
    missing = {w: n - rec[w] for w, n in src.items() if n > rec[w]}
    added = {w: n - src[w] for w, n in rec.items() if n > src[w]}
    return missing, added, sum(src.values()), sum(rec.values())


if __name__ == "__main__":
    pdf_path, std_id, out = sys.argv[1:4]
    d = parse(pdf_path, std_id)
    json.dump(d, open(out, "w"), indent=1, ensure_ascii=False)
    print(f"{std_id}: {len(d['records'])} records")
