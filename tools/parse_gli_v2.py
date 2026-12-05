"""General parser: GLI standard (pdftotext -layout text) -> clause records.
Clause text is kept verbatim; only page furniture is removed and wrapped lines joined.
Usage: parse_gli_v2.py <layout.txt> <STD-ID> <out.json>"""
import json, re, sys

src, std_id, out = sys.argv[1:4]
raw = open(src, encoding="utf-8").read()
pages = raw.split("\f")
num = std_id.split("-", 1)[1]  # "11", "GSF-1"

FURN = [
    re.compile(r"^\s*GLI Standard #\s*%s\b" % re.escape(num)),
    re.compile(r"^\s*%s\s+[–-]\s+.*" % re.escape(std_id)),
    re.compile(r"^\s*Copyright\b.*"),
    re.compile(r".*All Rights Reserved\.?\s*$"),
    re.compile(r"^\s*\d{1,3}\s*$"),
    re.compile(r"^\s*(January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, \d{4}\s*$"),
    re.compile(r".*This Page Intentionally Left Blank.*"),
    re.compile(r"^.*\S\s{3,}Page \d+\s*$"),
    re.compile(r"^\s*Version \d+\.\d+\s*$"),
]
def is_furn(l): return any(p.match(l) for p in FURN)

def page_no(p):
    ls = [l for l in p.split("\n") if l.strip()]
    for l in ls:  # older layout: "<chapter name>   Page N" footer
        m = re.match(r"^.*\S\s{3,}Page (\d+)\s*$", l)
        if m: return int(m.group(1))
    for l in ls[:2]:  # newer layout: printed number is the first line of the page
        m = re.match(r"^\s*(\d{1,3})\s*$", l)
        if m: return int(m.group(1))
    return None

TOC_CH = re.compile(r"^\s*(?:Chapter|CHAPTER|Appendix|APPENDIX)\s*([0-9A-Z]+)\s*(?::\s*(.+?))?\s*\.{3,}")
TOC_SE = re.compile(r"^\s+([0-9A-Z]+\.\d+)\s+(.+?)\s*\.{3,}")
chapters, sections = {}, {}
for l in raw.split("\n"):
    m = TOC_CH.match(l)
    if m: chapters.setdefault(m.group(1), (m.group(2) or "").strip()); continue
    m = TOC_SE.match(l)
    if m:
        if m.group(1).endswith(".0") and m.group(1)[:-2] in chapters and not chapters[m.group(1)[:-2]]:
            chapters[m.group(1)[:-2]] = m.group(2).strip().title()  # old style: "1.0 TITLE" is the chapter title
        else:
            sections.setdefault(m.group(1), m.group(2).strip())

BODY_CH = re.compile(r"^\s*(?:Chapter|CHAPTER|Appendix|APPENDIX)\s*([0-9A-Z]+)\s*(?::\s*(.+?))?\s*$")
OLD_CH_TITLE = re.compile(r"^\s*(\d+)\.0\s+\S")
SECT = re.compile(r"^\s*([0-9A-Z]+\.\d+)\s+(\S.*?)\s*$")
CLAU = re.compile(r"^\s{0,3}([0-9A-Z]+\.\d+\.\d+)\s+(\S.*)$")
GLOSS = re.compile(r"^\s*GLOSSARY OF KEY TERMS\s*$", re.I)

lines, last_pg = [], None
for p in pages:
    pg = page_no(p)
    if pg is None and last_pg is not None: pg = last_pg + 1
    last_pg = pg if pg is not None else last_pg
    for l in p.split("\n"):
        if "...." in l or is_furn(l): continue
        lines.append((pg, l.rstrip()))

records, preamble, gloss = [], [], []
chapter = section = cur = None
mode = "front"; seen_sect = set(); skip_title = False
def records_in(ch): return any(r["chapter"] == ch for r in records) or (section and section["id"].split(".")[0] == ch["number"])
def norm(t): return re.sub(r"[^a-z0-9]", "", (t or "").lower())
def is_chapter_heading(m):
    if not m or m.group(1) not in chapters: return False
    t = m.group(2)
    if t is None: return True
    a, b = norm(t), norm(chapters[m.group(1)])
    return a == b or (len(a) > 10 and b.startswith(a))
def new_section_ok(sid):
    return sid in sections and sid not in seen_sect
