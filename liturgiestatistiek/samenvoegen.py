"""Voorstellen om liederen samen te voegen die hetzelfde lied zijn in verschillende bundels.

Twee soorten groepen:
- kerkliedwiki: liederen met dezelfde kerkliedwiki-pagina. Dat is de afgesproken sleutel
  voor "hetzelfde lied"; deze voorstellen staan daarom standaard op accepteer.
- titel: een lied zonder bundelnummer (Sela, SvG, losse artiesten) met precies dezelfde
  titel als een lied uit een bundel. Een gelijke titel is geen bewijs; deze voorstellen
  wachten op een besluit.

De voorstellen staan in werk/samenvoegen.yaml. Het bestand is blijvend: besluiten en
aanpassingen blijven staan als de voorstellen opnieuw worden gemaakt, en een
genegeerd voorstel komt niet terug zolang de groep gelijk blijft."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .catalogus import Catalogus
from .modellen import Lied
from .opslag import lees_yaml
from .tekst import normaliseer

SAMENVOEGEN_BESTAND = "samenvoegen.yaml"
SOORT_KERKLIEDWIKI = "kerkliedwiki"
SOORT_TITEL = "titel"
ALGEMENE_TITEL = re.compile(r"^(psalm|gezang|lied) \d+[a-z]?$")

UITLEG = """# Voorstellen om liederen samen te voegen die hetzelfde lied zijn in verschillende bundels.
# Gemaakt door 'liturgiestatistiek samenvoegen'; besluiten blijven bewaard als je het opnieuw draait.
#   accepteer: true   voeg de liederen samen onder 'doel'
#   negeer: true      niet samenvoegen; het voorstel komt niet terug
# Je mag 'doel' veranderen en liederen uit de lijst weghalen die er niet bij horen.
# Het doel is standaard het lied uit de bovenste bundel van data/bundels.yaml.
# kerkliedwiki: zelfde pagina op kerkliedwiki.nl, staat standaard op accepteer.
# titel: lied zonder bundelnummer met dezelfde titel als een bundellied; beslis zelf.
# Bovenaan staan de groepen met de meeste gezongen liederen.

