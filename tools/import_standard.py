"""Import one version of a GLI standard / GSF module into the catalogue.

  python3 import_standard.py --pdf <file.pdf> --std GLI-19 --title "Standards for Interactive Gaming Systems" \
      --version 4.0 --date 2026-11-03 --date-label "Revision Date" [--revision-history <file.pdf>]

Steps: parse -> word-for-word verification against the PDF -> build the record set ->
validate against catalogue/schema/gli-standard.schema.json -> diff against the latest
catalogued version of the same standard -> write catalogue/<STD>/<version>.json,
catalogue/<STD>/diff-<old>-to-<new>.json and refresh catalogue/index.json.
Refuses to write if validation fails or if the parser added words that are not in the PDF."""
import argparse, datetime, hashlib, json, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
CAT = os.path.join(os.path.dirname(HERE), "catalogue")
TOOL_VERSION = "1.0"

ap = argparse.ArgumentParser()
ap.add_argument("--pdf", required=True); ap.add_argument("--std", required=True)
ap.add_argument("--title", required=True); ap.add_argument("--version", required=True)
ap.add_argument("--date", required=True); ap.add_argument("--date-label", required=True)
ap.add_argument("--revision-history"); ap.add_argument("--force", action="store_true")
ap.add_argument("--ocr-clause-numbers", action="store_true", help="PDF draws clause numbers as images: OCR them back in (tools/ocr_clause_numbers.py)")
a = ap.parse_args()
is_gsf = a.std.startswith("GLI-GSF-")
tmp = tempfile.mkdtemp()
parsed_path = os.path.join(tmp, "parsed.json")

if is_gsf:
    subprocess.run([sys.executable, "-I", os.path.join(HERE, "parse_gsf.py"), a.pdf, a.std, parsed_path], check=True)
    from verify_gsf import verify
    vsrc = a.pdf
    note = "Words not in records are table column headers and section headings (e.g. 'Term', 'Descriptions', 'DEFINITIONS OF TERMS'); GIG column values are stored in applies_to_gig."
else:
    layout = os.path.join(tmp, "layout.txt")
    ocr_report = None
    if a.ocr_clause_numbers:
        ocr_report = os.path.join(tmp, "ocr.json")
        subprocess.run([sys.executable, "-I", os.path.join(HERE, "ocr_clause_numbers.py"), a.pdf, layout, ocr_report], check=True)
        probs = json.load(open(ocr_report))["problems"]
        if probs and not a.force: sys.exit(f"REFUSED: OCR'd clause numbers need checking: {probs[:5]}")
    else:
        subprocess.run(["pdftotext", "-layout", a.pdf, layout], check=True)
    subprocess.run([sys.executable, "-I", os.path.join(HERE, "parse_gli_v2.py"), layout, a.std, parsed_path], check=True)
    from verify_coverage import verify
    vsrc = layout
    note = "Words not in records are chapter/section heading lines, which are stored in chapter/section titles."
    if a.ocr_clause_numbers:
        note += " Clause numbers in this PDF are images; they were read by OCR, checked to be sequential within each section, and inserted. They are counted as source words."
parsed = json.load(open(parsed_path))
missing, added, sw, rw = verify(vsrc, parsed)
if added and not a.force:
    sys.exit(f"REFUSED: parser output contains words not in the PDF: {added}")

pages = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", a.pdf], capture_output=True, text=True).stdout).group(1))
records = []
for r in parsed["records"]:
    rec = {"id": f"{a.std}:{r['clause']}", "standard": a.std, "version": a.version, "ref": r["clause"],
           "kind": r.get("kind", "clause"), "chapter": r.get("chapter"), "section": r.get("section"),
           "group": r.get("group"), "title": r["title"], "text": r["text"], "page": r["page"], "seq": r["seq"],
           "normative": r["normative"], "references": r["references"]}
    if is_gsf: rec["applies_to_gig"] = r.get("applies_to_gig")
    records.append(rec)