for pg, l in lines:
    if mode == "front":
        m = BODY_CH.match(l)
        if is_chapter_heading(m): mode = "body"
        else: continue
    if mode == "gloss":
        gloss.append(l); continue
    if GLOSS.match(l):
        mode = "gloss"; cur = None; continue
    m = BODY_CH.match(l)
    if is_chapter_heading(m):
        chapter = {"number": m.group(1), "title": chapters[m.group(1)]}; cur = None; continue
    m = OLD_CH_TITLE.match(l)
    if m and chapter and m.group(1) == chapter["number"] and not records_in(chapter):
        skip_title = True; continue
    if skip_title and cur is None and section is None or (skip_title and l.strip() and l.strip().isupper()):
        if l.strip(): continue
    skip_title = False
    m = CLAU.match(l)
    if m and section and m.group(1).rsplit(".", 1)[0] == section["id"]:
        rest = m.group(2).strip()
        tm = re.match(r"^(.{1,120}?)\.\s+(\S.*)$", rest)
        if tm and not re.search(r"\b(shall|must)\b", tm.group(1)):
            title, first = tm.group(1), tm.group(2)
        elif len(rest) <= 100 and not rest.endswith((",", ";")) and not re.search(r"\b(shall|must)\b", rest):
            title, first = rest.rstrip("."), ""
        else:
            title, first = "", rest
        cur = {"clause": m.group(1), "chapter": chapter, "section": section,
               "title": title.strip(), "page": pg, "_lines": [first] if first else []}
        records.append(cur); continue
    m = SECT.match(l)
    if m and new_section_ok(m.group(1)):
        seen_sect.add(m.group(1))
        # the body heading wins where it names a different section from the table of contents (GLI's TOC is
        # occasionally out of order, e.g. Composite Submission Requirements 2.8 to 2.10)
        t = sections[m.group(1)] if norm(m.group(2)) == norm(sections[m.group(1)]) or norm(sections[m.group(1)]).startswith(norm(m.group(2))) else m.group(2)
        section = {"id": m.group(1), "title": t}; cur = None; continue
    if cur is not None:
        cur["_lines"].append(l)
    elif l.strip() and section and norm(section["title"]).endswith(norm(l)) and not any(
            r.get("kind") == "section" and r["clause"] == section["id"] for r in records):
        continue  # second line of a wrapped section heading
    elif l.strip() and section and not any(r["clause"].startswith(section["id"] + ".") for r in records if r.get("kind") != "section"):
        # text under a section heading before its first clause (e.g. an introduction or a General Note):
        # kept verbatim as a section-text record keyed by the section number
        cur = next((r for r in records if r.get("kind") == "section" and r["clause"] == section["id"]), None)
        if cur is not None:
            cur["_lines"].append(l)
        else:
            cur = {"clause": section["id"], "kind": "section", "chapter": chapter, "section": section,
                   "title": section["title"], "page": pg, "_lines": [l]}
            records.append(cur)
    elif l.strip():
        preamble.append({"section": section["id"] if section else None, "page": pg, "line": l.strip()})

ITEM = re.compile(r"^([a-z]{1,2}\)|[ivxl]+[.)]|\(?[0-9]{1,2}\)|[0-9]{1,2}\.|NOTE:|Note:|•|▪|–\s)")
def join(ls):
    out, buf = [], ""
    for l in ls:
        s = l.strip()
        if not s:
            if buf: out.append(buf); buf = ""
            continue
        if ITEM.match(s) and buf:
            out.append(buf); buf = s
        elif buf and re.search(r"[A-Za-z]-$", buf):
            buf = buf + s
        else:
            buf = (buf + " " + s) if buf else s
    if buf: out.append(buf)
    return "\n".join(re.sub(r"\s{2,}", " ", x) for x in out)

REF = re.compile(r"\bGLI-(?:GSF-)?\d+\b|\bISO/IEC\s?\d+(?:-\d+)?(?::\d{4})?|\bISO\s?\d{3,5}(?:-\d+)?(?::\d{4})?|\bIEC\s?\d{3,5}(?:-\d+)?|\bFIPS\s?\d{3}(?:-\d)?|\bNIST\s?(?:SP\s?)?\d{3}-\d+[A-Za-z]?|\bNIST (?:Cybersecurity Framework|CSF)\b|\bRFC\s?\d{3,4}\b|\bPCI[\s-]DSS\b|\bOWASP(?: Top 10| Security Testing Guides?)?|\bOSSTMM\b|\bPTES\b|\bCVSS\b|\bCIS(?: Critical Security)? Controls?\b|\bWCAG\s?[\d.]*")
for i, r in enumerate(records):
    t = join(r.pop("_lines"))
    r.update({"id": f"{std_id}:{r['clause']}", "text": t,
              "normative": bool(re.search(r"\b(shall|must)\b", t, re.I)),
              "references": sorted(set(x.strip() for x in REF.findall(t + " " + r["title"])) - {std_id}),
              "seq": i + 1})

gl, gtext = [], join(gloss).split("\n")
for para in gtext:
    m = re.match(r"^(.{1,110}?)\s+[–—-]\s+(\S.*)$", para)
    if m and m.group(1)[0].isupper() and not ITEM.match(para):
        gl.append({"term": m.group(1).strip(), "definition": m.group(2).strip()})
    elif gl:
        gl[-1]["definition"] += "\n" + para

json.dump({"records": records, "glossary": gl, "unassigned_lines": preamble,
           "toc": {"chapters": chapters, "sections": sections}},
          open(out, "w"), indent=1, ensure_ascii=False)
secs_found = {r["section"]["id"] for r in records}
if any(r.get("kind") == "section" for r in records):
    print(f"  section-text records: {[r['clause'] for r in records if r.get('kind') == 'section']}")
print(f"{std_id}: {len(records)} clauses, {len(gl)} glossary terms, "
      f"sections {len(secs_found)}/{len(sections)} (missing: {sorted(set(sections)-secs_found)}), "
      f"unassigned lines: {len(preamble)}")