"""


@dataclass
class Voorstel:
    soort: str
    sleutel: str
    doel: str
    liederen: dict[str, str] = field(default_factory=dict)
    accepteer: bool = False
    negeer: bool = False

    @property
    def heeft_besluit(self) -> bool:
        return self.accepteer or self.negeer

    def as_dict(self) -> dict:
        veld = "pagina" if self.soort == SOORT_KERKLIEDWIKI else "titel"
        return {veld: self.sleutel, "doel": self.doel, "liederen": dict(self.liederen), "accepteer": self.accepteer, "negeer": self.negeer}

    @classmethod
    def from_dict(cls, soort: str, d: dict) -> "Voorstel":
        sleutel = d.get("pagina") if soort == SOORT_KERKLIEDWIKI else d.get("titel")
        return cls(soort, str(sleutel), str(d.get("doel", "")), {str(k): str(v) for k, v in (d.get("liederen") or {}).items()}, bool(d.get("accepteer")), bool(d.get("negeer")))


def laad_voorstellen(pad: Path) -> list[Voorstel]:
    inhoud = lees_yaml(pad) if pad.exists() else None
    inhoud = inhoud or {}
    return [Voorstel.from_dict(soort, d) for soort in (SOORT_KERKLIEDWIKI, SOORT_TITEL) for d in inhoud.get(soort) or []]


def schrijf_voorstellen(pad: Path, voorstellen: list[Voorstel]) -> None:
    pad.parent.mkdir(parents=True, exist_ok=True)
    inhoud = {soort: [v.as_dict() for v in voorstellen if v.soort == soort] for soort in (SOORT_KERKLIEDWIKI, SOORT_TITEL)}
    with pad.open("w", encoding="utf-8") as f:
        f.write(UITLEG)
        yaml.safe_dump(inhoud, f, allow_unicode=True, sort_keys=False, width=200)


def stel_voor(catalogus: Catalogus, tellingen: Counter[str]) -> list[Voorstel]:
    """Alle groepen van twee of meer liederen die hetzelfde lied lijken te zijn."""
    voorstellen: list[Voorstel] = []
    per_pagina: dict[str, list[Lied]] = {}
    for lied in catalogus.liederen.values():
        if lied.kerkliedwiki:
            per_pagina.setdefault(lied.kerkliedwiki, []).append(lied)
    for pagina, liederen in per_pagina.items():
        if len(liederen) > 1:
            voorstellen.append(_voorstel(SOORT_KERKLIEDWIKI, pagina, liederen, catalogus, tellingen, accepteer=True))

    per_titel: dict[str, set[str]] = {}
    for lied in catalogus.liederen.values():
        for t in {normaliseer(t) for t in [lied.titel, *lied.aliassen] if t}:
            per_titel.setdefault(t, set()).add(lied.id)
    gezien: set[frozenset[str]] = set()
    for lied in sorted(catalogus.liederen.values(), key=lambda l: l.id):
        if lied.referenties or lied.kerkliedwiki:
            continue
        for titel in [lied.titel, *lied.aliassen]:
            t = normaliseer(titel)
            if not t or ALGEMENE_TITEL.match(t):
                continue
            ids = per_titel.get(t, set())
            groep = frozenset(ids)
            if groep in gezien or not any(catalogus.liederen[i].referenties for i in ids):
                continue
            gezien.add(groep)
            voorstellen.append(_voorstel(SOORT_TITEL, titel, [catalogus.liederen[i] for i in ids], catalogus, tellingen))

    def volgorde(v: Voorstel):
        gezongen = [tellingen[i] for i in v.liederen if tellingen[i]]
        return (-len(gezongen), -sum(gezongen), v.doel)

    return sorted(voorstellen, key=volgorde)


def _voorstel(soort: str, sleutel: str, liederen: list[Lied], catalogus: Catalogus, tellingen: Counter[str], accepteer: bool = False) -> Voorstel:
    geordend = sorted(liederen, key=lambda l: (catalogus.voorkeursrang(l), -tellingen[l.id], _nummer(l), l.id))
    return Voorstel(soort, sleutel, geordend[0].id, {l.id: _omschrijving(l, catalogus, tellingen[l.id]) for l in geordend}, accepteer=accepteer)


def _nummer(lied: Lied) -> tuple[int, str]:
    if not lied.referenties:
        return (0, "")
    nummer = lied.referenties[0].nummer
    cijfers = "".join(c for c in nummer if c.isdigit())
    return (int(cijfers) if cijfers else 0, nummer)


def _omschrijving(lied: Lied, catalogus: Catalogus, gezongen: int) -> str:
    bronnen = [f"{catalogus.bundels[r.bundel].afkorting if r.bundel in catalogus.bundels else r.bundel} {r.nummer}" for r in lied.referenties]
    if lied.artiest:
        bronnen.append(lied.artiest)
    delen = [", ".join(bronnen) or "geen bundel", f"{gezongen}x gezongen" if gezongen else "nooit gezongen"]
    return f"{lied.titel} ({'; '.join(delen)})"


def ververs(bestaand: list[Voorstel], nieuw: list[Voorstel], catalogus: Catalogus) -> list[Voorstel]:
    """De nieuwe voorstellen, behalve waar al een voorstel voor dezelfde groep (zelfde soort
    en pagina of titel) staat: dat blijft staan, met besluit en aanpassingen. Een genegeerd
    voorstel komt alleen opnieuw als er een lied bij de groep is gekomen. Een bestaand
    voorstel met een lied dat niet meer in de catalogus staat, wordt vervangen."""
    oud = {(v.soort, v.sleutel): v for v in bestaand if all(i in catalogus.liederen for i in v.liederen)}
    uitkomst = []
    for v in nieuw:
        vorige = oud.pop((v.soort, v.sleutel), None)
        nieuwe_leden = vorige is not None and vorige.negeer and bool(set(v.liederen) - set(vorige.liederen))
        uitkomst.append(v if vorige is None or nieuwe_leden else vorige)
    uitkomst += [v for v in oud.values() if v.negeer]
    return uitkomst
