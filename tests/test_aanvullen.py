"""Aanvullen van de catalogus uit import/kerkliedwiki, en de regel dat een ongezongen
importlied niet automatisch op titel wordt herkend."""

from pathlib import Path

import yaml

from liturgiestatistiek.aanvullen import vul_aan
from liturgiestatistiek.catalogus import Catalogus
from liturgiestatistiek.kerkliedwiki import Regel, _schrijf
from liturgiestatistiek.koppeling import Zoekindex, koppel
from liturgiestatistiek.modellen import Lied, Referentie, WachtrijItem
from liturgiestatistiek.ontleding import ontleed
from liturgiestatistiek.opslag import Aliassen, lees_yaml
from liturgiestatistiek.tekst import normaliseer
from liturgiestatistiek.verwerking import Verslag, _besluit_lied, _herbeoordeel

BUNDELS = [
    {"code": "sela", "naam": "Sela", "aliassen": ["sela"]},
    {"code": "nlb", "naam": "Liedboek 2013", "afkorting": "NLB", "aliassen": ["nlb", "liedboek 2013"]},
    {"code": "dnp", "naam": "De Nieuwe Psalmberijming", "afkorting": "DNP", "aliassen": ["dnp"], "psalmen": True},
    {"code": "pvn", "naam": "Psalmen voor Nu", "afkorting": "PvN", "aliassen": ["pvn"], "psalmen": True},
]


def _project(tmp_path: Path, liederen: list[Lied]) -> tuple[Catalogus, Path]:
    data = tmp_path / "data"
    (data / "catalogus").mkdir(parents=True)
    (data / "bundels.yaml").write_text(yaml.safe_dump(BUNDELS, allow_unicode=True), encoding="utf-8")
    catalogus = Catalogus.laad(data)
    for lied in liederen:
        catalogus.voeg_lied_toe(lied)
    importmap = tmp_path / "import"
    _schrijf(importmap / "nlb.yaml", "test", [
        Regel("23", "Ik wil van God als van mijn Herder spreken", "Ik wil van God als van mijn Herder spreken", "Psalmen"),
        Regel("152", "Zon van gerechtigheid / Licht in het duister", "Zon van gerechtigheid", "Morgen"),
        Regel("416", "Ga met God en Hij zal met je zijn", "Ga met God en Hij zal met je zijn", "Zegen"),
        Regel("700", "Een nieuw lied", None, ""),
    ])
    _schrijf(importmap / "sela.yaml", "test", [Regel("", "Ik zal er zijn", None), Regel("", "Nieuw van Sela", None)])
    return catalogus, importmap


def test_vul_aan(tmp_path):
    catalogus, importmap = _project(tmp_path, [
        Lied(id="nlb-23", titel="De Heer is mijn herder", referenties=[Referentie("nlb", "23")]),
        Lied(id="nlb-152", titel="Liedboek 2013 152", referenties=[Referentie("nlb", "152")]),
        Lied(id="nlb-416", titel="Ga met God", referenties=[Referentie("nlb", "416")]),
        Lied(id="sela-ik-zal-er-zijn", titel="Ik zal er zijn", artiest="Sela"),
    ])
    verslag = vul_aan(catalogus, importmap)
    lied = catalogus.liederen

    assert lied["nlb-152"].titel == "Zon van gerechtigheid", "een plaatshouder-titel krijgt de titel uit de bron"
    assert lied["nlb-152"].aliassen == ["Licht in het duister"]
    assert lied["nlb-152"].kerkliedwiki == "Zon van gerechtigheid"

    assert lied["nlb-416"].titel == "Ga met God", "een eigen titel blijft staan"
    assert lied["nlb-416"].aliassen == ["Ga met God en Hij zal met je zijn"]
    assert lied["nlb-416"].rubriek == "Zegen" and lied["nlb-416"].herkomst is None

    assert lied["nlb-23"].titel == "De Heer is mijn herder" and lied["nlb-23"].kerkliedwiki is None, "bij een sterk afwijkende titel verandert er niets"
    assert len(verslag.afwijkend) == 1 and "nlb 23" in verslag.afwijkend[0]

    assert lied["nlb-700"].herkomst == "kerkliedwiki" and lied["nlb-700"].kerkliedwiki is None
    assert lied["sela-nieuw-van-sela"].artiest == "Sela" and lied["sela-nieuw-van-sela"].herkomst == "sela.nl"
    assert "sela-ik-zal-er-zijn-2" not in lied
    assert lied["dnp-35"].titel == "Psalm 35" and lied["pvn-150"].referenties == [Referentie("pvn", "150")]
    assert verslag.toegevoegd == {"nlb": 1, "sela": 1, "dnp": 150, "pvn": 150}

    tweede = vul_aan(catalogus, importmap)
    assert not tweede.toegevoegd and not tweede.bijgewerkt, "een tweede keer aanvullen verandert niets"


