"""Parser for GLI Gaming Security Framework (GSF) modules.
Narrative text -> records by numbered heading (1., 1.1., 2.3.1., A., B.1.);
control tables (CIS-x, GIS-x, LGIS-x ...) -> one record per control; definitions table -> glossary.
Text is verbatim; only page furniture removed and wrapped lines joined.
Usage: parse_gsf.py <pdf> <STD-ID> <out.json>"""
import json, re, sys
import pdfplumber

pdf_path, std_id, out = sys.argv[1:4]
pdf = pdfplumber.open(pdf_path)
FURN = re.compile(r"^\s*(Copyright .*|.*\d+ of \d+.*All Rights Reserved\.?|.*All Rights Reserved\.?)\s*$")
CTRL_ID = re.compile(r"^[A-Z]{2,5}-\d+(?:\.\d+)*$")

items = []  # ("line", page, text) | ("row", page, cells)
for i, p in enumerate(pdf.pages):
    pg = i + 1
    tables = p.find_tables()
    outside = p
    for t in tables:
        outside = outside.outside_bbox(t.bbox)
    stream = []
    for w in (outside.extract_text_lines() if hasattr(outside, "extract_text_lines") else []):
        stream.append((w["top"], "line", w["text"]))
    for t in tables:
        for rowobj, row in zip(t.rows, t.extract()):
            cells = [c for c in rowobj.cells if c]
            top = min(c[1] for c in cells) if cells else t.bbox[1]
            stream.append((top, "row", [(c or "").strip() for c in row]))
    for top, kind, val in sorted(stream, key=lambda x: x[0]):
        if kind == "line" and (FURN.match(val) or not val.strip()): continue
        items.append((kind, pg, val))

# ---- table of contents (page 2 usually) for headings
toc = {}
for kind, pg, v in items:
    if kind == "line" and "...." in v:
        m = re.match(r"^\s*((?:\d+\.)+|[A-Z]\.|APPENDIX:|DEFINITIONS OF TERMS)\s*(.*?)\s*\.{3,}", v)
        if m: toc[m.group(1).rstrip(".")] = (m.group(2) or m.group(1)).strip()
items = [it for it in items if not (it[0] == "line" and "...." in it[2])]

HEAD = re.compile(r"^\s*((?:\d+\.){1,3}|[A-E]\.(?:\d+\.){0,2})\s+(\S.{0,110}?)\s*$")
def heading(line, stack):
    m = HEAD.match(line)
    if not m: return None
    hid, title = m.group(1).rstrip("."), m.group(2)
    if title.endswith((".", ",", ";", ":")) or re.search(r"\b(must|shall|should|may)\b", title): return None
    if not any(ch.isupper() for ch in title[:1]): return None
    parts = hid.split(".")
    if len(parts) == 1:
        n = lambda x: re.sub(r"[^a-z0-9]", "", x.lower())
        if hid not in toc: return None
        a, b = n(toc[hid]), n(title)
        if hid.isdigit():
            return (hid, title) if a == b else None
        # lettered appendix sections: TOC may differ in plural form ("PENETRATION TEST" vs "Penetration Tests")
        return (hid, title) if (a == b or a.startswith(b) or b.startswith(a)) else None
    parent = ".".join(parts[:-1])
    return (hid, title) if parent in stack else None

