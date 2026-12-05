"""Word-for-word check: every word of the standard's body text must appear in the parsed
records (clause text, titles, numbers) and the parser must not add any word.
Usage: verify_coverage.py <layout.txt> <parsed.json>"""
import json, re, sys, collections
def verify(src, d):
  raw = open(src, encoding="utf-8").read()
  lines = raw.replace("\f", "\n").split("\n")
  # body = from first line of the first clause to the glossary heading
  first = next(r["clause"] for r in d["records"] if r.get("kind") != "section")
  start = next(i for i, l in enumerate(lines) if re.match(r"^\s{0,3}%s\s" % re.escape(first), l) and "...." not in l)
  end = next((i for i, l in enumerate(lines) if i > start and re.match(r"^\s*GLOSSARY OF KEY TERMS\s*$", l, re.I)), len(lines))
  std = d["records"][0]["id"].split(":")[0]
  num = std.split("-", 1)[1]
  furn = re.compile(r"^\s*(GLI Standard #|%s\s+[–-]|Copyright|\d{1,3}\s*$|(January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, \d{4}\s*$|Version \d)|.*All Rights Reserved|.*\S\s{3,}Page \d+\s*$" % re.escape(std))
  heads = {s["id"] for s in [r["section"] for r in d["records"]]}
  body = []
  for l in lines[start:end]:
      if furn.match(l): continue
      m = re.match(r"^\s*([0-9A-Z]+\.\d+)\s+\S", l)
      if m and m.group(1) in d["toc"]["sections"] and not re.match(r"^\s{0,3}[0-9A-Z]+\.\d+\.\d+", l):
          continue  # section heading line
      if re.match(r"^\s*(Chapter|CHAPTER|Appendix|APPENDIX)\s*[0-9A-Z]+\b", l) and len(l.strip()) < 90:
          continue  # chapter heading line
      body.append(l)
  W = lambda s: re.findall(r"[A-Za-z0-9’']+", s)
  srcw = collections.Counter(w for l in body for w in W(l))
  # section-text records: their number and title are the (excluded) heading line, so count only the text
  recw = collections.Counter(w for r in d["records"] for w in W(
      r["text"] if r.get("kind") == "section" else r["clause"] + " " + r["title"] + " " + r["text"]))
  missing = {w: n - recw[w] for w, n in srcw.items() if n > recw[w]}
  extra = {w: n - srcw[w] for w, n in recw.items() if n > srcw[w]}

  return missing, extra, sum(srcw.values()), sum(recw.values())

if __name__ == "__main__":
    m, a, sw, rw = verify(sys.argv[1], json.load(open(sys.argv[2])))
    print("source words", sw, "record words", rw); print("  missing:", m or "none"); print("  added:", a or "none")
