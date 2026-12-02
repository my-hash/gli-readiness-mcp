"""Some GLI PDFs (e.g. GLI-33 v2.0) draw clause numbers as small images instead of text, so
pdftotext loses them. This script OCRs only those number images (tesseract) and writes a
pdftotext -layout file with each number put back in front of its clause heading.
Every inserted number is reported so it can be checked. Usage:
  ocr_clause_numbers.py <pdf> <out_layout.txt> <report.json>"""
import json, re, subprocess, sys, tempfile, os
import pdfplumber

pdf_path, out_path, report_path = sys.argv[1:4]
tmp = tempfile.mkdtemp()
pdf = pdfplumber.open(pdf_path)
report, pages_out = [], []
for i, page in enumerate(pdf.pages):
    layout = subprocess.run(["pdftotext", "-layout", "-f", str(i + 1), "-l", str(i + 1), pdf_path, "-"],
                            capture_output=True, text=True).stdout.rstrip("\f")
    bb = subprocess.run(["pdftotext", "-bbox-layout", "-f", str(i + 1), "-l", str(i + 1), pdf_path, "-"],
                        capture_output=True, text=True).stdout
    bbox_lines = [(float(m.group(1)), float(m.group(2)), " ".join(re.findall(r">([^<]+)</word>", m.group(3))))
                  for m in re.finditer(r'<line xMin="([\d.]+)" yMin="([\d.]+)"[^>]*>(.*?)</line>', bb, re.S)]
    imgs = [im for im in page.images if im["x0"] < 100 and 10 < im["width"] < 60 and im["height"] < 20]
    heads = []
    for im in sorted(imgs, key=lambda im: im["top"]):
        # heading text = the pdftotext line on the same baseline, right of the image
        cands = [(abs(y - im["top"]), t) for x, y, t in bbox_lines if x > im["x1"] - 2 and abs(y - im["top"]) < 6]
        text = min(cands)[1] if cands else ""
        crop = page.crop((im["x0"] - 2, im["top"] - 2, im["x1"] + 2, im["bottom"] + 2)).to_image(resolution=400)
        png = os.path.join(tmp, f"p{i}_{round(im['top'])}.png"); crop.save(png)
        ocr = subprocess.run(["tesseract", png, "-", "--psm", "7", "-c", "tessedit_char_whitelist=0123456789.ABC"],
                             capture_output=True, text=True).stdout.strip()
        heads.append((ocr, text))
    lines = layout.split("\n"); pos = 0
    for ocr, text in heads:
        target = re.sub(r"\s+", "", text)
        for j in range(pos, len(lines)):
            if target and re.sub(r"\s+", "", lines[j]).startswith(target[:40]):
                lines[j] = f"{ocr}   {lines[j].strip()}"; pos = j + 1
                report.append({"pdf_page": i + 1, "number": ocr, "heading": text, "placed": True}); break
        else:
            report.append({"pdf_page": i + 1, "number": ocr, "heading": text, "placed": False})
    pages_out.append("\n".join(lines))
open(out_path, "w").write("\f".join(pages_out))
# sanity: numbers should be well formed and sequential within each section
bad, prev = [], {}
for r in report:
    n = r["number"]
    if not re.match(r"^([0-9]+|[A-C])\.[0-9]+\.[0-9]+$", n) or not r["placed"]:
        bad.append(r); continue
    sec, k = n.rsplit(".", 1)
    if prev.get(sec, 0) + 1 != int(k): bad.append({**r, "problem": f"expected {sec}.{prev.get(sec, 0) + 1}"})
    prev[sec] = int(k)
json.dump({"inserted": report, "problems": bad}, open(report_path, "w"), indent=1, ensure_ascii=False)
print(f"{len(report)} clause numbers OCR'd; {len(bad)} need checking")
