"""De lezer van inhoudsopgaven, met de vormen die op kerkliedwiki.nl voorkomen."""

from liturgiestatistiek.kerkliedwiki import lees_inhoud, lees_sela

INHOUD = """
<div id="toc" class="toc"><ul>
<li class="toclevel-1 tocsection-1"><a href="#Psalmen"><span class="tocnumber">1</span> <span class="toctext">Psalmen (1-150)</span></a></li>
<li class="toclevel-1 tocsection-2"><a href="#Kids"><span class="tocnumber">11</span> <span class="toctext">Opwekking Kids 11 - nrs. 155 t/m 169</span></a></li>
</ul></div>
<h2><span class="mw-headline">Psalm 1 t/m 50</span></h2>
<table><tr><th>Nr</th><th>Titel</th></tr>
<tr><td>1</td><td><a href="/Gezegend_hij,_die_in_der_bozen_raad" title="x">Gezegend hij, die in der bozen raad</a></td></tr>
<tr><td>23a</td><td><a href="/D%27Almachtige_is_mijn_Herder" title="x">D'Almachtige is mijn Herder</a></td></tr>
</table>
<h3><span class="mw-headline">Morgen</span></h3>
<ul>
<li><a href="/Dit_is_een_morgen_als_ooit_de_eerste" title="x">Dit is een morgen als ooit de eerste</a> (216)</li>
<li><a href="/Alles_wat_over_ons_geschreven_is_(1)" title="x">Alles wat over ons geschreven is (1)</a> (536)</li>
<li><a href="/Vaste_gezangen" title="x">Vaste gezangen</a> (191), Preces and responses.</li>
<li><a href="/Geen_taal_bij_machte_U_te_meten" title="x">Geen taal bij machte U te meten</a> (850) <ul><li><a href="/Dit_ene_weten_wij" title="x">Dit ene weten wij</a> (pag. 1369)</li></ul></li>
<li><a href="/index.php?title=God_to_enfold_you&amp;action=edit&amp;redlink=1" class="new" title="x">God to enfold you</a> (426)</li>
</ul>
<ul>
<li>14. <a href="/God_is_een_toevlucht" title="x">God is een toevlucht</a></li>
<li>7a <a href="/De_Heer_is_mijn_Herder" title="x">De Heer is mijn Herder</a></li>
<li>11 - <a href="/Gewoon_maar_een_knecht" title="x">Gewoon maar een knecht</a></li>
<li>434a/b <a href="/God_zal_met_ons_zijn" title="x">God zal met ons zijn</a></li>
<li>90█ <a href="/Wilt_gij_achter_Jezus_komen" title="x">Wilt gij achter Jezus komen</a></li>
<li>918 <a href="/U_hield_eerst_van_mij" title="x">U hield eerst van mij /Abba Vader</a></li>
</ul>
"""


def test_alle_vormen():
    regels = {r.nummer: r for r in lees_inhoud(INHOUD)}
    assert regels["1"].titel == "Gezegend hij, die in der bozen raad", "de inhoudsopgave bovenaan telt niet mee"
    assert regels["1"].rubriek == "", "een kop die alleen een nummerreeks noemt is geen rubriek"
    assert regels["23a"].pagina == "D'Almachtige is mijn Herder"
    assert regels["216"].pagina == "Dit is een morgen als ooit de eerste"
    assert regels["216"].rubriek == "Morgen"
    assert regels["536"].titel == "Alles wat over ons geschreven is (1)"
    assert regels["191"].titel == "Vaste gezangen"
    assert regels["850"].titel == "Geen taal bij machte U te meten"
    assert regels["426"].pagina is None, "een rode link heeft geen liedpagina"
    assert regels["14"].pagina == "God is een toevlucht"
    assert regels["7a"].titel == "De Heer is mijn Herder"
    assert regels["11"].titel == "Gewoon maar een knecht"
    assert regels["434"].pagina == regels["434a"].pagina == regels["434b"].pagina == "God zal met ons zijn", "434a/b is een lied in twee varianten"
    assert "90" not in regels, "een vervallen nummer telt niet mee"
    assert regels["918"].titel == "U hield eerst van mij / Abba Vader"
    assert list(regels) == sorted(regels, key=lambda n: (int(n.rstrip("abcdefgh")), n))


def test_pagina_alleen_opgeschreven_als_die_afwijkt(tmp_path):
    from liturgiestatistiek.kerkliedwiki import Regel, _schrijf, lees_import

    regels = [
        Regel("1", "Gezegend hij", "Gezegend hij", "Morgen"),
        Regel("11", "Er is een Heer/Jezus sprak hier op aard", "Er is een Heer", ""),
        Regel("426", "God to enfold you", None, ""),
    ]
    pad = tmp_path / "x.yaml"
    _schrijf(pad, "bron", regels)
    tekst = pad.read_text(encoding="utf-8")
    assert tekst.count("\n  pagina:") == 2, "alleen de afwijkende pagina en de ontbrekende pagina staan erin"
    assert lees_import(pad) == regels


def test_sela():
    tekst = """<a href="https://www.sela.nl/liederen">Alle liederen</a>
    <a href="https://www.sela.nl/liederen/aan-mijn-zij"><span>Aan mijn zij</span></a>
    <a href="https://www.sela.nl/liederen/aan-mijn-zij">Aan mijn zij</a>
    <a href="https://www.sela.nl/liederen/bij-u-is-de-bron">Bij U is de bron (Psalm 36)</a>"""
    regels = lees_sela(tekst)
    assert [r.titel for r in regels] == ["Aan mijn zij", "Bij U is de bron (Psalm 36)"]
    assert regels[0].pagina == "sela.nl/liederen/aan-mijn-zij"
