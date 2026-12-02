"""PowerPoint's PDFs leave Calibri's ligatures out of /ToUnicode ("Func6onal", "ini@al",
"dri\\x81"); daemon/slides/ligatures.py adds them back by matching glyph outlines."""
import shutil
from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter

from daemon.slides import ligatures

FIXTURE = Path(__file__).parent / "fixtures" / "powerpoint-ligatures.pdf"  # one slide, as PowerPoint for Mac printed it
CALIBRI = ligatures.FONT_DIRS[0] / "Calibri.ttf"


def test_mapped_codes_reads_single_entries_and_ranges():
    cmap = "2 beginbfchar\n<21> <0041>\n<2A> <0042>\nendbfchar\n1 beginbfrange\n<30> <32> <0030>\nendbfrange\n"
    assert ligatures._mapped_codes(cmap) == {0x21, 0x2A, 0x30, 0x31, 0x32}


def test_new_entries_go_inside_the_cmap():
    out = ligatures._with_entries("begincmap\n1 beginbfchar\n<21> <0041>\nendbfchar\nendcmap\nend", {0x36: "ti"})
    assert "1 beginbfchar\n<36> <00740069>\nendbfchar\nendcmap" in out


def test_a_pdf_without_the_bug_is_left_untouched(tmp_path):
    pdf = tmp_path / "blank.pdf"
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    with open(pdf, "wb") as f:
        writer.write(f)
    before = pdf.read_bytes()
    assert ligatures.repair(pdf) == 0
    assert pdf.read_bytes() == before


@pytest.mark.skipif(not CALIBRI.exists(), reason="needs PowerPoint's Calibri (the trainer's Mac)")
def test_powerpoint_ligatures_copy_as_the_letters_they_draw(tmp_path):
    pdf = tmp_path / "slide.pdf"
    shutil.copy(FIXTURE, pdf)
    assert "Func6onal" in PdfReader(str(pdf)).pages[0].extract_text()
    assert ligatures.repair(pdf) > 0
    text = PdfReader(str(pdf)).pages[0].extract_text()
    assert "Functional requirements" in text
    assert "Update the initial [JIRA] ticket" in text
    assert "might drift & derail" in text
    assert ligatures.repair(pdf) == 0  # nothing left to add: a second pass changes nothing
