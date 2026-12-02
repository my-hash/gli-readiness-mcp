"""Automated checks on annotation overlays:
1) every catalogue record has exactly one annotation and text_sha256 matches the current text;
2) every number written in evidence_needed / condition appears in the record's own text
   (for GSF-1 CIS-x.y rows: in the linked CIS safeguard text) - catches invented limits;
3) informative records flagged normative and requirements with no evidence are listed for a human look."""
import json, os, re, hashlib, glob, sys
CAT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "catalogue")
_cis_path = os.path.join(CAT, "CIS-Controls", "8.1.2.json")
cis = {s["id"]: s for s in json.load(open(_cis_path))["safeguards"]} if os.path.exists(_cis_path) else {}
WORDNUM = {"one":"1","two":"2","three":"3","four":"4","five":"5","six":"6","seven":"7","eight":"8","nine":"9","ten":"10","twelve":"12","fifteen":"15","twenty":"20","thirty":"30","forty-five":"45","sixty":"60","ninety":"90","seventy-two":"72","twenty-four":"24","thirty-five":"35","hundred":"100","fourteen":"14","fifty":"50","eighteen":"18","sixteen":"16"}
def nums(s):
    s2 = s.lower()
    out = set(re.findall(r"\d+(?:\.\d+)?", s2))
    for w, n in WORDNUM.items():
        if re.search(r"\b" + w + r"\b", s2): out.add(n)
    return out
report = {}
for f in sorted(glob.glob(os.path.join(CAT, "annotations", "*", "*.json"))):
    a = json.load(open(f)); std, ver = a["standard"], a["version"]
    recs = {r["id"]: r for r in json.load(open(os.path.join(CAT, std, ver + ".json")))["records"]}
    ann = {x["id"]: x for x in a["annotations"]}
    issues = {"missing": sorted(set(recs) - set(ann)), "extra": sorted(set(ann) - set(recs)), "stale": [], "numbers_not_in_text": [], "requirement_without_evidence": [], "normative_marked_informative": []}
    for i, x in ann.items():
        r = recs.get(i)
        if not r: continue
        if hashlib.sha256(r["text"].encode()).hexdigest() != x["text_sha256"]: issues["stale"].append(i)
        src = r["title"] + " " + r["text"] + " " + r["ref"]
        if r["ref"].startswith("CIS-") and r["ref"] in cis: src += " " + cis[r["ref"]]["text"]
        allowed = nums(src) | {"1", "2", "3"}  # GIG1-3 / IG1-3 labels
        ev = " ".join(x["evidence_needed"]) + " " + (x["condition"] or "")
        ev_clean = re.sub(r"\b(GLI|GSF|ISO/IEC|FIPS|TLS|CIS|GIS|LGIS|OGIS|IG|GIG)[- ]?[\d.\-]+", " ", ev)
        ev_clean = re.sub(r"\b\d+(\.\d+)+\b", " ", ev_clean)  # clause references like 2.13.4
        bad = sorted(nums(ev_clean) - allowed, key=lambda z: float(z))
        if bad: issues["numbers_not_in_text"].append({"id": i, "numbers": bad, "evidence": ev[:300]})
        if x["applicability"] in ("requirement", "conditional") and not x["evidence_needed"]: issues["requirement_without_evidence"].append(i)
        if x["applicability"] == "informative" and r["normative"]: issues["normative_marked_informative"].append(i)
    report[f"{std} {ver}"] = issues
    print(f"{std} {ver}: {len(ann)} annotations | missing {len(issues['missing'])} extra {len(issues['extra'])} stale {len(issues['stale'])} | "
          f"numbers-not-in-text {len(issues['numbers_not_in_text'])} | req-without-evidence {len(issues['requirement_without_evidence'])} | normative-but-informative {len(issues['normative_marked_informative'])}")
json.dump(report, open(sys.argv[1] if len(sys.argv) > 1 else "/dev/null", "w"), indent=1, ensure_ascii=False)
