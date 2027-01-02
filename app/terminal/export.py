"""/export and /copy: the last answer as a PDF report, the whole session as Markdown."""
from __future__ import annotations

import re
import time
from pathlib import Path

from .core import UNCITED, sources_md

NOT_ADVICE = "Research from Edge Analyst's tests and free data, for paper trading. Not financial advice."
FONTS = Path("/System/Library/Fonts/Supplemental")


def answer_md(turn: dict) -> str:
    warn = f"\n\nFigures not found in the sources: {', '.join(turn['unsourced'])}." if turn.get("unsourced") else ""
    warn = ("\n\n" + UNCITED if turn.get("uncited") else "") + warn
    warn += "\n\n" + turn["events"] if turn.get("events") else ""
    return (turn["text"] + warn + ("\n\n" + sources_md(turn["sources"]).replace("\n", "  \n") if turn["sources"] else "")).strip()


def session_md(session) -> str:
    out = [f"# Edge Analyst session {session.id}", NOT_ADVICE]
    for t in session.turns:
        when = time.strftime("%d %b %Y %H:%M", time.localtime(t["at"]))
        out += [f"## {t['q']}", f"*{when} · {t['model']}{' · plan' if t['mode'] == 'plan' else ''}*", answer_md(t)]
    return "\n\n".join(out) + "\n"


def write_pdf(turn: dict, path: Path) -> None:
    from fpdf import FPDF
    pdf = FPDF(format="A4")
    pdf.set_margins(20, 18, 20)
    pdf.set_auto_page_break(True, 18)
    for style, name in (("", "Arial"), ("B", "Arial Bold"), ("I", "Arial Italic"), ("BI", "Arial Bold Italic")):
        pdf.add_font("body", style, str(FONTS / f"{name}.ttf"))
    pdf.add_page()

    def para(text, size=10.5, style="", color=(30, 34, 33), gap=2.5, indent=0.0):
        pdf.set_font("body", style, size)
        pdf.set_text_color(*color)
        pdf.set_x(pdf.l_margin + indent)
        pdf.multi_cell(0, size * 0.5, text, markdown=True, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(gap)

    grey = (105, 115, 112)
    para("Edge Analyst research desk", 9, "B", (11, 138, 102), 1)
    para(turn["q"].replace("**", ""), 16, "B", gap=1)
    para(f"{time.strftime('%d %B %Y, %H:%M', time.localtime(turn['at']))} · {turn['model']}", 9, "", grey, 4)
    lines = turn["text"].splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i].rstrip()
        if ln.lstrip().startswith("|"):
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                cells = [c.strip().replace("**", "") for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            n = max(len(r) for r in rows)
            pdf.set_font("body", "", 9)
            pdf.set_text_color(30, 34, 33)
            with pdf.table(line_height=5, borders_layout="HORIZONTAL_LINES", text_align="LEFT") as table:
                for r in rows:
                    table.row(r + [""] * (n - len(r)))
            pdf.ln(3)
            continue
        h = re.match(r"^(#{1,6})\s+(.*)", ln)
        b = re.match(r"^(\s*)([-*•]|\d+[.)])\s+(.*)", ln)
        if h:
            para(h.group(2).replace("**", ""), 12.5, "B", gap=1.5)
        elif b:
            mark = "•" if b.group(2) in "-*•" else b.group(2)
            para(f"{mark} {b.group(3)}", gap=1, indent=3 + min(len(b.group(1)), 6))
        elif ln.strip():
            para(ln)
        i += 1
    if turn.get("uncited"):
        para(UNCITED, 9.5, "B", (156, 106, 15))
    if turn.get("unsourced"):
        para("Figures not found in the sources: " + ", ".join(turn["unsourced"]) + ".", 9.5, "B", (156, 106, 15))
    if turn.get("events"):
        para(turn["events"], 9.5, "B")
    if turn["sources"]:
        pdf.ln(2)
        para("Sources", 11, "B", gap=1)
        for s in turn["sources"]:
            para(f"[{s['n']}] {s['text']}", 8.5, "", grey, 0.5)
    pdf.ln(3)
    para(NOT_ADVICE, 8.5, "I", grey)
    pdf.output(str(path))


def free_path(path: Path) -> Path:
    """Never overwrite: name.pdf, name-2.pdf, ..."""
    n, p = 2, path
    while p.exists():
        p = path.with_name(f"{path.stem}-{n}{path.suffix}")
        n += 1
    return p


def save(session, kind: str, where: str | None = None) -> Path:
    path = Path(where).expanduser() if where else Path.home() / "Downloads" / f"edge-{session.id}.{kind}"
    if path.suffix.lower() != f".{kind}":
        path = path.with_name(path.name + f".{kind}")
    path = free_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if kind == "pdf":
        write_pdf(session.turns[-1], path)
    else:
        path.write_text(session_md(session))
    return path
