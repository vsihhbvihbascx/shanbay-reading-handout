#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_handout.py —— 图片文章 → A4 打印讲义（标题 + 正文画词 + 长难句）

用法：
    python build_handout.py article.json              # 输出同目录 <slug>.pdf + <slug>-p1.png ...
    python build_handout.py article.json --dpi 150
    python build_handout.py article.json --out 我的讲义

JSON 字段（见 article.example.json）：
    slug          输出文件名（不含扩展名）
    source        标题上方小字（出处 / 日期 / 分类 / 词数）
    title_en      英文标题，换行用 \n
    title_cn      中文标题
    footer        页脚左侧文字（可省略）
    notes_label   右栏标题，默认 "笔记"
    paragraphs    [ "段落文本…" ]  —— 生词用 **word** 包起来，会印成绿色下划线
    sentences     [ {"text": "长难句", "ref": "¶11"} ]

依赖：Edge（或 Chrome）无头打印 + PyMuPDF + Pillow
"""
import argparse
import html
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import fitz  # PyMuPDF

# ---------------------------------------------------------------- 版式常量
PAGE_H = "296mm"          # 每节高度，比 A4(297mm) 少 1mm 防止串页
PAD_TOP_MM = 12
PAD_X_MM = 13
ART_W_MM = 132            # 正文列宽 = 182 - 44 - 6
NOTE_W_MM = 44
GAP_MM = 6
USABLE_BOTTOM_PT = 790.0  # 页脚线以上可用到的最低点（pt）
MM_PT = 72 / 25.4
LINE_MM = 8               # 笔记栏行距
LINE_PT = LINE_MM * MM_PT

MARK = "ZZMARK{}"


# ---------------------------------------------------------------- HTML 片段
def esc(text: str) -> str:
    return html.escape(text, quote=False)


def rich(text: str) -> str:
    """**word** → 绿色下划线高亮"""
    return re.sub(r"\*\*(.+?)\*\*", r'<span class="v">\1</span>', esc(text))


def css() -> str:
    return f"""
  @page {{ size: A4; margin: 0; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html {{ -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  body {{ background: #eef1f2; font-family: "Segoe UI", "Microsoft YaHei", system-ui, sans-serif;
          color: #1b2a2f; font-size: 9.2pt; line-height: 1.5; }}
  .page {{ width: 210mm; height: {PAGE_H}; background: #fff; padding: {PAD_TOP_MM}mm {PAD_X_MM}mm 12mm;
           position: relative; overflow: hidden; margin: 0 auto 6mm; }}
  .measure {{ height: auto; overflow: visible; }}
  @media print {{
    body {{ background: #fff; }}
    .page {{ margin: 0; page-break-after: always; break-after: page; }}
    .page:last-child {{ page-break-after: auto; break-after: auto; }}
  }}
  /* 横线：必须用 SVG 背景（Chromium 打印会丢掉 CSS 渐变） */
  .lines {{
    background-image: url("data:image/svg+xml;utf8,%3Csvg xmlns='http://www.w3.org/2000/svg' width='380' height='30' viewBox='0 0 380 30' preserveAspectRatio='none'%3E%3Cline x1='0' y1='29' x2='380' y2='29' stroke='%23c9dad7' stroke-width='1.2' vector-effect='non-scaling-stroke'/%3E%3C/svg%3E");
    background-repeat: repeat; background-size: 100% {LINE_MM}mm; background-position: 0 0; }}
  .pfoot {{ position: absolute; left: {PAD_X_MM}mm; right: {PAD_X_MM}mm; bottom: 5.5mm;
            display: flex; justify-content: space-between; font-size: 7.6pt; color: #9bb0b2; }}
  .src {{ font-size: 7.8pt; color: #7c9194; letter-spacing: .4px; }}
  .h-en {{ font-family: Georgia, "Times New Roman", serif; font-size: 20pt; line-height: 1.16;
           font-weight: 700; color: #10262b; margin: 1.8mm 0 1.4mm; letter-spacing: -.2px; }}
  .h-cn {{ font-size: 10.4pt; color: #3d565a; font-weight: 600; }}
  .rule {{ height: 1.6px; background: #17827a; margin: 3.4mm 0 4mm; }}
  .artwrap {{ display: grid; grid-template-columns: 1fr {NOTE_W_MM}mm; column-gap: {GAP_MM}mm; }}
  .art {{ font-family: Georgia, "Times New Roman", serif; font-size: 10.4pt; line-height: 1.48;
          color: #14282d; text-align: justify; }}
  .ap {{ display: flex; margin-bottom: 2.2mm; }}
  .ap .pn {{ flex: 0 0 6.4mm; font-family: "Segoe UI", sans-serif; font-size: 7.6pt; font-weight: 700;
             color: #17827a; padding-top: .8mm; }}
  .ap .pt {{ flex: 1 1 auto; }}
  .v {{ background: #d8f0ed; border-bottom: 1px solid #7fc9c2; padding: 0 .3mm; }}
  .notecol {{ border-left: 1px dashed #bcd4d1; padding-left: 3mm; }}
  .notecol .nh {{ font-size: 7.6pt; font-weight: 700; color: #10635d; margin-bottom: 1.6mm; }}
  .sec {{ display: flex; align-items: baseline; gap: 2mm; margin: 0 0 2.6mm; }}
  .sec h2 {{ font-size: 10.4pt; color: #10262b; font-weight: 800; letter-spacing: .2px; }}
  .sec .hint {{ font-size: 7.6pt; color: #8ba0a3; }}
  .sent {{ display: flex; gap: 2.4mm; margin-bottom: 3.2mm; }}
  .sent .no {{ flex: 0 0 5mm; font-size: 8.4pt; font-weight: 700; color: #17827a; padding-top: .4mm; }}
  .sent .tx {{ flex: 1; font-family: Georgia, "Times New Roman", serif; font-size: 10pt;
               line-height: 1.45; color: #1d3338; }}
  .sent .ref {{ font-size: 7.6pt; color: #8ba0a3; font-family: "Segoe UI", sans-serif;
                white-space: nowrap; padding-top: 1mm; }}
  .m0 {{ height: 0; position: relative; }}
  .mark {{ position: absolute; left: 0; top: 0; font-size: 6pt; color: #333; }}
  .mw {{ width: {ART_W_MM}mm; }}
"""


def title_html(d: dict, measure: bool = False) -> str:
    return (
        f'<div class="src">{esc(d["source"])}</div>'
        f'<div class="h-en">{esc(d["title_en"]).replace(chr(10), "<br>")}</div>'
        f'<div class="h-cn">{esc(d["title_cn"])}</div>'
        f'<div class="rule"></div>'
    )


def para_html(i: int, text: str) -> str:
    return f'<p class="ap"><span class="pn">{i + 1}</span><span class="pt">{rich(text)}</span></p>'


def section_html(d: dict) -> str:
    sents = d.get("sentences") or []
    if not sents:
        return ""
    out = ['<div class="sec" style="margin-top:5mm"><h2>长难句</h2>'
           '<span class="hint">先划主干，再看修饰成分</span></div>']
    for k, s in enumerate(sents, 1):
        out.append(
            f'<div class="sent"><div class="no">{k}</div>'
            f'<div class="tx">{rich(s["text"])}</div>'
            f'<div class="ref">{esc(s.get("ref", ""))}</div></div>'
        )
    return "".join(out)


# ---------------------------------------------------------------- 渲染
def find_browser() -> str:
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"):
        if os.path.exists(p):
            return p
    sys.exit("找不到 Edge / Chrome，无法打印 PDF")


def render(html_path: Path, pdf_path: Path) -> None:
    if pdf_path.exists():
        pdf_path.unlink()
    udd = Path(tempfile.gettempdir()) / "dsh-edge-pdf"
    cmd = [find_browser(), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
           f"--user-data-dir={udd}", f"--print-to-pdf={pdf_path}", html_path.as_uri()]
    subprocess.run(cmd, capture_output=True, timeout=180)
    if not pdf_path.exists():
        sys.exit("PDF 生成失败（无头浏览器没有写出文件）")


# ---------------------------------------------------------------- 量高
def measure(d: dict, workdir: Path) -> tuple:
    """返回 (title_h, [para_h...], section_h)，单位 pt"""
    parts = [title_html(d), f'<div class="m0"><span class="mark">{MARK.format(0)}</span></div>']
    for i, p in enumerate(d["paragraphs"]):
        parts.append(para_html(i, p))
        parts.append(f'<div class="m0"><span class="mark">{MARK.format(i + 1)}</span></div>')
    if d.get("sentences"):
        parts.append(section_html(d))
        parts.append('<div class="m0"><span class="mark">ZZMARKS</span></div>')
    body = (
        f'<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
        f'<style>{css()}</style></head><body>'
        f'<section class="page measure">{title_html(d)}'
        f'<div class="artwrap"><div class="art mw" style="grid-column:1 / span 2">'
        + "".join(parts[1:]) +
        f'</div></div></section></body></html>'
    )
    hp = workdir / "_measure.html"
    hp.write_text(body, encoding="utf-8")
    pdf = workdir / "_measure.pdf"
    render(hp, pdf)

    doc = fitz.open(pdf)
    page_h = doc[0].rect.height
    ys = {}

    def find(mark: str) -> float:
        """跨页找标记，返回累计高度（pt）"""
        for pno in range(doc.page_count):
            rects = doc[pno].search_for(mark)
            if rects:
                return pno * page_h + max(r.y1 for r in rects)
        sys.exit(f"量高失败：找不到标记 {mark}")

    ys[0] = find(MARK.format(0))
    for i in range(len(d["paragraphs"])):
        ys[i + 1] = find(MARK.format(i + 1))
    if d.get("sentences"):
        ys["s"] = find("ZZMARKS")

    title_h = ys[0]
    para_h = [ys[i + 1] - ys[i] for i in range(len(d["paragraphs"]))]
    sec_h = (ys["s"] - ys[len(d["paragraphs"])]) if d.get("sentences") else 0.0
    doc.close()
    return title_h, para_h, sec_h


# ---------------------------------------------------------------- 分页
def paginate(para_h, sec_h, title_h):
    """贪心填充，返回每页的段落下标列表 + 长难句放第几页"""
    top = PAD_TOP_MM * MM_PT
    budget1 = USABLE_BOTTOM_PT - title_h
    budget_n = USABLE_BOTTOM_PT - top
    pages, cur, left = [], [], budget1
    for i, h in enumerate(para_h):
        if cur and h > left + 0.5:
            pages.append(cur)
            cur, left = [], budget_n
        cur.append(i)
        left -= h
    pages.append(cur)
    sec_page = None
    if sec_h:
        if sec_h <= left + 0.5:
            sec_page = len(pages) - 1
        else:
            pages.append([])
            sec_page = len(pages) - 1
    return pages, sec_page


def build_html(d: dict, pages, sec_page, title_h) -> str:
    label = d.get("notes_label", "笔记")
    foot_left = d.get("footer", f'{d["title_en"].splitlines()[0]} · 精简打印版 · A4')
    total = len(pages)
    top = PAD_TOP_MM * MM_PT
    out = [f'<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
           f'<title>{esc(d["slug"])}</title><style>{css()}</style></head><body>']
    for pi, idxs in enumerate(pages):
        art_top = title_h if pi == 0 else top
        line_pt = USABLE_BOTTOM_PT - art_top - 14
        line_mm = int(max(line_pt, LINE_PT) // LINE_PT) * LINE_MM
        head = title_html(d) if pi == 0 else ""
        paras = "".join(para_html(i, d["paragraphs"][i]) for i in idxs)
        if pi == sec_page:
            paras += section_html(d)
        out.append(
            f'<section class="page">{head}'
            f'<div class="artwrap"><div class="art">{paras}</div>'
            f'<div class="notecol"><div class="nh">{esc(label)}</div>'
            f'<div class="lines" style="height:{line_mm}mm"></div></div></div>'
            f'<div class="pfoot"><span>{esc(foot_left)}</span><span>{pi + 1} / {total}</span></div>'
            f'</section>'
        )
    out.append("</body></html>")
    return "".join(out)


# ---------------------------------------------------------------- 验收
def check(pdf_path: Path, dpi: int, stem: Path) -> list:
    doc = fitz.open(pdf_path)
    report = []
    for i, page in enumerate(doc, 1):
        blocks = [b for b in page.get_text("dict")["blocks"] if b["type"] == 0 and b["bbox"][3] < 805]
        bottom = max((b["bbox"][3] for b in blocks), default=0)
        report.append((i, bottom))
        page.get_pixmap(dpi=dpi).save(f"{stem}-p{i}.png")
    n = doc.page_count
    doc.close()
    return report, n


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("json")
    ap.add_argument("--out", default=None, help="输出文件名（不含扩展名）")
    ap.add_argument("--dpi", type=int, default=150)
    ap.add_argument("--keep-html", action="store_true")
    a = ap.parse_args()

    src = Path(a.json).resolve()
    d = json.loads(src.read_text(encoding="utf-8"))
    for key in ("slug", "source", "title_en", "title_cn", "paragraphs"):
        if key not in d:
            sys.exit(f"JSON 缺少字段：{key}")
    slug = a.out or d["slug"]
    outdir = src.parent
    workdir = outdir / "_work"
    workdir.mkdir(exist_ok=True)

    title_h, para_h, sec_h = measure(d, workdir)
    pages, sec_page = paginate(para_h, sec_h, title_h)

    pdf = outdir / f"{slug}.pdf"
    for attempt in range(5):
        hp = (outdir if a.keep_html else workdir) / f"{slug}.html"
        hp.write_text(build_html(d, pages, sec_page, title_h), encoding="utf-8")
        render(hp, pdf)
        report, n = check(pdf, a.dpi, outdir / slug)
        over = [(i, b) for i, b in report if b > USABLE_BOTTOM_PT + 2]
        if not over:
            break
        # 溢出：把该页最后一段推到下一页
        for i, _ in over:
            if i <= len(pages) and pages[i - 1]:
                moved = pages[i - 1].pop()
                if i < len(pages):
                    pages[i].insert(0, moved)
                else:
                    pages.append([moved])
                if sec_page is not None and sec_page == i - 1:
                    sec_page = len(pages) - 1 if len(pages) > i else i
        total = len(pages)
        print(f"  · 第 {attempt + 1} 次排版溢出，已自动重排为 {total} 页")

    print(f"\n输出目录：{outdir}")
    print(f"  {slug}.pdf          共 {n} 页 A4")
    for i, b in report:
        fill = (b - PAD_TOP_MM * MM_PT) / (USABLE_BOTTOM_PT - PAD_TOP_MM * MM_PT) * 100
        flag = "⚠ 偏空" if fill < 55 else ""
        print(f"  {slug}-p{i}.png     第 {i} 页文字底部 {b:.0f}pt / {USABLE_BOTTOM_PT:.0f}pt  填充 {fill:.0f}% {flag}")
    print(f"\n右栏笔记横线：每页自动铺到页底（{LINE_MM}mm 行距）")


if __name__ == "__main__":
    main()
