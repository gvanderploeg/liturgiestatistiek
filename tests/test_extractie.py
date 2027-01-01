"""Woorden uit een PDF zonder spatietekens, zoals sommige liturgieen aangeleverd worden."""

from pathlib import Path

import pdfplumber
import pytest

from liturgiestatistiek.extractie import woorden_van

PDFS = sorted((Path(__file__).resolve().parents[1] / "archief").glob("*.pdf"))


@pytest.mark.skipif(not PDFS, reason="geen PDF's in archief/")
def test_woorden_zonder_spatietekens():
    with pdfplumber.open(PDFS[-1]) as pdf:
        page = pdf.pages[0]
        echt = [w["text"] for w in woorden_van(page)]
        zonder_spaties = page.filter(lambda o: not (o.get("object_type") == "char" and o.get("text") == " "))
        assert [w["text"] for w in woorden_van(zonder_spaties)] == echt
        assert [w["text"] for w in zonder_spaties.extract_words()] != echt, "met de vaste standaardafstand plakken de woorden aan elkaar"
