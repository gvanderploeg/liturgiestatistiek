"""Haalt de inhoudsopgaven van liedbundels op van kerkliedwiki.nl, en de lijst van
Sela-liederen van sela.nl, en bewaart ze als leesbare YAML in import/.

Kerkliedwiki vraagt bots om de API en de speciale pagina's niet te gebruiken en om
minstens tien seconden tussen verzoeken te laten; gewone artikelpagina's mogen wel.
Dit commando haalt daarom alleen de inhoudspagina's op, een per bundel, met een
pauze ertussen. Een inhoudspagina is een tabel van nummer naar liedpagina; de naam
van die liedpagina (meestal de eerste regel) is de sleutel waarmee hetzelfde lied
in verschillende bundels te herkennen is."""

from __future__ import annotations

import html
import logging
import re
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import yaml

log = logging.getLogger("liturgiestatistiek.kerkliedwiki")

AFZENDER = "liturgiestatistiek (hobbyproject Westerkerk Amersfoort; eenmalige import van inhoudsopgaven)"
PAUZE = 10.0
KERKLIEDWIKI = "https://kerkliedwiki.nl"

BUNDELS = {
    "opw": "Opwekkingsliederen/Inhoud",
    "opwkids": "Opwekking_Kids/Inhoud",
    "nlb": "Liedboek_2013/Inhoud",
    "hh": "Hemelhoog/Inhoud",
    "gkb": "Gereformeerd_Kerkboek_2017/Inhoud",
    "elb": "Evangelische_Liedbundel/Inhoud",
    "er": ["E%26R-liedbundel_1/Inhoud", "E%26R-liedbundel_2/Inhoud"],
    "jdh": "Zangbundel_Joh._de_Heer/Inhoud",
}
SELA = "https://www.sela.nl/liederen"


@dataclass
class Regel:
    nummer: str
    titel: str
    pagina: str | None
    rubriek: str = ""


NUMMER_TUSSEN_HAAKJES = re.compile(r"\(\s*(\d+\s*[a-z]?)\s*\)", re.IGNORECASE)
NUMMER_VOORAF = re.compile(r"^\s*(\d+)([a-z](?:/[a-z])*)?\.?\s+(?=\S)", re.IGNORECASE)


def _paginanaam(href: str) -> str | None:
    """Naam van de liedpagina uit een link; None voor links naar niet-bestaande pagina's
    (rode links via index.php) en naar speciale pagina's of bestanden."""
    if not href.startswith("/") or href.startswith("/index.php") or ":" in href:
        return None
    return urllib.parse.unquote(href[1:]).replace("_", " ")


@dataclass
class _Inhoudlezer(HTMLParser):
    """Leest de vormen waarin een inhoudsopgave liederen noemt: als tabelrij met het
    nummer in de eerste cel, en als lijstregel met het nummer ervoor ("14. Titel") of
    tussen haakjes erachter ("Titel (216)").
    Houdt de laatst gelezen kop bij als rubriek."""

    rijen: list[tuple[str, list[tuple[str, str | None]]]] = field(default_factory=list)
    lijstregels: list[tuple[str, str, str | None]] = field(default_factory=list)
    _kop: str = ""
    _in_kop: bool = False
    _kop_tekst: list[str] = field(default_factory=list)
    _rij: list[tuple[str, str | None]] | None = None
    _cel: list[str] | None = None
    _cel_link: str | None = None
    _lijst: list[list] = field(default_factory=list)

    def __post_init__(self) -> None:
        HTMLParser.__init__(self, convert_charrefs=True)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("h2", "h3", "h4"):
            self._in_kop, self._kop_tekst = True, []
        elif tag == "tr":
            self._rij = []
        elif tag in ("td", "th") and self._rij is not None:
            self._cel, self._cel_link = [], None
        elif tag == "li":
            self._lijst.append([[], None, "toclevel" in (attrs.get("class") or "")])
        elif tag == "a":
            pagina = _paginanaam(attrs.get("href") or "")
            if pagina and self._cel is not None and self._cel_link is None:
                self._cel_link = pagina
            if pagina and self._lijst and self._lijst[-1][1] is None:
                self._lijst[-1][1] = pagina

    def handle_endtag(self, tag):
        if tag in ("h2", "h3", "h4") and self._in_kop:
            self._in_kop = False
            self._kop = " ".join("".join(self._kop_tekst).split()).replace("[bewerken]", "").strip()
        elif tag in ("td", "th") and self._cel is not None and self._rij is not None:
            self._rij.append((" ".join("".join(self._cel).split()), self._cel_link))
            self._cel = None
        elif tag == "tr" and self._rij is not None:
            if self._rij:
                self.rijen.append((self._kop, self._rij))
            self._rij = None
        elif tag == "li" and self._lijst:
            stukken, link, inhoudsopgave = self._lijst.pop()
            if not inhoudsopgave:
                self.lijstregels.append((self._kop, " ".join("".join(stukken).split()), link))

    def handle_data(self, data):
        if self._in_kop:
            self._kop_tekst.append(data)
        if self._cel is not None:
            self._cel.append(data)
        if self._lijst:
            self._lijst[-1][0].append(data)


