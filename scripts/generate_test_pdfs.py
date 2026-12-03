"""Convert the synthetic resume fixtures into uploadable PDF files using fpdf2."""
import json
from pathlib import Path

from fpdf import FPDF

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "test_pdfs"
FONT_CANDIDATES = [
    Path("C:/Windows/Fonts/arial.ttf"),
    Path("C:/Windows/Fonts/DejaVuSans.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
]


def main() -> None:
    font_path = next((path for path in FONT_CANDIDATES if path.exists()), None)
    if font_path is None:
        raise RuntimeError("A Unicode TrueType font is required; update FONT_CANDIDATES for this machine.")
    OUTPUT_DIR.mkdir(exist_ok=True)
    fixtures = json.loads((ROOT / "test_data.json").read_text(encoding="utf-8"))
    for fixture in fixtures:
        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()
        pdf.add_font("Resume", fname=str(font_path))
        pdf.set_font("Resume", size=10)
        for line in fixture["resume_text"].splitlines():
            pdf.multi_cell(0, 5, line or " ", new_x="LMARGIN", new_y="NEXT")
        pdf.output(OUTPUT_DIR / f"{fixture['id']}.pdf")
    print(f"Generated {len(fixtures)} PDFs in {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