def test_ongezongen_importlied_niet_automatisch_op_titel(tmp_path):
    catalogus, importmap = _project(tmp_path, [])
    vul_aan(catalogus, importmap)
    regel = "Zon van gerechtigheid"

    ongezongen = koppel(regel, ontleed(regel, catalogus), catalogus, Aliassen(), Zoekindex(catalogus, set()))
    assert ongezongen.lied is None and ongezongen.kandidaten[0].lied == "nlb-152"
    assert "nooit gezongen" in ongezongen.reden

    gezongen = koppel(regel, ontleed(regel, catalogus), catalogus, Aliassen(), Zoekindex(catalogus, {"nlb-152"}))
    assert gezongen.lied == "nlb-152" and gezongen.herkenning == "automatisch"

    assert ongezongen.voorstel == {"bron": "titel", "lied": "nlb-152"}, "het voorstel is het bestaande lied, geen nieuw lied"

    met_nummer = "NLB 152"
    assert koppel(met_nummer, ontleed(met_nummer, catalogus), catalogus, Aliassen(), Zoekindex(catalogus, set())).lied == "nlb-152", "op bundelnummer wordt het wel herkend"


def test_gelijke_titel_kiest_bovenste_bundel(tmp_path):
    catalogus, _ = _project(tmp_path, [
        Lied(id="nlb-900", titel="Vertel het aan de mensen", referenties=[Referentie("nlb", "900")]),
        Lied(id="sela-vertel-het-aan-de-mensen", titel="Vertel het aan de mensen", artiest="Sela"),
    ])
    regel = "Vertel het aan de mensen"
    k = koppel(regel, ontleed(regel, catalogus), catalogus, Aliassen(), Zoekindex(catalogus))
    assert k.lied is None and k.voorstel == {"bron": "titel", "lied": "sela-vertel-het-aan-de-mensen"}


def test_open_item_wordt_ververst_en_accepteer_koppelt(tmp_path):
    catalogus, importmap = _project(tmp_path, [])
    vul_aan(catalogus, importmap)
    catalogus.schrijf()
    diensten = tmp_path / "data" / "diensten"
    diensten.mkdir()
    (diensten / "2026-01-04.yaml").write_text(yaml.safe_dump({"datum": "2026-01-04", "liederen": [{"lied": None, "herkenning": "onbekend", "wachtrij": "abc"}]}), encoding="utf-8")
    oud = WachtrijItem("2026-01-04", "lied", "Zon van gerechtigheid", "geen lied met deze titel in de catalogus", sleutel="abc",
                       voorstel={"bron": "titel", "nieuw": {"id": "zon-van-gerechtigheid", "titel": "Zon van gerechtigheid"}})
    bewerkt = WachtrijItem("2026-01-04", "lied", "Een heel ander lied", "geen lied", sleutel="def",
                           voorstel={"bron": "titel", "nieuw": {"id": "eigen-id", "titel": "Eigen titel"}})
    aliassen = Aliassen()
    open_items = _herbeoordeel([oud, bewerkt], catalogus, aliassen, [], Zoekindex(catalogus, set()), diensten, Verslag())

    assert open_items[0].voorstel == {"bron": "titel", "lied": "nlb-152"} and "nooit gezongen" in open_items[0].reden
    assert open_items[0].kandidaten[0].lied == "nlb-152"
    assert open_items[1].voorstel["nieuw"]["id"] == "eigen-id", "een aangepast voorstel voor een nieuw lied blijft staan"

    open_items[0].accepteer = True
    _besluit_lied(open_items[0], catalogus, aliassen, diensten)
    assert lees_yaml(diensten / "2026-01-04.yaml")["liederen"][0]["lied"] == "nlb-152"
    assert aliassen.vermeldingen[normaliseer("Zon van gerechtigheid")] == "nlb-152"
