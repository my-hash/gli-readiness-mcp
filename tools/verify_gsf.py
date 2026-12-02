"""Word-for-word check for GSF modules: all words on the PDF pages (minus page furniture and the
table of contents) must appear in records + glossary + headings; nothing may be added."""
import json, re, sys, collections, pdfplumber
def verify(pdf_path, d):
    pdf = pdfplumber.open(pdf_path)
    W = lambda s: re.findall(r"[A-Za-z0-9’']+", s)
    src = collections.Counter()
    started = False
    for p in pdf.pages:
        for l in (p.extract_text() or "").split("\n"):
            if "...." in l or re.match(r"^\s*Copyright", l) or re.search(r"All Rights Reserved", l): continue
            if not started:
                if re.match(r"^1\.\s+INTRODUCTION\s*$", l.strip()): started = True
                else: continue
            src.update(W(l))
    rec = collections.Counter()
    for r in d["records"]:
        rec.update(W((r["clause"] if r["clause"] != "Appendix" else "") + " " + r["title"] + " " + r["text"] + " " + (r.get("applies_to_gig") or "")))
    for g in d["glossary"]:
        rec.update(W(g["term"] + " " + g["definition"]))
    for extra_line in ["APPENDIX", "DEFINITIONS OF TERMS", "Term", "Descriptions", "GIG", "Gaming Implementation Group GIG Description"]:
        pass
    missing = {w: n - rec[w] for w, n in src.items() if n > rec[w]}
    added = {w: n - src[w] for w, n in rec.items() if n > src[w]}

    return missing, added, sum(src.values()), sum(rec.values())

if __name__ == "__main__":
    m, a, sw, rw = verify(sys.argv[1], json.load(open(sys.argv[2])))
    print("source words", sw, "record words", rw); print("  missing:", m or "none"); print("  added:", a or "none")
