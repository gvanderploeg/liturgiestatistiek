"""Voorstellen om hetzelfde lied in verschillende bundels samen te voegen."""

from collections import Counter
from pathlib import Path

import yaml

from liturgiestatistiek.catalogus import Catalogus
from liturgiestatistiek.modellen import Lied, Referentie
from liturgiestatistiek.samenvoegen import SOORT_KERKLIEDWIKI, SOORT_TITEL, laad_voorstellen, schrijf_voorstellen, stel_voor, ververs

BUNDELS = [
    {"code": "opw", "naam": "Opwekking", "afkorting": "Opw", "aliassen": ["opw"]},
    {"code": "sela", "naam": "Sela", "aliassen": ["sela"]},
    {"code": "hh", "naam": "Hemelhoog", "afkorting": "HH", "aliassen": ["hh"]},
    {"code": "nlb", "naam": "Liedboek 2013", "afkorting": "NLB", "aliassen": ["nlb"]},
]


def _catalogus(tmp_path: Path) -> Catalogus:
    data = tmp_path / "data"
    (data / "catalogus").mkdir(parents=True)
    (data / "bundels.yaml").write_text(yaml.safe_dump(BUNDELS), encoding="utf-8")
    catalogus = Catalogus.laad(data)
    for lied in [
        Lied(id="hh-420", titel="Heer, wijs mij uw weg", referenties=[Referentie("hh", "420")], kerkliedwiki="Heer, wijs mij uw weg", herkomst="kerkliedwiki"),
        Lied(id="opw-687", titel="Heer, wijs mij uw weg", referenties=[Referentie("opw", "687")], kerkliedwiki="Heer, wijs mij uw weg"),
        Lied(id="nlb-1", titel="Psalm 1", referenties=[Referentie("nlb", "1")], kerkliedwiki="Gezegend hij"),
        Lied(id="sela-psalm-1", titel="Psalm 1", artiest="Sela"),
        Lied(id="sela-ik-zal-er-zijn", titel="Ik zal er zijn", artiest="Sela"),
        Lied(id="hh-460", titel="Ik zal er zijn", referenties=[Referentie("hh", "460")], herkomst="kerkliedwiki"),
        Lied(id="sela-votum", titel="Votum en groet", artiest="Sela", kerkliedwiki="Votum en groet (Sela)"),
        Lied(id="hh-495", titel="Votum en groet", referenties=[Referentie("hh", "495")], kerkliedwiki="Votum en groet (Sela)"),
    ]:
        catalogus.voeg_lied_toe(lied)
    return catalogus


def test_stel_voor(tmp_path):
    catalogus = _catalogus(tmp_path)
    tellingen = Counter({"opw-687": 11, "sela-ik-zal-er-zijn": 3, "sela-votum": 17, "hh-495": 1})
    voorstellen = {(v.soort, v.sleutel): v for v in stel_voor(catalogus, tellingen)}

    wijs = voorstellen[(SOORT_KERKLIEDWIKI, "Heer, wijs mij uw weg")]
    assert wijs.doel == "opw-687" and list(wijs.liederen) == ["opw-687", "hh-420"], "het doel komt uit de bovenste bundel"
    assert wijs.accepteer and wijs.liederen["opw-687"] == "Heer, wijs mij uw weg (Opw 687; 11x gezongen)"

    votum = voorstellen[(SOORT_KERKLIEDWIKI, "Votum en groet (Sela)")]
    assert votum.doel == "sela-votum", "Sela staat boven Hemelhoog"
    assert (SOORT_TITEL, "Votum en groet") not in voorstellen, "een lied met kerkliedwiki-pagina krijgt geen titel-voorstel"

    zijn = voorstellen[(SOORT_TITEL, "Ik zal er zijn")]
    assert zijn.doel == "sela-ik-zal-er-zijn" and set(zijn.liederen) == {"sela-ik-zal-er-zijn", "hh-460"} and not zijn.accepteer
    assert not any(v.sleutel == "Psalm 1" for v in voorstellen.values()), "een algemene titel als 'Psalm 1' is geen aanwijzing"
    assert list(voorstellen)[0] == (SOORT_KERKLIEDWIKI, "Votum en groet (Sela)"), "groepen met meer gezongen liederen staan bovenaan"


def test_besluiten_blijven_bewaard(tmp_path):
    catalogus = _catalogus(tmp_path)
    pad = tmp_path / "werk" / "samenvoegen.yaml"
    schrijf_voorstellen(pad, stel_voor(catalogus, Counter()))
    bestaand = laad_voorstellen(pad)
    for v in bestaand:
        if v.sleutel == "Ik zal er zijn":
            v.negeer = True
        if v.sleutel == "Heer, wijs mij uw weg":
            v.accepteer, v.doel = False, "hh-420"
    schrijf_voorstellen(pad, bestaand)

    opnieuw = {v.sleutel: v for v in ververs(laad_voorstellen(pad), stel_voor(catalogus, Counter()), catalogus)}
    assert opnieuw["Ik zal er zijn"].negeer
    assert opnieuw["Heer, wijs mij uw weg"].doel == "hh-420" and not opnieuw["Heer, wijs mij uw weg"].accepteer

    catalogus.voeg_lied_toe(Lied(id="opw-770", titel="Ik zal er zijn", referenties=[Referentie("opw", "770")]))
    met_nieuw_lied = {v.sleutel: v for v in ververs(laad_voorstellen(pad), stel_voor(catalogus, Counter()), catalogus)}
    assert not met_nieuw_lied["Ik zal er zijn"].negeer and "opw-770" in met_nieuw_lied["Ik zal er zijn"].liederen, "een genegeerde groep met een nieuw lied komt terug"