VERVALLEN = ("█", "**")
NUMMERREEKS = re.compile(r"\d+\s*(?:-|–|t/m)\s*\d+")
SCHUINE_STREEP = re.compile(r"\s*/\s*")


def _titel(tekst: str) -> str:
    """Titel met een schuine streep tussen alternatieven altijd als " / "."""
    return SCHUINE_STREEP.sub(" / ", tekst).strip()


def _rubriek(kop: str) -> str:
    """De kop boven een lied als rubriek, behalve als die alleen een nummerreeks noemt
    ("1-100", "Psalm 1 t/m 50", "Opwekking Kids 2 - nrs. 16 t/m 30")."""
    return "" if NUMMERREEKS.search(kop) else kop


def lees_inhoud(tekst: str) -> list[Regel]:
    """Alle liederen uit een inhoudsopgave, in beide vormen. Bij een nummer dat in beide
    vormen voorkomt wint de eerste vermelding. Nummers die de bron als vervallen markeert
    (met een blokje of twee sterretjes, zoals bij Johannes de Heer) blijven weg."""
    lezer = _Inhoudlezer()
    lezer.feed(tekst)
    regels: dict[str, Regel] = {}
    for sectie, cellen in lezer.rijen:
        nummer = cellen[0][0].strip().rstrip(".").replace(" ", "").lower()
        if not nummer or not nummer[0].isdigit() or len(cellen) < 2 or any(v in nummer for v in VERVALLEN):
            continue
        titel, link = next(((t, l) for t, l in cellen[1:] if t), ("", None))
        regels.setdefault(nummer, Regel(nummer, _titel(titel), link, _rubriek(sectie)))
    for sectie, tekstregel, link in lezer.lijstregels:
        if any(v in tekstregel.split(" ", 1)[0] for v in VERVALLEN):
            continue
        sectie = _rubriek(sectie)
        vooraf = NUMMER_VOORAF.match(tekstregel)
        if vooraf:
            basis, letters = vooraf.group(1), (vooraf.group(2) or "").lower()
            titel = _titel(tekstregel[vooraf.end():].strip().lstrip("-\u2013:").strip())
            if "/" in letters:
                for letter in letters.split("/"):
                    regels.setdefault(basis + letter, Regel(basis + letter, titel, link, sectie))
                nummer = basis
            else:
                nummer = basis + letters
        else:
            treffers = list(NUMMER_TUSSEN_HAAKJES.finditer(tekstregel))
            if not treffers:
                continue
            m = treffers[-1]
            nummer = m.group(1).replace(" ", "").lower()
            titel = _titel(tekstregel[: m.start()].strip())
        regels.setdefault(nummer, Regel(nummer, titel, link, sectie))
    return sorted(regels.values(), key=_nummervolgorde)


def _nummervolgorde(r: Regel) -> tuple[int, str]:
    m = re.match(r"(\d+)(.*)", r.nummer)
    return (int(m.group(1)), m.group(2)) if m else (10**6, r.nummer)


@dataclass
class _Selalezer(HTMLParser):
    titels: dict[str, str] = field(default_factory=dict)
    _slug: str | None = None
    _tekst: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        HTMLParser.__init__(self, convert_charrefs=True)

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href") or ""
            pad = urllib.parse.urlparse(href).path
            if pad.startswith("/liederen/") and pad.count("/") == 2:
                self._slug, self._tekst = pad.rsplit("/", 1)[1], []

    def handle_endtag(self, tag):
        if tag == "a" and self._slug:
            titel = " ".join("".join(self._tekst).split())
            if titel and self._slug not in self.titels:
                self.titels[self._slug] = titel
            self._slug = None

    def handle_data(self, data):
        if self._slug:
            self._tekst.append(data)


