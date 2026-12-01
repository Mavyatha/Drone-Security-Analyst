"""Generate a clean PDF version of docs/final_report.md using fpdf2."""

from __future__ import annotations

import re
from pathlib import Path

from fpdf import FPDF

ROOT_DIR = Path(__file__).resolve().parent.parent
MD_PATH = ROOT_DIR / "docs" / "final_report.md"
PDF_PATH = ROOT_DIR / "docs" / "Drone_Security_Analyst_Agent_Report.pdf"


def _latin_safe(text: str) -> str:
    replacements = {
        "—": "-",
        "–": "-",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "•": "-",
        "→": "->",
        "🛡️": "[Shield]",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    return text.encode("latin-1", errors="replace").decode("latin-1")


class ReportPDF(FPDF):
    def header(self) -> None:
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(100, 110, 125)
        self.cell(0, 8, "FlytBase AI Engineer Assignment | Drone Security Analyst Agent", align="R")
        self.ln(8)

    def footer(self) -> None:
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(120, 120, 120)
        self.cell(0, 10, f"Page {self.page_no()}", align="C")


def build_pdf() -> Path:
    lines = MD_PATH.read_text(encoding="utf-8").splitlines()
    pdf = ReportPDF()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    for raw_line in lines:
        line = _latin_safe(raw_line.strip())
        if not line:
            pdf.ln(3)
            continue
        if line == "---":
            y = pdf.get_y()
            pdf.set_draw_color(200, 205, 215)
            pdf.line(10, y, 200, y)
            pdf.ln(4)
            continue

        clean_md = re.sub(r"\*\*(.*?)\*\*", r"\1", line)
        clean_md = clean_md.replace("`", "")

        if clean_md.startswith("# "):
            pdf.set_x(pdf.l_margin)
            pdf.set_font("Helvetica", "B", 18)
            pdf.set_text_color(15, 35, 65)
            pdf.multi_cell(pdf.epw, 9, clean_md[2:])
            pdf.ln(3)
        elif clean_md.startswith("## "):
            pdf.ln(2)
            pdf.set_x(pdf.l_margin)
            pdf.set_font("Helvetica", "B", 13)
            pdf.set_text_color(20, 85, 110)
            pdf.multi_cell(pdf.epw, 7, clean_md[3:])
            pdf.ln(1)
        elif clean_md.startswith("### "):
            pdf.set_x(pdf.l_margin)
            pdf.set_font("Helvetica", "B", 11)
            pdf.set_text_color(40, 50, 65)
            pdf.multi_cell(pdf.epw, 6, clean_md[4:])
        elif clean_md.startswith("- "):
            pdf.set_font("Helvetica", "", 10)
            pdf.set_text_color(35, 35, 35)
            pdf.set_x(14)
            pdf.multi_cell(pdf.w - pdf.r_margin - 14, 5.5, f"- {clean_md[2:]}")
        elif re.match(r"^\d+\.\s+", clean_md):
            pdf.set_font("Helvetica", "", 10)
            pdf.set_text_color(35, 35, 35)
            pdf.set_x(14)
            pdf.multi_cell(pdf.w - pdf.r_margin - 14, 5.5, clean_md)
        else:
            pdf.set_x(pdf.l_margin)
            pdf.set_font("Helvetica", "", 10)
            pdf.set_text_color(35, 35, 35)
            pdf.multi_cell(pdf.epw, 5.5, clean_md)

    pdf.output(str(PDF_PATH))
    return PDF_PATH


if __name__ == "__main__":
    out = build_pdf()
    print(f"Generated PDF report at: {out}")
