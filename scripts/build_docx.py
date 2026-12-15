"""Generate a cleanly formatted Microsoft Word (.docx) Master Guide from docs/PROJECT_MASTER_REFERENCE.md."""

from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
MD_PATH = ROOT / "docs" / "PROJECT_MASTER_REFERENCE.md"
OUT_PATH = ROOT / "docs" / "Spenday_Project_Master_Guide.docx"

INK = RGBColor(0x1F, 0x23, 0x28)
MUTED = RGBColor(0x5F, 0x68, 0x73)
ACCENT = RGBColor(0x25, 0x63, 0xEB)


def set_cell_shading(cell, fill_hex: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_cell_margins(cell, top=100, bottom=100, left=140, right=140) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(table, color="D9DDE2") -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="none"/><w:right w:val="none"/><w:insideV w:val="none"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def add_page_number(run) -> None:
    fldChar1 = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w"))
    instrText = parse_xml(r'<w:instrText %s xml:space="preserve"> PAGE </w:instrText>' % nsdecls("w"))
    fldChar2 = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"))
    fldChar3 = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"))
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)
    run._r.append(fldChar3)


def add_inline_formatted(paragraph, text: str, base_color: RGBColor = INK, base_size: int = 10.5) -> None:
    """Render **bold**, `code`, and clean LaTeX math readability inline."""
    text = text.replace("$\\ge$", ">=").replace("$\\le$", "<=").replace("\\ge", ">=").replace("\\le", "<=")
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    pattern = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`)")
    parts = pattern.split(text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            r = paragraph.add_run(part[2:-2])
            r.bold = True
            r.font.name = "Segoe UI"
            r.font.size = Pt(base_size)
            r.font.color.rgb = base_color
        elif part.startswith("`") and part.endswith("`"):
            r = paragraph.add_run(part[1:-1])
            r.font.name = "Consolas"
            r.font.size = Pt(base_size - 0.5)
            r.font.color.rgb = RGBColor(0x0F, 0x3D, 0x91)
        else:
            r = paragraph.add_run(part)
            r.font.name = "Segoe UI"
            r.font.size = Pt(base_size)
            r.font.color.rgb = base_color


def add_shaded_block(doc: Document, text: str, fill: str = "F5F6F7", mono: bool = False) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    cell.width = Inches(6.5)
    set_cell_shading(cell, fill)
    set_cell_margins(cell, top=140, bottom=140, left=180, right=180)
    tcPr = cell._tc.get_or_add_tcPr()
    tcPr.append(
        parse_xml(
            f'<w:tcBorders {nsdecls("w")}>'
            f'<w:left w:val="single" w:sz="18" w:space="0" w:color="2563EB"/>'
            f'<w:top w:val="none"/><w:right w:val="none"/><w:bottom w:val="none"/>'
            f"</w:tcBorders>"
        )
    )
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.2
    r = p.add_run(text.strip())
    r.font.name = "Consolas" if mono else "Segoe UI"
    r.font.size = Pt(8.5 if mono else 10)
    r.font.color.rgb = INK
    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)


def add_markdown_table(doc: Document, lines: list[str]) -> None:
    rows_data: list[list[str]] = []
    for ln in lines:
        stripped = ln.strip().strip("|")
        cells = [c.strip() for c in stripped.split("|")]
        if all(re.match(r"^:?-+:?$", c) for c in cells):
            continue
        rows_data.append(cells)
    if not rows_data:
        return

    n_cols = max(len(r) for r in rows_data)
    tbl = doc.add_table(rows=len(rows_data), cols=n_cols)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)

    for r_idx, row_vals in enumerate(rows_data):
        tr = tbl.rows[r_idx]
        # Repeat header row across pages
        if r_idx == 0:
            tr._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
        tr._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        for c_idx in range(n_cols):
            val = row_vals[c_idx] if c_idx < len(row_vals) else ""
            cell = tbl.cell(r_idx, c_idx)
            set_cell_margins(cell, top=80, bottom=80, left=100, right=100)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15
            if r_idx == 0:
                set_cell_shading(cell, "1F2328")
                r = p.add_run(re.sub(r"\*\*|\`", "", val))
                r.bold = True
                r.font.name = "Segoe UI"
                r.font.size = Pt(9.5)
                r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            else:
                if r_idx % 2 == 0:
                    set_cell_shading(cell, "F8F9FA")
                add_inline_formatted(p, val, base_color=INK, base_size=9.2)

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(6)


def build_docx() -> Path:
    doc = Document()

    for sec in doc.sections:
        sec.top_margin = Inches(0.8)
        sec.bottom_margin = Inches(0.8)
        sec.left_margin = Inches(0.8)
        sec.right_margin = Inches(0.8)
        sec.different_first_page_header_footer = True

        hdr = sec.header.paragraphs[0]
        hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hr = hdr.add_run("Spenday — AI Personal Finance Guardian | Project & Viva Reference")
        hr.font.name = "Segoe UI"
        hr.font.size = Pt(8.5)
        hr.font.color.rgb = MUTED

        ftr = sec.footer.paragraphs[0]
        ftr.alignment = WD_ALIGN_PARAGRAPH.CENTER
        fr1 = ftr.add_run("Page ")
        fr1.font.name = "Segoe UI"
        fr1.font.size = Pt(8.5)
        fr1.font.color.rgb = MUTED
        add_page_number(ftr.add_run())

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Segoe UI"
    normal_style.font.size = Pt(10.5)
    normal_style.font.color.rgb = INK

    # ---- COVER PAGE ----
    for _ in range(3):
        doc.add_paragraph()

    kicker = doc.add_paragraph()
    kr = kicker.add_run("COMPLETE TECHNICAL HANDBOOK & VIVA GUIDE")
    kr.bold = True
    kr.font.name = "Segoe UI"
    kr.font.size = Pt(10.5)
    kr.font.color.rgb = ACCENT

    title = doc.add_paragraph()
    title.paragraph_format.space_before = Pt(6)
    title.paragraph_format.space_after = Pt(8)
    tr = title.add_run("Spenday\nAI Personal Finance Guardian")
    tr.bold = True
    tr.font.name = "Segoe UI"
    tr.font.size = Pt(28)
    tr.font.color.rgb = INK

    sub = doc.add_paragraph()
    sub.paragraph_format.space_after = Pt(20)
    sr = sub.add_run(
        "Architecture, Database Schema, ML & Anomaly Detection Internals, "
        "Local Qwen 3.5 Integration, Complete API & File Reference, "
        "and 40 Professor Viva Questions with Answers."
    )
    sr.font.name = "Segoe UI"
    sr.font.size = Pt(12)
    sr.font.color.rgb = MUTED

    add_shaded_block(
        doc,
        "Stack: Node.js 22 + Express 5 + Python 3.13 + FastAPI + scikit-learn + MongoDB Atlas + React 18 + Ollama (qwen3.5:4b)\n"
        "Live Deployment: https://expense-tracker-backend-hk6r.onrender.com/\n"
        "Verification Status: 20 / 20 Acceptance Checks Passing (scripts/verify.py)\n"
        "AI Test Suite: 15 / 15 Passing | Categorizer Accuracy: 99.22% | Feedback FP Reduction: 29.63%",
        fill="F5F6F7",
        mono=False,
    )

    doc.add_page_break()

    # ---- QUICK PLAIN-ENGLISH SUMMARY ----
    h_intro = doc.add_heading("Quick Plain-English Summary (Start Here)", level=1)
    h_intro.runs[0].font.color.rgb = INK
    intro_points = [
        "**What this project is:** Spenday is a smart personal finance web app that tracks your expenses, automatically categorizes them, flags unusual or suspicious spending, forecasts next month's costs, scores your financial health from 0 to 100, checks whether you can afford a purchase, and answers your money questions using a local AI model (Qwen 3.5 4B via Ollama).",
        "**How it works under the hood:** The React web interface talks to an Express (Node.js) server. Existing features (expenses, login, wallet budget) stay untouched in Express, while all AI features are proxied to a Python FastAPI engine using scikit-learn, SciPy, and Statsmodels, backed by MongoDB Atlas.",
        "**Why it is safe and honest:** The anomaly detector learns ONLY from normal spending (never from fake attacks). Synthetic attacks live only in the Simulation Lab, are tagged `is_synthetic=1`, and never affect real totals. Every number spoken by Qwen 3.5 is checked against real Python calculations so the AI cannot invent fake amounts.",
    ]
    for pt in intro_points:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(5)
        add_inline_formatted(p, pt)

    # ---- PARSE MARKDOWN BODY ----
    md_lines = MD_PATH.read_text(encoding="utf-8").splitlines()
    i = 0
    # Skip top markdown title & TOC block up to first '## 1.'
    while i < len(md_lines) and not md_lines[i].startswith("## 1."):
        i += 1

    while i < len(md_lines):
        line = md_lines[i]
        stripped = line.strip()

        if stripped == "---":
            i += 1
            continue

        if stripped.startswith("## "):
            text = stripped[3:].strip()
            h = doc.add_heading(text, level=1)
            h.paragraph_format.space_before = Pt(14)
            h.paragraph_format.space_after = Pt(6)
            for r in h.runs:
                r.font.name = "Segoe UI"
                r.font.size = Pt(16)
                r.font.bold = True
                r.font.color.rgb = INK
            i += 1
            continue

        if stripped.startswith("### "):
            text = stripped[4:].strip()
            h = doc.add_heading(text, level=2)
            h.paragraph_format.space_before = Pt(10)
            h.paragraph_format.space_after = Pt(4)
            for r in h.runs:
                r.font.name = "Segoe UI"
                r.font.size = Pt(12.5)
                r.font.bold = True
                r.font.color.rgb = ACCENT
            i += 1
            continue

        # Code block
        if stripped.startswith("```"):
            i += 1
            code_lines = []
            while i < len(md_lines) and not md_lines[i].strip().startswith("```"):
                code_lines.append(md_lines[i])
                i += 1
            i += 1
            add_shaded_block(doc, "\n".join(code_lines), fill="F1F3F5", mono=True)
            continue

        # Markdown table
        if stripped.startswith("|") and "|" in stripped[1:]:
            tbl_lines = []
            while i < len(md_lines) and md_lines[i].strip().startswith("|"):
                tbl_lines.append(md_lines[i])
                i += 1
            add_markdown_table(doc, tbl_lines)
            continue

        # Display math $$...$$
        if stripped.startswith("$$") and stripped.endswith("$$"):
            math_txt = stripped.strip("$").replace("\\Big", "").replace("\\cdot", "×").replace("\\max", "max").replace("\\min", "min").replace("\\exp", "exp").replace("\\text{", "").replace("}", "").replace("\\_", "_").replace("\\;", " ")
            add_shaded_block(doc, math_txt, fill="EFF6FF", mono=False)
            i += 1
            continue

        # Numbered Viva Q&A or numbered list
        m_num = re.match(r"^(\d+)\.\s+(.*)$", stripped)
        if m_num:
            q_num, q_text = m_num.group(1), m_num.group(2)
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(2)
            add_inline_formatted(p, f"{q_num}. {q_text}", base_color=INK, base_size=10.5)
            # Check if next line is indented answer (two trailing spaces on question)
            if i + 1 < len(md_lines) and md_lines[i + 1].startswith("   "):
                i += 1
                ans = md_lines[i].strip()
                pa = doc.add_paragraph()
                pa.paragraph_format.left_indent = Inches(0.25)
                pa.paragraph_format.space_before = Pt(0)
                pa.paragraph_format.space_after = Pt(6)
                add_inline_formatted(pa, ans, base_color=MUTED, base_size=10.0)
            i += 1
            continue

        # Bullet list
        if stripped.startswith("- ") or stripped.startswith("* "):
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(3)
            add_inline_formatted(p, stripped[2:].strip())
            i += 1
            continue

        # Empty line
        if not stripped:
            i += 1
            continue

        # Regular paragraph
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(5)
        add_inline_formatted(p, stripped)
        i += 1

    # ---- APPEND EVALUATION CHARTS ----
    charts = [
        (ROOT / "results" / "ablation_f1.png", "Figure 1: Anomaly Detection Ablation F1 Comparison (Held-Out Test Split)"),
        (ROOT / "results" / "per_type_recall.png", "Figure 2: Detection Recall per Synthetic Attack Type (I1-I9)"),
    ]
    existing_charts = [(c, cap) for c, cap in charts if c.exists()]
    if existing_charts:
        h_fig = doc.add_heading("Visual Benchmark Charts", level=1)
        h_fig.runs[0].font.color.rgb = INK
        for img_path, caption in existing_charts:
            p_img = doc.add_paragraph()
            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_img.add_run().add_picture(str(img_path), width=Inches(5.8))
            p_cap = doc.add_paragraph()
            p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cr = p_cap.add_run(caption)
            cr.italic = True
            cr.font.size = Pt(9.5)
            cr.font.color.rgb = MUTED

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_PATH))
    print(f"Generated {OUT_PATH} ({OUT_PATH.stat().st_size} bytes)")
    return OUT_PATH


if __name__ == "__main__":
    build_docx()