records, glossary, unassigned = [], [], []
cur, stack, chapter, section, mode = None, set(), None, None, "front"
ctrl_group = None
for kind, pg, v in items:
    if kind == "line":
        s = v.strip()
        if re.match(r"^DEFINITIONS OF TERMS$", s): mode = "defs"; cur = None; continue
        if re.match(r"^APPENDIX:", s):
            mode = "appendix"; chapter = {"number": "Appendix", "title": s.split(":", 1)[1].strip().title()}; stack = set()
            cur = {"clause": "Appendix", "chapter": chapter, "title": s.split(":", 1)[1].strip(), "page": pg, "kind": "section", "_lines": []}
            records.append(cur); continue
        h = heading(s, stack)
        if h and (mode != "front" or h[0] == "1"):
            if mode == "front": mode = "body"
            hid, title = h
            parts = hid.split(".")
            stack = {".".join(parts[:k]) for k in range(1, len(parts) + 1)}
            if len(parts) == 1 and hid.isdigit():
                chapter = {"number": hid, "title": toc.get(hid, title).title()}
            cur = {"clause": hid, "chapter": chapter, "title": title, "page": pg, "kind": "section", "_lines": []}
            records.append(cur); continue
        if mode == "front": continue
        if mode == "defs" and glossary and kind == "line":
            glossary[-1]["definition"] += "\n" + s; continue
        if cur is not None: cur["_lines"].append(s)
        else: unassigned.append({"page": pg, "line": s})
    else:
        cells = [c for c in v if c]
        if not cells: continue
        if mode == "defs" or (cells[0] in ("Term",) and len(cells) > 1):
            mode = "defs"
            if cells[0] == "Term": continue
            if len(cells) >= 2 and not v[0] == "" or (len(cells) >= 2 and v[0] == "" and v[1]):
                glossary.append({"term": cells[0].replace("\n", " "), "definition": "\n".join(cells[1:])})
            elif glossary:
                glossary[-1]["definition"] += "\n" + "\n".join(cells)
            continue
        cid = next((c for c in cells if CTRL_ID.match(c)), None)
        gig = next((c for c in cells if re.match(r"^GIG\d?$", c)), None)
        rest = [c for c in cells if c not in (cid, gig)]
        if cid:
            depth = cid.count(".")
            if depth <= 1 and len(rest) == 1 and len(rest[0]) < 140 and "\n" not in rest[0] and depth < 2 and (v[0] == "" or depth == 0):
                # group / sub-group heading row
                if depth == 0: ctrl_group = {"id": cid, "title": rest[0]}
                rec = {"clause": cid, "chapter": chapter, "title": rest[0], "page": pg, "kind": "control_heading",
                       "group": ctrl_group, "applies_to_gig": gig if gig != "GIG" else None, "_lines": []}
                # CIS safeguards are listed by title only: keep as control records
                if cid.startswith("CIS-") and depth == 1:
                    rec["kind"] = "control"
                records.append(rec); cur = rec
            else:
                cur = {"clause": cid, "chapter": chapter, "title": "", "page": pg, "kind": "control",
                       "group": ctrl_group, "applies_to_gig": gig, "_lines": rest}
                records.append(cur)
        else:
            if re.match(r"^GIG\d$", cells[0]) and len(cells) >= 2:  # GIG description table
                cur = {"clause": cells[0], "chapter": chapter, "title": "",
                       "page": pg, "kind": "definition_table_row", "_lines": cells[1:]}
                records.append(cur); continue
            if cells == ["GIG", "Gaming Implementation Group (GIG) Description"]: continue
            if cur is not None: cur["_lines"].extend(cells)
            else: unassigned.append({"page": pg, "line": " | ".join(cells)})

ITEM = re.compile(r"^([a-z]{1,2}[.)]|[ivxl]+[.)]|\d{1,2}[.)]|NOTE:|•|)\s")
def join(ls):
    out, buf = [], ""
    for chunk in ls:
        for l in chunk.split("\n"):
            s = l.strip()
            if not s: continue
            if ITEM.match(s) and buf: out.append(buf); buf = s
            elif buf and re.search(r"[A-Za-z]-$", buf): buf = buf + s
            else: buf = (buf + " " + s) if buf else s
    if buf: out.append(buf)
    return "\n".join(re.sub(r"\s{2,}", " ", x) for x in out)

REF = re.compile(r"\bGLI-(?:GSF-)?\d+\b|\bISO/IEC\s?\d+(?:-\d+)?|\bFIPS\s?\d{3}(?:-\d)?|\bNIST\b[^.;,]{0,40}?\(?SP\s?\d{3}-\d+\)?|\bNIST Cybersecurity Framework|\bRFC\s?\d{3,4}\b|\bPCI DSS\b|\bOWASP(?: Top 10| Security Testing Guides?)?|\bOSSTMM\b|\bPTES\b|\bCVSS\b|\bSP\s?800-\d+\b|\bCritical Security Controls, Version [\d.]+")
for i, r in enumerate(records):
    t = join(r.pop("_lines"))
    r.update({"id": f"{std_id}:{r['clause']}", "text": t, "seq": i + 1,
              "normative": bool(re.search(r"\b(shall|must)\b", t, re.I)) or r["kind"] == "control",
              "references": sorted(set(x.strip() for x in REF.findall(t)) - {std_id})})
for g in glossary:
    g["definition"] = join([g["definition"]])
json.dump({"records": records, "glossary": glossary, "unassigned_lines": unassigned, "toc": toc},
          open(out, "w"), indent=1, ensure_ascii=False)
kinds = {}
for r in records: kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
print(f"{std_id}: {len(records)} records {kinds}, {len(glossary)} terms, unassigned {len(unassigned)}")
