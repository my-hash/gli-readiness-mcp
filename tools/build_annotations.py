"""Build an annotation overlay from a compact input file.
Input JSON: {"standard": "GLI-18", "version": "2.1", "entries": {"<ref>": [applicability, domain, [verification...], [evidence...], condition_or_null], ...}}
Every record in the catalogue file must have exactly one entry. Writes catalogue/annotations/<STD>/<version>.json.
Usage: build_annotations.py <input.json>"""
import json, hashlib, datetime, os, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__)); CAT = os.path.join(os.path.dirname(HERE), "catalogue")
inp = json.load(open(sys.argv[1]))
std, ver, E = inp["standard"], inp["version"], inp["entries"]
d = json.load(open(os.path.join(CAT, std, ver + ".json")))
recs = {r["ref"]: r for r in d["records"]}
missing, extra = set(recs) - set(E), set(E) - set(recs)
if missing or extra: sys.exit(f"REFUSED: missing {sorted(missing)[:10]} extra {sorted(extra)[:10]}")
APP = {"requirement", "conditional", "informative"}; DOM = {"code", "hardware", "process", "mixed", "n/a"}
VER = {"code_review", "functional_test", "configuration_review", "hardware_inspection", "documentation_review", "process_audit", "report_review"}
bad = [k for k, (a, dm, v, ev, c) in E.items() if a not in APP or dm not in DOM or not set(v) <= VER or (a == "conditional" and not c)]
if bad: sys.exit(f"REFUSED: invalid entries {bad[:10]}")
ref_doc = json.load(open(os.path.join(CAT, "annotations", "GLI-16", "3.0.json")))
out = {"schema_version": "1.0", "standard": std, "version": ver, "label": ref_doc["label"],
       "annotated": datetime.date.today().isoformat(), "vocab": ref_doc["vocab"], "annotations": []}
for ref, r in sorted(recs.items(), key=lambda x: x[1]["seq"]):
    a, dm, v, ev, c = E[ref]
    out["annotations"].append({"id": r["id"], "text_sha256": hashlib.sha256(r["text"].encode()).hexdigest(),
                               "applicability": a, "domain": dm, "verification": v, "evidence_needed": ev, "condition": c})
os.makedirs(os.path.join(CAT, "annotations", std), exist_ok=True)
json.dump(out, open(os.path.join(CAT, "annotations", std, ver + ".json"), "w"), indent=1, ensure_ascii=False)
print(std, ver, len(out["annotations"]), dict(collections.Counter(x["applicability"] for x in out["annotations"])), dict(collections.Counter(x["domain"] for x in out["annotations"])))
