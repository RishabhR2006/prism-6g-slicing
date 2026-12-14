# -*- coding: utf-8 -*-
"""Renders the study guide to a Word document."""
import re
import os
import sys
from docx import Document
from docx.shared import Pt, Inches, RGBColor as C
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from guide_part1 import PART1
from guide_part2a import PART2A
from guide_part2b import PART2B
from guide_part3 import PART3

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PRISM_Complete_Study_Guide.docx")
INK = C(0x1B, 0x2A, 0x33)
TEAL = C(0x00, 0x7A, 0x6E)
GREY = C(0x5B, 0x6B, 0x73)
BLOCKS = PART1 + PART2A + PART2B + PART3

doc = Document()
st = doc.styles["Normal"]
st.font.name = "Calibri"
st.font.size = Pt(11)
st.paragraph_format.space_after = Pt(6)
st.paragraph_format.line_spacing = 1.12
for s in doc.sections:
    s.left_margin = s.right_margin = Inches(0.9)
    s.top_margin = s.bottom_margin = Inches(0.8)


def shade(cell, hexcolor):
    el = OxmlElement("w:shd")
    el.set(qn("w:val"), "clear")
    el.set(qn("w:fill"), hexcolor)
    cell._tc.get_or_add_tcPr().append(el)


def rich(p, text, size=11, color=None, bold=False, italic=False):
    """Writes text, honouring **bold** markers."""
    for i, chunk in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
        if not chunk:
            continue
        r = p.add_run(chunk)
        r.font.size = Pt(size)
        r.font.bold = bold or (i % 2 == 1)
        r.font.italic = italic
        if color:
            r.font.color.rgb = color
    return p


def para(text, size=11, color=None, bold=False, italic=False, space=6, style=None, indent=0.0):
    p = doc.add_paragraph(style=style)
    p.paragraph_format.space_after = Pt(space)
    if indent:
        p.paragraph_format.left_indent = Inches(indent)
    return rich(p, text, size, color, bold, italic)


def heading(text, level):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(18 if level == 1 else 14 if level == 2 else 10)
    p.paragraph_format.space_after = Pt(6)
    p.style = doc.styles["Heading %d" % level]
    for r in p.runs:
        r.font.color.rgb = INK
    r = p.add_run(text)
    r.font.name = "Cambria"
    r.font.bold = True
    r.font.size = Pt(20 if level == 1 else 15 if level == 2 else 12.5)
    r.font.color.rgb = INK if level > 1 else TEAL
    return p


def callout(text, fill, label=None):
    t = doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.LEFT
    cell = t.cell(0, 0)
    shade(cell, fill)
    cell.width = Inches(6.7)
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(4)
    if label:
        r = p.add_run(label + "  ")
        r.font.bold = True
        r.font.size = Pt(10.5)
        r.font.color.rgb = TEAL
    rich(p, text, size=10.5)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def table_block(rows):
    head, body = rows[0], rows[1:]
    t = doc.add_table(rows=len(rows), cols=len(head))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.LEFT
    widths = [Inches(6.7 * w / sum(_col_w(head))) for w in _col_w(head)]
    for i, row in enumerate(rows):
        for j, cell_text in enumerate(row):
            cell = t.cell(i, j)
            cell.width = widths[j]
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.space_before = Pt(2)
            rich(p, cell_text, size=9.5, bold=(i == 0), color=C(0xFF, 0xFF, 0xFF) if i == 0 else None)
            shade(cell, "1B2A33" if i == 0 else ("FFFFFF" if i % 2 else "F1F5F7"))
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def _col_w(head):
    """Rough column weights: first column wider, others even."""
    n = len(head)
    if n == 2:
        return [2.0, 4.0]
    if n == 3:
        return [1.6, 1.8, 3.0]
    if n == 4:
        return [1.5, 1.5, 1.8, 1.6]
    return [1.2] + [1.0] * (n - 1)


# ── cover ───────────────────────────────────────────────────────────
for _ in range(4):
    doc.add_paragraph()
para("PRISM", size=40, color=TEAL, bold=True, space=0)
para("AI-Driven Dynamic Network Slicing in 6G", size=22, color=INK, bold=True, space=14)
para("A complete study guide: every concept behind the project, first in plain English and then "
     "technically — networking, 3GPP, SLAs, machine learning, simulation, what this project itself "
     "does, and why it is being done at all.", size=12, color=GREY, space=24)
para("Samsung Research × Amrita University Bangalore", size=11, color=GREY, space=2)
para("Companion to the PRISM v1 results (30 ns-3 runs), the v1.1 eight-seed test (32 runs) and the v2 multi-cell package", size=11,
     color=GREY, space=2)
para("Written 29 September 2026 · Part 3 added 4 October 2026 · v1.1 results added 14 December 2026", size=11, color=GREY)
doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

# ── contents ────────────────────────────────────────────────────────
heading("Contents", 1)
for kind, text in [(b[0], b[1]) for b in BLOCKS if b[0] in ("h1", "h2")]:
    if kind == "h1":
        para(text, size=11.5, bold=True, space=3)
    else:
        para(text, size=10.5, color=GREY, space=1, indent=0.22)
doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

# ── body ────────────────────────────────────────────────────────────
for block in BLOCKS:
    kind = block[0]
    if kind == "h1":
        if doc.paragraphs[-1].text.strip():
            doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        heading(block[1], 1)
    elif kind == "h2":
        heading(block[1], 2)
    elif kind == "h3":
        heading(block[1], 3)
    elif kind == "p":
        para(block[1])
    elif kind == "bullets":
        for item in block[1]:
            para(item, style="List Bullet", space=4, size=10.5)
    elif kind == "numbers":
        for item in block[1]:
            para(item, style="List Number", space=4, size=10.5)
    elif kind == "table":
        table_block(block[1])
    elif kind == "note":
        callout(block[1], "EAF4F2", "NOTE")
    elif kind == "key":
        callout(block[1], "FDF3DC", "KEY POINT")
    elif kind == "code":
        p = para(block[1], size=9.5, space=8)
        for r in p.runs:
            r.font.name = "Consolas"

doc.save(OUT)
print("saved", OUT)
print("blocks:", len(BLOCKS), "| paragraphs:", len(doc.paragraphs), "| tables:", len(doc.tables))
