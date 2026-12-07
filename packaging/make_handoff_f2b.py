"""Пакет для друкарні (зразки коробки Ф2-Б): ТЗ і проєкт у PDF + розгортки, друк, пломба, ручка, інструкції → ZIP.

Запуск: /opt/cadenv/bin/python packaging/make_handoff_f2b.py   (після packaging/design_f2b.py)
Результат: packaging/handoff_f2b/00_TZ_box_F2B.pdf, 03_design_f2b.pdf і STICKBOX_01_box_F2B_samples.zip
PDF друкує Chromium через Node-Playwright (як ТЗ на форми, cad/make_handoff.py)."""
import json
import os
import re
import subprocess
import sys
import zipfile

import markdown

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "cad"))
from make_handoff import CSS as _CSS  # noqa: E402  (той самий стиль сторінки, що й ТЗ на форми)

CSS = _CSS + "\nimg { max-height: 125mm; width: auto; }\n"   # високі креслення не лишають напівпорожніх сторінок

SRC = os.path.join(HERE, "design_f2b")
OUT = os.path.join(HERE, "handoff_f2b")
PDF_TZ = os.path.join(OUT, "00_TZ_box_F2B.pdf")
PDF_DESIGN = os.path.join(OUT, "03_design_f2b.pdf")
ZIP = os.path.join(OUT, "STICKBOX_01_box_F2B_samples.zip")
TAGS = ("0", "m05", "m10")
FILES = {
    "01_dielines": [f"dielines/f2b_gap{t}{s}" for t in TAGS for s in ("_1to1.pdf", ".dxf", "_drawing.pdf", "_drawing.png")],
    "02_print": [f"print/f2b_outside_gap{t}_1to1.{e}" for t in TAGS for e in ("pdf", "svg")] + ["print/f2b_outside_proof.png"],
    "03_seal": [f"print/seal_26x80{s}" for s in (".pdf", ".svg", "_cut.pdf", "_cut.dxf", "_proof.png")],
    "04_ribbon": ["ribbon_handle.pdf", "ribbon_handle.png"],
    "05_instructions": ["packing_sequence.png", "unboxing_sequence.png"],
    "06_renders": ["views.png"] + [f"renders/{n}.png" for n in ("hero_front", "hero_back", "side_left", "section")],
    "07_reference": ["results.json"],
}


def md_to_html(md):
    """Python-Markdown суворіший за GitHub: вкладені списки — 4 пробіли, перед списком і таблицею — порожній рядок,
    таблиця всередині пункту списку виноситься на верхній рівень."""
    out = []
    is_item = lambda t: bool(re.match(r"^\s*(\* |\d+\. )", t))
    for ln in md.split("\n"):
        if re.match(r"^ {2,3}\|", ln):                       # таблиця з відступом під пунктом списку
            ln = ln.lstrip()
            if out and not out[-1].lstrip().startswith("|"):
                out.append("")
        elif out and out[-1].startswith("|") and ln.strip() and not ln.startswith("|"):
            out.append("")
        m = re.match(r"^( {2,3})(\* |\d+\. )", ln)
        if m:
            ln = "    " + ln[len(m.group(1)):]
        if is_item(ln) and out and out[-1].strip() and not is_item(out[-1]) and not out[-1].startswith((" ", "\t")):
            out.append("")
        out.append(ln)
    return markdown.markdown("\n".join(out), extensions=["tables", "sane_lists", "fenced_code"])


def build_pdf(src, dst, title):
    body = md_to_html(open(os.path.join(HERE, "docs", src), encoding="utf-8").read())
    html = f"<!doctype html><html lang='uk'><head><meta charset='utf-8'><style>{CSS}</style></head><body>{body}</body></html>"
    tmp = os.path.join(OUT, "_tz.html")                      # поруч із docs/: відносні шляхи ../design_f2b/ збігаються
    open(tmp, "w", encoding="utf-8").write(html)
    footer = ("<div style='font-size:7pt;width:100%;text-align:center;color:#777'>"
              f"STICKBOX 01 · {title} · <span class='pageNumber'></span>/<span class='totalPages'></span></div>")
    js = ("const { chromium } = require('playwright');(async()=>{const b=await chromium.launch();const p=await b.newPage();"
          f"await p.goto({json.dumps('file://' + tmp)});await p.waitForLoadState('networkidle');"
          f"await p.pdf({{path:{json.dumps(dst)},format:'A4',printBackground:true,displayHeaderFooter:true,"
          f"headerTemplate:'<span></span>',footerTemplate:{json.dumps(footer)},"
          "margin:{top:'16mm',bottom:'16mm',left:'15mm',right:'15mm'}});await b.close();})();")
    subprocess.run(["node", "-e", js], check=True, cwd=os.path.join(ROOT, "cad", "render"))
    os.remove(tmp)


def build_zip():
    missing = []
    with zipfile.ZipFile(ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write(PDF_TZ, os.path.basename(PDF_TZ))
        z.write(PDF_DESIGN, f"07_reference/{os.path.basename(PDF_DESIGN)}")
        for folder, rels in FILES.items():
            for rel in rels:
                p = os.path.join(SRC, rel)
                if os.path.exists(p):
                    z.write(p, f"{folder}/{os.path.basename(rel)}")
                else:
                    missing.append(p)
    if missing:
        print("MISSING:", *missing, sep="\n  ")
        sys.exit(1)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    build_pdf("04_print_shop_brief_f2b.md", PDF_TZ, "ТЗ на зразки коробки Ф2-Б")
    build_pdf("03_design_f2b.md", PDF_DESIGN, "Коробка Ф2-Б, проєкт (етап 1)")
    build_zip()
    with zipfile.ZipFile(ZIP) as z:
        n, size = len(z.infolist()), sum(i.file_size for i in z.infolist())
    print(f"ok {os.path.relpath(ZIP, ROOT)}: {n} файлів, {size / 1e6:.1f} МБ → {os.path.getsize(ZIP) / 1e6:.1f} МБ")
