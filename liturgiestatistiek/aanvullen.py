"""Vult de catalogus aan uit de inhoudsopgaven in import/kerkliedwiki.

Herhaalbaar: wat er al staat blijft staan, alleen ontbrekende nummers en velden komen
erbij. Een lied dat alleen uit een import komt krijgt een 'herkomst'; zolang het nooit
gezongen is, wordt het niet automatisch op titel herkend (zie koppeling.Zoekindex)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .catalogus import Catalogus
from .kerkliedwiki import lees_import
from .koppeling import titelscore
from .modellen import Lied, Referentie
from .tekst import normaliseer, slug

BUNDELS_UIT_KERKLIEDWIKI = ("opw", "opwkids", "nlb", "hh", "gkb", "elb", "er", "jdh")
PSALMBUNDELS = ("dnp", "pvn")
HERKOMST_KERKLIEDWIKI = "kerkliedwiki"
HERKOMST_SELA = "sela.nl"
HERKOMST_PSALM = "psalm"
GRENS_AFWIJKEND = 60


@dataclass
class Aanvulverslag:
    toegevoegd: dict[str, int] = field(default_factory=dict)
    bijgewerkt: dict[str, int] = field(default_factory=dict)
    afwijkend: list[str] = field(default_factory=list)
    dubbel: list[str] = field(default_factory=list)

    def tekst(self) -> str:
        regels = [f"{'bundel':8} {'nieuw':>6} {'bijgewerkt':>11}"]
        for code in sorted(set(self.toegevoegd) | set(self.bijgewerkt), key=lambda c: (c not in BUNDELS_UIT_KERKLIEDWIKI, c)):
            regels.append(f"{code:8} {self.toegevoegd.get(code, 0):6} {self.bijgewerkt.get(code, 0):11}")
        if self.afwijkend:
            regels.append(f"\nTitel wijkt sterk af van de bron ({len(self.afwijkend)}); controleer het nummer in de catalogus:")
            regels += [f"  {a}" for a in self.afwijkend]
        if self.dubbel:
            regels.append(f"\nZelfde bundelnummer bij meer dan een lied ({len(self.dubbel)}):")
            regels += [f"  {d}" for d in self.dubbel]
        return "\n".join(regels)


def _delen(titel: str) -> list[str]:
    return [d.strip() for d in titel.split(" / ") if d.strip()]


def _voeg_aliassen_toe(lied: Lied, titels: list[str]) -> bool:
    bekend = {normaliseer(t) for t in [lied.titel, lied.eerste_regel, *lied.aliassen] if t}
    nieuw = False
    for t in titels:
        if normaliseer(t) not in bekend:
            lied.aliassen.append(t)
            bekend.add(normaliseer(t))
            nieuw = True
    return nieuw


def _is_plaatshouder(titel: str, catalogus: Catalogus, code: str, nummer: str) -> bool:
    """Een titel die alleen bundel en nummer noemt ("Liedboek 2013 152", "GKB 67",
    "Psalm 119"), zoals de wachtrij maakt als een liturgie geen titel geeft."""
    bundel = catalogus.bundels.get(code)
    namen = {code, "psalm"} | ({bundel.naam, bundel.afkorting} if bundel else set())
    return normaliseer(titel) in {normaliseer(f"{n} {nummer}") for n in namen if n}


def _vrij_id(catalogus: Catalogus, basis: str) -> str:
    return basis if basis not in catalogus.liederen else catalogus.vrij_id(basis)


def vul_aan(catalogus: Catalogus, importmap: Path) -> Aanvulverslag:
    verslag = Aanvulverslag()
    for code in BUNDELS_UIT_KERKLIEDWIKI:
        pad = importmap / f"{code}.yaml"
        if not pad.exists():
            continue
        for regel in lees_import(pad):
            ref = Referentie(code, regel.nummer)
            titels = _delen(regel.titel) or [regel.titel]
            bestaand = catalogus.op_referentie(ref)
            if len(bestaand) > 1:
                verslag.dubbel.append(f"{code} {regel.nummer}: {', '.join(l.id for l in bestaand)}")
            if bestaand:
                lied = bestaand[0]
                gewijzigd = False
                if _is_plaatshouder(lied.titel, catalogus, code, regel.nummer):
                    lied.titel, gewijzigd = titels[0], True
                    _voeg_aliassen_toe(lied, titels[1:])
                gelijkenis = max(titelscore(normaliseer(t), normaliseer(b)) for t in [lied.titel, *lied.aliassen] for b in titels + ([regel.pagina] if regel.pagina else []))
                if gelijkenis < GRENS_AFWIJKEND:
                    verslag.afwijkend.append(f"{code} {regel.nummer}: bij ons {lied.id} \"{lied.titel}\", bron \"{regel.titel}\"")
                else:
                    if regel.pagina and not lied.kerkliedwiki:
                        lied.kerkliedwiki, gewijzigd = regel.pagina, True
                    if regel.rubriek and not lied.rubriek:
                        lied.rubriek, gewijzigd = regel.rubriek, True
                    gewijzigd = _voeg_aliassen_toe(lied, titels) or gewijzigd
                if gewijzigd:
                    verslag.bijgewerkt[code] = verslag.bijgewerkt.get(code, 0) + 1
                continue
            lied = Lied(
                id=_vrij_id(catalogus, f"{code}-{regel.nummer}"),
                titel=titels[0],
                referenties=[ref],
                aliassen=titels[1:],
                kerkliedwiki=regel.pagina,
                rubriek=regel.rubriek or None,
                herkomst=HERKOMST_KERKLIEDWIKI,
            )
            catalogus.voeg_lied_toe(lied)
            verslag.toegevoegd[code] = verslag.toegevoegd.get(code, 0) + 1

    _vul_sela_aan(catalogus, importmap / "sela.yaml", verslag)
    for code in PSALMBUNDELS:
        for n in range(1, 151):
            ref = Referentie(code, str(n))
            if catalogus.op_referentie(ref):
                continue
            catalogus.voeg_lied_toe(Lied(id=_vrij_id(catalogus, f"{code}-{n}"), titel=f"Psalm {n}", referenties=[ref], herkomst=HERKOMST_PSALM))
            verslag.toegevoegd[code] = verslag.toegevoegd.get(code, 0) + 1
    return verslag


def _vul_sela_aan(catalogus: Catalogus, pad: Path, verslag: Aanvulverslag) -> None:
    """Sela heeft geen nummers; een lied wordt herkend aan de titel binnen de Sela-liederen."""
    if not pad.exists():
        return
    sela = [l for l in catalogus.liederen.values() if l.artiest == "Sela"]
    bekend = {normaliseer(t) for l in sela for t in [l.titel, *l.aliassen]}
    for regel in lees_import(pad):
        if normaliseer(regel.titel) in bekend:
            continue
        lied = Lied(id=_vrij_id(catalogus, f"sela-{slug(regel.titel)}"), titel=regel.titel, artiest="Sela", herkomst=HERKOMST_SELA)
        catalogus.voeg_lied_toe(lied, "sela.yaml")
        bekend.add(normaliseer(regel.titel))
        verslag.toegevoegd["sela"] = verslag.toegevoegd.get("sela", 0) + 1
