"""Import CIS Critical Security Controls safeguards (verbatim) from the text of the CIS Controls guide
and link them to the GSF-1 CIS-x.y records. The guide prints every safeguard twice (main body and the
'Controls and Safeguards Index'); both copies are parsed and must match word for word.
Usage: import_cis.py <guide.txt> <version> <out.json>"""
import json, re, sys, hashlib, datetime, os
src, version, out = sys.argv[1:4]
raw = open(src, encoding="utf-8").read()
lines = raw.split("\n")
idx_start = next(i for i, l in enumerate(lines) if l.strip() == "Controls and Safeguards Index")
HDR = re.compile(r"^(CIS Controls v[\d.]+ .* [A-Z]?\d+|[A-Z]?\d+ .* CIS Controls v[\d.]+)\s*$")

def parse(block):
    controls, sg, cur, ctl, mode = {}, [], None, None, None
    i = 0
    while i < len(block):
        l = block[i].rstrip(); s = l.strip()
        if s == "www.cisecurity.org": break  # back cover
        if not s or HDR.match(s): i += 1; continue
        m = re.match(r"^CONTROL (\d+)$", s)
        if m:
            ctl = m.group(1); controls[ctl] = {"control": ctl, "title": block[i + 1].strip(), "overview": []}
            cur = None; mode = "ctl"; i += 2; continue
        m = re.match(r"^Safeguard (\d+\.\d+): (.*)$", s)
        if m:
            title = m.group(2); i += 1
            while not block[i].strip().startswith("Asset Type:"):
                title += " " + block[i].strip(); i += 1
            meta = block[i].strip(); i += 1
            if block[i].strip().startswith("|"):  # IG list wrapped to its own line
                meta += " " + block[i].strip(); i += 1
            mm = re.match(r"^Asset Type: (.*?) \| Security Function: (.*?)(?:\s*\|\s*\|?\s*(.*))?$", meta)
            cur = {"safeguard": m.group(1), "title": title.strip(), "asset_type": mm.group(1), "security_function": mm.group(2),
                   "implementation_groups": (mm.group(3) or "").split(), "_lines": []}
            sg.append(cur); mode = "sg"; continue
        if s in ("Overview",) and mode == "ctl": i += 1; continue
        if s.startswith("Safeguards:") and mode == "ctl": i += 1; continue
        if s in ("Why is this Control critical?", "Procedures and tools", "Safeguards") or s.startswith("Appendix") :
            mode = "skip"; cur = None; i += 1; continue
        if mode == "sg" and cur: cur["_lines"].append(s)
        elif mode == "ctl" and ctl: controls[ctl]["overview"].append(s)
        i += 1
    for x in sg:
        t = ""
        for s in x.pop("_lines"):
            t = (t + s) if t.endswith("-") and re.search(r"[A-Za-z]-$", t) else (t + " " + s).strip()
        x["text"] = t
    for c in controls.values(): c["overview"] = " ".join(c["overview"])
    return controls, sg

body_start = next(i for i, l in enumerate(lines) if l.strip() == "CONTROL 1")
body_end = next(i for i, l in enumerate(lines) if i > body_start and re.match(r"^Appendix A", l.strip()) ) if any(re.match(r"^Appendix A", l.strip()) for l in lines[body_start:idx_start]) else idx_start
c1, s1 = parse(lines[body_start:idx_start])
c2, s2 = parse(lines[idx_start + 1:])
d1 = {x["safeguard"]: x for x in s1}; d2 = {x["safeguard"]: x for x in s2}
mismatch = [k for k in d1 if k not in d2 or d1[k]["text"] != d2[k]["text"] or d1[k]["title"] != d2[k]["title"]]
gsf = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "catalogue", "GLI-GSF-1", "1.1.json")))
links, title_diff = [], []
for r in gsf["records"]:
    if r["ref"].startswith("CIS-") and r["kind"] == "control":
        k = r["ref"][4:]
        if k not in d1: links.append({"gsf_ref": r["ref"], "found": False}); continue
        if re.sub(r"\W", "", r["title"].lower()) != re.sub(r"\W", "", d1[k]["title"].lower()):
            title_diff.append({"gsf_ref": r["ref"], "gsf_title": r["title"], "cis_title": d1[k]["title"]})
        links.append({"gsf_ref": r["ref"], "found": True, "gsf_gig": r.get("applies_to_gig"), "cis_ig": d1[k]["implementation_groups"]})
doc = {"schema_version": "1.0", "source_document": {"title": "CIS Critical Security Controls", "version": version,
        "file": os.path.basename(src), "sha256": hashlib.sha256(open(src, "rb").read()).hexdigest(),
        "license": "Creative Commons Attribution-NonCommercial-NoDerivatives 4.0 (CC BY-NC-ND 4.0). Commercial use requires prior approval of the Center for Internet Security, Inc. (per the guide's license page).",
        "imported": datetime.date.today().isoformat()},
       "controls": list(c1.values()),
       "safeguards": [{"id": f"CIS-{x['safeguard']}", **x} for x in s1],
       "gsf1_links": links,
       "verification": {"method": "Each safeguard is printed twice in the guide (body and index); both copies parsed and compared.",
                        "safeguards_body": len(s1), "safeguards_index": len(s2), "mismatched": mismatch,
                        "gsf1_title_differences": title_diff,
                        "mismatch_detail": [{"safeguard": k, "body_text": d1[k]["text"], "index_text": d2.get(k, {}).get("text")} for k in mismatch],
                        "note": "Where the two copies differ, 'text' holds the body copy; the index copy is kept in mismatch_detail."}}
json.dump(doc, open(out, "w"), indent=1, ensure_ascii=False)
print(f"controls {len(c1)}, safeguards body {len(s1)} / index {len(s2)}, mismatched {len(mismatch)} {mismatch[:5]}")
print(f"GSF-1 CIS controls linked {sum(l['found'] for l in links)}/{len(links)}; title differences {len(title_diff)}")
for t in title_diff: print("  ", t)
