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
ap.add_argument("--infer-clause-numbers", action="store_true",
                help="with --ocr-clause-numbers: where an OCR reading is not the next number in its section, use the "
                     "next number in the section (each one is listed in extraction.verification.note)")
ap.add_argument("--parser", choices=["series", "gsf", "reference"],
                help="series: GLI Standard Series layout (chapters, x.y.z clauses); gsf: GSF-style numbered headings and "
                     "control tables (also GLI-LGS, GLI-CMP); reference: policies and notices without clause numbers. "
                     "Default: gsf for GLI-GSF-*, otherwise series.")
ap.add_argument("--family", choices=["series", "gsf", "guide", "policy"],
                help="Document family stored in the record set (default from --parser)")
ap.add_argument("--misprint", action="append", default=[], metavar="PRINTED=CLAUSE",
                help="series only: a clause number GLI misprinted, e.g. 13.1=1.3.1. The first line that starts with "
                     "PRINTED is read as CLAUSE. Each correction is recorded in extraction.verification.")
a = ap.parse_args()
parser = a.parser or ("gsf" if a.std.startswith("GLI-GSF-") else "series")
is_gsf = parser == "gsf"
FAMILIES = {"series": "GLI Standard Series", "gsf": "GLI Gaming Security Framework", "guide": "GLI Guide",
            "policy": "GLI Policy"}
FAMILY = FAMILIES[a.family or {"reference": "policy"}.get(parser, parser)]
tmp = tempfile.mkdtemp()
parsed_path = os.path.join(tmp, "parsed.json")

misprints_applied = []
if parser == "reference":
    subprocess.run([sys.executable, "-I", os.path.join(HERE, "parse_reference.py"), a.pdf, a.std, parsed_path], check=True)
    from parse_reference import verify
    vsrc = a.pdf
    note = ("Policy or notice without clause numbers: one record per heading, keyed p<page>.<n> by the page and order "
            "where the heading appears. Words not in records are page header and footer lines.")
elif is_gsf:
    subprocess.run([sys.executable, "-I", os.path.join(HERE, "parse_gsf.py"), a.pdf, a.std, parsed_path], check=True)
    from verify_gsf import verify
    vsrc = a.pdf
    note = "Words not in records are table column headers and section headings (e.g. 'Term', 'Descriptions', 'DEFINITIONS OF TERMS'); GIG column values are stored in applies_to_gig."
else:
    layout = os.path.join(tmp, "layout.txt")
    ocr_report = None
    if a.ocr_clause_numbers:
        ocr_report = os.path.join(tmp, "ocr.json")
        subprocess.run([sys.executable, "-I", os.path.join(HERE, "ocr_clause_numbers.py"), a.pdf, layout, ocr_report]
                       + (["--infer-from-sequence"] if a.infer_clause_numbers else []), check=True)
        ocr = json.load(open(ocr_report)); probs = ocr["problems"]; inferred = ocr.get("inferred", [])
        if probs and not a.force: sys.exit(f"REFUSED: OCR'd clause numbers need checking: {probs[:5]}")
    else:
        subprocess.run(["pdftotext", "-layout", a.pdf, layout], check=True)
    if a.misprint:
        txt = open(layout, encoding="utf-8").read()
        for mp in a.misprint:
            printed, fixed = mp.split("=", 1)
            pat = re.compile(r"^(\s{0,3})%s(?=\s)" % re.escape(printed), re.M)
            m = pat.search(txt)
            if not m: sys.exit(f"REFUSED: misprint '{printed}' not found at the start of any line")
            page = txt.count("\f", 0, m.start()) + 1
            txt = txt[:m.start()] + m.group(1) + fixed + txt[m.end():]
            misprints_applied.append({"printed": printed, "read_as": fixed, "pdf_page": page})
        open(layout, "w", encoding="utf-8").write(txt)
    subprocess.run([sys.executable, "-I", os.path.join(HERE, "parse_gli_v2.py"), layout, a.std, parsed_path], check=True)
    from verify_coverage import verify
    vsrc = layout
    note = "Words not in records are chapter/section heading lines, which are stored in chapter/section titles."
    if misprints_applied:
        note += " Clause numbers GLI misprinted were read as the clause they belong to: " + "; ".join(
            f"'{m['printed']}' on PDF page {m['pdf_page']} read as {m['read_as']}" for m in misprints_applied) + \
            " (clause text unchanged; the printed number is not counted)."
    if a.ocr_clause_numbers:
        note += " Clause numbers in this PDF are images; they were read by OCR, checked to be sequential within each section, and inserted. They are counted as source words."
        if inferred:
            note += (f" {len(inferred)} of them could not be read reliably by OCR and were taken from their position in the "
                     "section sequence (GLI numbers clauses 1, 2, 3 ... within each section): " + "; ".join(
                         f"{x['used']} '{x['heading']}' (PDF page {x['pdf_page']}, OCR read '{x['ocr_read']}')" for x in inferred) + ".")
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
    if is_gsf and r.get("applies_to_gig") is not None: rec["applies_to_gig"] = r.get("applies_to_gig")
    elif is_gsf: rec["applies_to_gig"] = None
    records.append(rec)
doc = {
    "schema_version": "1.0",
    "standard": {"id": a.std, "title": a.title, "version": a.version, "date": a.date, "date_label": a.date_label,
                 "family": FAMILY},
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
vkey = lambda v: tuple(int(x) for x in re.split(r"[.-]", v))
prev = sorted([f[:-5] for f in os.listdir(std_dir) if re.match(r"^(\d+\.\d+|\d{4}-\d{2}-\d{2})\.json$", f) and f[:-5] != a.version], key=vkey)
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