def lees_sela(tekst: str) -> list[Regel]:
    lezer = _Selalezer()
    lezer.feed(tekst)
    return [Regel("", titel, f"sela.nl/liederen/{slug}") for slug, titel in sorted(lezer.titels.items(), key=lambda kv: kv[1].lower())]


def _haal(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": AFZENDER})
    with urllib.request.urlopen(req, timeout=60) as antwoord:
        return antwoord.read().decode("utf-8", "replace")


UITLEG = """# Inhoudsopgave van een bundel, gemaakt door 'liturgiestatistiek importeer-kerkliedwiki'.
# Per lied: nummer, titel zoals in de inhoudsopgave, en de rubriek als de bundel die heeft.
# 'pagina' is de naam van de liedpagina op de bronsite. Ontbreekt het veld, dan is
# die gelijk aan de titel; 'pagina: null' betekent dat er geen liedpagina is.
# Lees dit bestand met kerkliedwiki.lees_import, die dat voor je invult.
"""


def _als_dict(r: Regel) -> dict:
    d: dict = {}
    if r.nummer:
        d["nummer"] = r.nummer
    d["titel"] = r.titel
    if r.pagina is None:
        d["pagina"] = None
    elif r.pagina != r.titel:
        d["pagina"] = r.pagina
    if r.rubriek:
        d["rubriek"] = r.rubriek
    return d


def _schrijf(pad: Path, bron: str, regels: list[Regel]) -> None:
    pad.parent.mkdir(parents=True, exist_ok=True)
    inhoud = {
        "bron": bron,
        "opgehaald": date.today().isoformat(),
        "aantal": len(regels),
        "liederen": [_als_dict(r) for r in regels],
    }
    with pad.open("w", encoding="utf-8") as f:
        f.write(UITLEG)
        yaml.safe_dump(inhoud, f, allow_unicode=True, sort_keys=False, width=120)


def lees_import(pad: Path) -> list[Regel]:
    """Leest een bestand uit import/kerkliedwiki terug, met de pagina ingevuld."""
    with pad.open(encoding="utf-8") as f:
        inhoud = yaml.safe_load(f) or {}
    return [Regel(str(d.get("nummer", "")), d["titel"], d["pagina"] if "pagina" in d else d["titel"], d.get("rubriek", "")) for d in inhoud.get("liederen", [])]


def importeer(doelmap: Path, codes: list[str] | None = None, met_sela: bool = True, ruwmap: Path | None = None, vers: bool = False) -> dict[str, int]:
    """Haalt de gevraagde inhoudsopgaven op en schrijft per bundel een YAML-bestand.
    Geeft per bundel het aantal gevonden regels terug. Met een ruwmap wordt de
    opgehaalde HTML daar bewaard en bij een volgende run hergebruikt in plaats van
    opnieuw opgehaald, tenzij 'vers'; zo kost het verbeteren van de lezer geen
    extra verzoeken."""
    uitkomst: dict[str, int] = {}
    taken: list[tuple[str, list[str]]] = []
    for code, paden in BUNDELS.items():
        if not codes or code in codes:
            paden = paden if isinstance(paden, list) else [paden]
            taken.append((code, [f"{KERKLIEDWIKI}/{pad}" for pad in paden]))
    if met_sela and (not codes or "sela" in codes):
        taken.append(("sela", [SELA]))
    opgehaald = 0
    for code, urls in taken:
        regels: list[Regel] = []
        for n, url in enumerate(urls, start=1):
            naam = f"{code}.html" if len(urls) == 1 else f"{code}-{n}.html"
            ruw = ruwmap / naam if ruwmap else None
            if ruw and ruw.exists() and not vers:
                log.info("hergebruik %s: %s", code, ruw)
                tekst = ruw.read_text(encoding="utf-8")
            else:
                if opgehaald:
                    time.sleep(PAUZE)
                log.info("ophalen %s: %s", code, url)
                tekst = _haal(url)
                opgehaald += 1
                if ruw:
                    ruw.parent.mkdir(parents=True, exist_ok=True)
                    ruw.write_text(tekst, encoding="utf-8")
            regels.extend(lees_sela(tekst) if code == "sela" else lees_inhoud(tekst))
        regels.sort(key=_nummervolgorde)
        _schrijf(doelmap / f"{code}.yaml", " en ".join(html.unescape(u) for u in urls), regels)
        uitkomst[code] = len(regels)
    return uitkomst
