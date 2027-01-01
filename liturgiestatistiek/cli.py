"""Commandoregel: importeer-catalogus, verwerk, toon."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import date
from pathlib import Path

from .catalogus import Catalogus
from .extractie import lees_liturgie
from .importeer import importeer_sheet
from .kerkliedwiki import importeer as importeer_kerkliedwiki
from .koppeling import Zoekindex, koppel
from .ontleding import bepaal_moment, is_kandidaatrij, is_liedrij, ontleed
from .opslag import ALIASSEN_BESTAND, Aliassen, OngeldigeYaml
from .publicatie import publiceer
from .scipio import CONFIG_BESTAND, VOORBEELD_CONFIG, ScipioConfig, ScipioFout, haal_op
from .aanvullen import vul_aan
from .samenvoegen import SAMENVOEGEN_BESTAND, SOORT_KERKLIEDWIKI, SOORT_TITEL, laad_voorstellen, schrijf_voorstellen, stel_voor, ververs
from .verwerking import Omgeving, gezongen_liederen, tel_vermeldingen, verwerk


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="liturgiestatistiek", description="Liedstatistiek uit de liturgieen van de Westerkerk")
    parser.add_argument("--project", type=Path, default=Path.cwd(), help="projectmap met data/ en archief/ (standaard: huidige map)")
    sub = parser.add_subparsers(dest="commando", required=True)

    p_import = sub.add_parser("importeer-catalogus", help="lees de catalogus-tabbladen uit het stamgegevens-sheet")
    p_import.add_argument("xlsx", type=Path)

    p_verwerk = sub.add_parser("verwerk", help="pas wachtrij-besluiten toe en verwerk nieuwe en gewijzigde PDF's in archief/")
    p_verwerk.add_argument("--accepteer-referenties", action="store_true", help="neem voorstellen over die op een bundelverwijzing berusten")
    p_verwerk.add_argument("--opnieuw", nargs="+", metavar="JJJJ-MM-DD", default=[], help="bouw deze diensten bewust opnieuw op uit hun PDF (handmatige wijzigingen in die diensten vervallen)")
    p_verwerk.add_argument("--alles-opnieuw", action="store_true", help="bouw alle diensten met een PDF in archief/ opnieuw op")

    p_toon = sub.add_parser("toon", help="laat zien wat de extractie en ontleding van een PDF maken")
    p_toon.add_argument("pdf", type=Path)
    p_toon.add_argument("--alles", action="store_true", help="toon ook rijen die geen lied zijn")

    sub.add_parser("publiceer", help="bouw site/data/dataset.json en de CSV uit data/")

    sub.add_parser("vul-catalogus", help="vul de catalogus aan uit import/kerkliedwiki (herhaalbaar; bestaande liederen blijven staan)")

    sub.add_parser("samenvoegen", help="stel in werk/samenvoegen.yaml voor welke liederen hetzelfde lied zijn in verschillende bundels (besluiten blijven bewaard)")

    p_kw = sub.add_parser("importeer-kerkliedwiki", help="haal de inhoudsopgaven van de bundels op van kerkliedwiki.nl (en sela.nl) naar import/kerkliedwiki/")
    p_kw.add_argument("bundels", nargs="*", help="alleen deze bundelcodes (standaard: alle)")
    p_kw.add_argument("--vers", action="store_true", help="haal de pagina's opnieuw op in plaats van de bewaarde HTML in .tmp/kerkliedwiki-ruw/ te hergebruiken")

    p_haal = sub.add_parser("haal-op", help="download nieuwe liturgie-PDF's uit de Scipio web-app naar archief/ (instellingen in werk/scipio.yaml, inlog via SCIPIO_EMAIL en SCIPIO_WACHTWOORD)")
    p_haal.add_argument("--log", action="store_true", help="toon elk verzoek met status, duur en omvang (zonder token)")
    p_haal.add_argument("--vanaf", type=date.fromisoformat, help="kijk terug tot deze datum (JJJJ-MM-DD) in plaats van de standaard terugkijkperiode; voor het inladen van historie")
    p_haal.add_argument("--dagen", type=int, help="kijk zoveel dagen terug in plaats van terugkijk_dagen uit de configuratie")

    args = parser.parse_args(argv)
    omgeving = Omgeving(args.project)
    try:
        return _voer_uit(args, omgeving)
    except OngeldigeYaml as fout:
        print(fout, file=sys.stderr)
        return 1


def _voer_uit(args, omgeving: Omgeving) -> int:
    if args.commando == "vul-catalogus":
        catalogus = Catalogus.laad(omgeving.data)
        verslag = vul_aan(catalogus, omgeving.project / "import" / "kerkliedwiki")
        catalogus.schrijf()
        print(verslag.tekst())
        return 0

    if args.commando == "samenvoegen":
        catalogus = Catalogus.laad(omgeving.data)
        pad = omgeving.project / "werk" / SAMENVOEGEN_BESTAND
        nieuw = stel_voor(catalogus, tel_vermeldingen(omgeving.data / "diensten"))
        voorstellen = ververs(laad_voorstellen(pad), nieuw, catalogus)
        schrijf_voorstellen(pad, voorstellen)
        for soort in (SOORT_KERKLIEDWIKI, SOORT_TITEL):
            van_soort = [v for v in voorstellen if v.soort == soort]
            print(f"{soort:12} {len(van_soort):4} voorstellen, {sum(v.accepteer for v in van_soort)} op accepteer, {sum(v.negeer for v in van_soort)} genegeerd")
        print(f"-> {pad}")
        return 0

    if args.commando == "importeer-kerkliedwiki":
        logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stderr)
        ruw = omgeving.project / ".tmp" / "kerkliedwiki-ruw"
        for code, aantal in importeer_kerkliedwiki(omgeving.project / "import" / "kerkliedwiki", args.bundels or None, ruwmap=ruw, vers=args.vers).items():
            print(f"{code}: {aantal} liederen")
        return 0

    if args.commando == "haal-op":
        logging.basicConfig(level=logging.DEBUG if args.log else logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)
        return _haal_op(omgeving, args.vanaf, args.dagen)

    if args.commando == "publiceer":
        dataset = publiceer(omgeving.data, omgeving.site_data)
        print(f"{len(dataset['diensten'])} diensten, {len(dataset['liederen'])} liederen -> {omgeving.site_data}")
        return 0

    if args.commando == "importeer-catalogus":
        catalogus = Catalogus.laad(omgeving.data)
        for bestand, aantal in importeer_sheet(args.xlsx, catalogus).items():
            print(f"{bestand}: {aantal} toegevoegd")
        return 0

    if args.commando == "verwerk":
        print(verwerk(omgeving, accepteer_referenties=args.accepteer_referenties, opnieuw=set(args.opnieuw), alles_opnieuw=args.alles_opnieuw).tekst())
        return 0

    if args.commando == "toon":
        return _toon(args.pdf, omgeving, args.alles)

    return 1


def _haal_op(omgeving: Omgeving, vanaf, dagen: int | None = None) -> int:
    configpad = omgeving.project / "werk" / CONFIG_BESTAND
    if not configpad.exists():
        configpad.parent.mkdir(parents=True, exist_ok=True)
        configpad.write_text(VOORBEELD_CONFIG, encoding="utf-8")
        print(f"Voorbeeldconfiguratie geschreven naar {configpad}. Controleer de ids en draai opnieuw.")
        return 1
    email, wachtwoord = os.environ.get("SCIPIO_EMAIL"), os.environ.get("SCIPIO_WACHTWOORD")
    if not email or not wachtwoord:
        print("Zet SCIPIO_EMAIL en SCIPIO_WACHTWOORD als omgevingsvariabelen.")
        return 1
    try:
        config = ScipioConfig.laad(configpad)
        if dagen:
            config.terugkijk_dagen = dagen
        verslag = haal_op(config, email, wachtwoord, omgeving.archief, vanaf)
    except ScipioFout as fout:
        print(f"Ophalen mislukt: {fout}")
        return 1
    print(verslag.tekst())
    return 1 if verslag.fouten else 0


def _toon(pdf: Path, omgeving: Omgeving, alles: bool) -> int:
    catalogus = Catalogus.laad(omgeving.data)
    aliassen = Aliassen.laad(omgeving.data / ALIASSEN_BESTAND)
    index = Zoekindex(catalogus, gezongen_liederen(omgeving.data / "diensten"))
    liturgie = lees_liturgie(pdf)
    print(f"bestand:        {liturgie.bestand}")
    print(f"datum:          {liturgie.datum_tekst}")
    print(f"bijzonderheden: {liturgie.bijzonderheden}")
    print(f"begeleiding:    {liturgie.begeleiding}")
    print()
    vorig = ""
    eerste = True
    for rij in liturgie.rijen:
        lied = is_liedrij(rij.label, rij.inhoud)
        kandidaat = not lied and is_kandidaatrij(rij.inhoud, catalogus)
        if lied or kandidaat or alles:
            soort = "LIED" if lied else ("KAND" if kandidaat else "    ")
            print(f"{soort} {rij.label[:30]:30} | {rij.inhoud}")
        if lied or kandidaat:
            ontl = ontleed(rij.inhoud, catalogus)
            k = koppel(rij.inhoud, ontl, catalogus, aliassen, index)
            moment = bepaal_moment(rij.label, rij.inhoud, vorig, eerste and lied)
            refs = ", ".join(f"{r.bundel} {r.nummer}" for r in ontl.referenties) or "-"
            print(f"       refs: {refs} | titels: {ontl.titels} | bundels: {ontl.bundels} | hints: {sorted(ontl.hints)} | moment: {moment}")
            print(f"       -> {k.herkenning}: {k.lied or ''} ({k.reden})" + (f" kandidaten: {[(c.lied, c.score) for c in k.kandidaten]}" if k.kandidaten else ""))
            if lied:
                eerste = False
        vorig = rij.label
    return 0


if __name__ == "__main__":
    sys.exit(main())