doc = {
    "schema_version": "1.0",
    "standard": {"id": a.std, "title": a.title, "version": a.version, "date": a.date, "date_label": a.date_label,
                 "family": "GLI Gaming Security Framework" if is_gsf else "GLI Standard Series"},
    "source": {"file": os.path.basename(a.pdf), "sha256": hashlib.sha256(open(a.pdf, "rb").read()).hexdigest(),
               "pages": pages, "revision_history_file": os.path.basename(a.revision_history) if a.revision_history else None},
    "extraction": {"tool": "gli-mcp/tools/import_standard.py", "tool_version": TOOL_VERSION,
                   "date": datetime.date.today().isoformat(),
                   "verification": {"method": f"word-for-word count comparison ({sw} source words, {rw} record words)",
                                    "missing_words": missing, "added_words": added, "note": note}},
    "records": records, "glossary": parsed["glossary"],
}
import jsonschema
schema = json.load(open(os.path.join(CAT, "schema", "gli-standard.schema.json")))
jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker()).validate(doc)
ids = [r["id"] for r in records]
if len(ids) != len(set(ids)):
    dup = sorted({i for i in ids if ids.count(i) > 1})
    sys.exit(f"REFUSED: duplicate record ids {dup}")

# ---- diff against the latest catalogued version
std_dir = os.path.join(CAT, a.std); os.makedirs(std_dir, exist_ok=True)
vkey = lambda v: tuple(int(x) for x in v.split("."))
prev = sorted([f[:-5] for f in os.listdir(std_dir) if re.match(r"^\d+\.\d+\.json$", f) and f[:-5] != a.version], key=vkey)
diff = None
if prev:
    old = json.load(open(os.path.join(std_dir, prev[-1] + ".json")))
    o = {r["id"]: r for r in old["records"]}; n = {r["id"]: r for r in records}
    diff = {"standard": a.std, "from_version": prev[-1], "to_version": a.version,
            "added": sorted(set(n) - set(o), key=lambda i: n[i]["seq"]),
            "removed": sorted(set(o) - set(n), key=lambda i: o[i]["seq"]),
            "changed": [{"id": i, "title_changed": o[i]["title"] != n[i]["title"], "old_text": o[i]["text"], "new_text": n[i]["text"]}
                        for i in sorted(set(o) & set(n), key=lambda i: n[i]["seq"])
                        if o[i]["text"] != n[i]["text"] or o[i]["title"] != n[i]["title"]],
            "note": "Clause numbers can be renumbered between versions; check 'removed' and 'added' together, and confirm against GLI's revision history document."}
    json.dump(diff, open(os.path.join(std_dir, f"diff-{prev[-1]}-to-{a.version}.json"), "w"), indent=1, ensure_ascii=False)

out = os.path.join(std_dir, a.version + ".json")
json.dump(doc, open(out, "w"), indent=1, ensure_ascii=False)

# ---- index of what is catalogued; 'current' = highest version
idx_path = os.path.join(CAT, "index.json")
idx = json.load(open(idx_path)) if os.path.exists(idx_path) else {"schema_version": "1.0", "standards": {}}
e = idx["standards"].setdefault(a.std, {"versions": {}})
e["versions"][a.version] = {"file": f"{a.std}/{a.version}.json", "title": a.title, "date": a.date,
                            "records": len(records), "glossary_terms": len(doc["glossary"]), "source_sha256": doc["source"]["sha256"]}
e["current"] = max(e["versions"], key=vkey)
idx["standards"] = dict(sorted(idx["standards"].items()))
json.dump(idx, open(idx_path, "w"), indent=1, ensure_ascii=False)
print(f"{a.std} {a.version}: {len(records)} records, {len(doc['glossary'])} terms -> {out}")
print(f"  verification: missing {missing or 'none'}; added {added or 'none'}")
if diff: print(f"  diff vs {diff['from_version']}: +{len(diff['added'])} -{len(diff['removed'])} ~{len(diff['changed'])}")
