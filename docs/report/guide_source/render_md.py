# -*- coding: utf-8 -*-
"""Renders the same study-guide blocks to Markdown (PRISM_Field_Guide.md)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from guide_part1 import PART1
from guide_part2a import PART2A
from guide_part2b import PART2B
from guide_part3 import PART3

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PRISM_Field_Guide.md")
BLOCKS = PART1 + PART2A + PART2B + PART3


def cell(t):
    return t.replace("|", "\\|").replace("\n", " ")


out = ["# PRISM Field Guide: everything behind AI-driven network slicing in 6G", "",
       "*Plain English first, then the engineering. Written 29 September 2026, Part 3 added 4 October "
       "2026, v1.1 results added 14 December 2026. The same text is in `PRISM_Complete_Study_Guide.docx` "
       "and `.html`.*", "", "## Contents", ""]
for b in BLOCKS:
    if b[0] == "h1":
        out.append(f"- **{b[1]}**")
    elif b[0] == "h2":
        out.append(f"  - {b[1]}")
out.append("")
for b in BLOCKS:
    k = b[0]
    if k == "h1":
        out += [f"# {b[1]}", ""]
    elif k == "h2":
        out += [f"## {b[1]}", ""]
    elif k == "h3":
        out += [f"### {b[1]}", ""]
    elif k == "p":
        out += [b[1], ""]
    elif k == "bullets":
        out += [f"- {i}" for i in b[1]] + [""]
    elif k == "numbers":
        out += [f"{n}. {i}" for n, i in enumerate(b[1], 1)] + [""]
    elif k == "table":
        rows = b[1]
        out.append("| " + " | ".join(cell(c) for c in rows[0]) + " |")
        out.append("|" + "---|" * len(rows[0]))
        out += ["| " + " | ".join(cell(c) for c in r) + " |" for r in rows[1:]]
        out.append("")
    elif k == "note":
        out += [f"> **Note.** {b[1]}", ""]
    elif k == "key":
        out += [f"> **Key point.** {b[1]}", ""]
    elif k == "code":
        out += ["```", b[1], "```", ""]
open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(out).rstrip() + "\n")
print("saved", OUT)
