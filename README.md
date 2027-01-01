<p align="center"><img src="logo-liturgiestatistiek.png" alt="Logo Liturgiestatistiek" width="300"></p>

# Liturgiestatistiek Westerkerk

Liedstatistiek uit de liturgieen van de Westerkerk, als hulpmiddel bij de liedkeuze. Het functioneel ontwerp staat in [docs/functioneel-ontwerp.md](docs/functioneel-ontwerp.md).

## Opzet

```
archief/            liturgie-PDF's (lokaal, niet in Git: bevatten namen)
werk/wachtrij.yaml  twijfelgevallen voor de beheerder (lokaal, niet in Git)
data/
  bundels.yaml      liedbundels (en bronnen als Sela) met hun schrijfwijzen
  kenmerken.yaml    dienstkenmerken en de trefwoorden waarmee ze herkend worden
  catalogus/        liederen, een YAML-bestand per bundelcode (opw.yaml, nlb.yaml, ...);
                    liederen zonder bundelverwijzing staan in overig.yaml
  aliassen.yaml     besluiten van de beheerder over liedregels en Bijzonderheden
  aanvullingen.yaml liederen die de beheerder aan een dienst toevoegt
  diensten/         een YAML-bestand per dienst: de publieke uitkomst
site/               de website: index.html, app.js, stijl.css
site/data/          dataset.json, liedvermeldingen.csv, logo.png en favicon.png, gegenereerd (niet in Git)
logo-liturgiestatistiek.png  bron van het logo; publiceer maakt er een kleine, bijgesneden versie met transparante achtergrond van
liturgiestatistiek/ de verwerking en publicatie (Python)
tests/
.github/workflows/  bouwt site/data en publiceert site/ naar GitHub Pages bij elke push
```

De dienst-bestanden in `data/diensten/` zijn de bron van waarheid. Een PDF in `archief/` is alleen nieuwe invoer: `verwerk` maakt er een dienst van als er voor die datum nog geen is, en verwerkt hem opnieuw als de PDF veranderd is (een concept dat later is bijgewerkt). Elke dienst onthoudt daarvoor een `vingerafdruk` van zijn PDF. Bestaande diensten worden verder niet aangeraakt en nooit verwijderd. Je mag een dienst dus rechtstreeks corrigeren, en een leeg of onvolledig archief kan geen kwaad. Wil je een dienst weg, verwijder dan het bestand zelf. Een niet-herkend lied staat in de dienst als open plek met een `wachtrij`-sleutel die naar het bijbehorende wachtrij-item wijst.

Bewust opnieuw opbouwen uit de PDF, bijvoorbeeld na een verbetering in de ontleding, kan per dienst of voor alles; handmatige wijzigingen in die diensten vervallen dan, behalve wat in aliassen en aanvullingen is vastgelegd:

```bash
.venv/bin/liturgiestatistiek verwerk --opnieuw 2025-09-14 2025-09-28
```

## Installatie

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
```

Eenmalig de catalogus vullen uit het stamgegevens-sheet:

```bash
.venv/bin/liturgiestatistiek importeer-catalogus import/Liturgiestatistiek.xlsx
```

## Ophalen en verwerken in GitHub Actions

Ophalen en verwerken draaien ook automatisch, vanuit de privé repository `liturgiestatistiek-werk`. Lokaal is dat de map `werk/`. Die workflow haalt op zaterdagavond en maandagochtend de liturgieen van de afgelopen twee weken op, verwerkt ze, pusht de wijzigingen in `data/` naar deze repository en gooit de PDF's daarna weg. Zie de README van die repository. Lokaal werken blijft mogelijk; doe dan eerst een `git pull` in beide repositories.

## PDF's ophalen uit Scipio

De liturgieen staan als bijlage bij de kerkdiensten in de agenda van de Scipio web-app (web.scipio-app.nl). Het commando `haal-op` logt in met je eigen account, loopt de agenda van de module pagina voor pagina terug in de tijd, neemt alleen de events van de kerkdienst-pagina, en downloadt elke liturgie-PDF die nog niet in `archief/` staat. Van de eventgegevens wordt niets bewaard.

```bash
SCIPIO_EMAIL=jij@voorbeeld.nl SCIPIO_WACHTWOORD=geheim .venv/bin/liturgiestatistiek haal-op --log
```

De eerste keer schrijft het commando een voorbeeldconfiguratie naar `werk/scipio.yaml` (buiten Git) met de ids van community, module en kerkdienst-pagina en een naamfilter voor de bijlagen; controleer die en draai opnieuw. Standaard kijkt het commando `terugkijk_dagen` (90) terug en `vooruit_dagen` (4) vooruit, want de liturgie staat er vaak al op donderdag. Dat zijn twee aanroepen, zoals de web-app ze zelf doet: de afgelopen agenda tot vandaag en de komende vanaf vandaag. Een PDF die al in `archief/` staat wordt opnieuw gedownload als het event in Scipio later gewijzigd is dan het bestand, zodat een bijgewerkte liturgie toch meekomt; het verslag toont die met een tilde. Een dienst die nog moet komen krijgt op de website het label "gepland". Voor het eenmalig inladen van de historie geef je een begindatum mee:

```bash
SCIPIO_EMAIL=jij@voorbeeld.nl SCIPIO_WACHTWOORD=geheim .venv/bin/liturgiestatistiek haal-op --vanaf 2024-09-01 --log
```

Wat al in `archief/` staat wordt nooit opnieuw gedownload, dus een tweede run over dezelfde periode kost alleen de paginaverzoeken. Met `--log` zie je elk verzoek met status, duur en omvang, zonder token. Bij een serverfout wacht het commando vijf seconden en probeert het een keer opnieuw; tussen pagina's zit een halve seconde pauze.

Dit gebruikt de interne API van een web-app die de leverancier als "in ontwikkeling" aanmerkt. Werkt het ineens niet meer, dan is de handmatige route er nog: de PDF zelf in `archief/` zetten.

## Wekelijkse routine van de beheerder

Zet de nieuwe liturgie-PDF in `archief/`, of haal die op met `haal-op`, en draai:

```bash
.venv/bin/liturgiestatistiek verwerk
```

De uitvoer meldt hoeveel liederen herkend zijn en hoeveel twijfelgevallen in `werk/wachtrij.yaml` staan. Open dat bestand en vul per item een besluit in:

- `lied: <id>` koppelt de regel aan een bestaand lied uit `data/catalogus/`.
- `accepteer: true` neemt het voorstel over: een bestaand lied (`voorstel: lied: <id>`, als de titel sterk lijkt op een nog nooit gezongen lied of exact gelijk is aan liederen in meerdere bundels; dan wint de bovenste bundel uit `bundels.yaml`), een nieuw lied (pas eventueel eerst `id` en `titel` aan) of de voorgestelde kenmerken. Bij een lied zonder bundelnummer is de voorgestelde titel de hele regel inclusief artiest, in de volgorde van de liturgie ("Geen afstand - Eline Bakker"); de kale titel gaat mee als alias zodat een volgende vermelding zonder artiest ook herkend wordt.
- `negeer: true` markeert de regel als geen lied, of het Bijzonderheden-veld als zonder kenmerk.
- `kenmerken: [doop, avondmaal]` kiest bij soort `bijzonderheden` zelf de kenmerken.

Bij items van soort `kandidaat` (een rij zonder liedlabel die toch naar een lied verwijst) mag je `ruw` inkorten tot alleen de liedtekst; die tekst komt in de dienst. Items van soort `controle` melden dat een lied via zijn bundelnummer gekoppeld is terwijl de titel beter bij een ander lied past, meestal een typefout in het nummer: `negeer: true` bevestigt de huidige koppeling, `accepteer: true` kiest het andere lied. Draai daarna opnieuw `verwerk`: een besluit landt rechtstreeks in de betreffende dienst, en daarnaast in `aliassen.yaml`, `aanvullingen.yaml` of de catalogus zodat het ook voor toekomstige liturgieen geldt. Items zonder besluit blijven staan; de wachtrij is blijvend en wordt niet elke run opnieuw opgebouwd. Wel krijgt een open liedregel elke run de reden, kandidaten en het voorstel van dat moment; een voorstel voor een nieuw lied dat je hebt aangepast blijft staan, tenzij er inmiddels een bestaand lied voorgesteld wordt. Commit vervolgens `data/`.

Elke `verwerk` bekijkt de open wachtrij-items opnieuw tegen de aliassen en de catalogus. Wat nu wel herkend wordt, komt in de dienst te staan, ook als het een oude dienst is; zo werkt een besluit door naar andere diensten met dezelfde regel. Werk een grote wachtrij in porties af: een reeks besluiten invullen, `verwerk`, en verder met wat overblijft.

Voorstellen die op een bundelverwijzing berusten (bijvoorbeeld "NLB 216" dat nog niet in de catalogus staat) zijn eenduidig en kun je in een keer overnemen:

```bash
.venv/bin/liturgiestatistiek verwerk --accepteer-referenties
```

Om te zien wat de extractie en ontleding van een PDF maken:

```bash
.venv/bin/liturgiestatistiek toon "archief/20260920 Eredienst Westerkerk.pdf"
```

## Website

De website leest `site/data/dataset.json` en doet alle tellingen in de browser. Lokaal bekijken:

```bash
.venv/bin/liturgiestatistiek publiceer
```

```bash
python3 -m http.server 8765 --directory site
```

Daarna staat de site op http://localhost:8765. Op GitHub bouwt de workflow in `.github/workflows/publiceer.yml` de dataset bij elke push naar `main` en zet `site/` op GitHub Pages. Eenmalig instellen: in de repository onder Settings, Pages, de bron op "GitHub Actions" zetten.

Browsers houden `index.html`, `app.js` en `stijl.css` een tijd in hun cache; GitHub Pages staat tien minuten toe. Om te voorkomen dat iemand na een nieuwe publicatie nog de oude app ziet, zet `publiceer` een versie (een hash over die drie bestanden) in `dataset.json`, dat altijd vers wordt opgehaald. Wijkt die af van de versie die de browser het laatst laadde, dan haalt de app de drie bestanden langs de cache opnieuw op en herlaadt de pagina een keer. Alleen nieuwe data geeft geen herlaadbeurt. Lokaal werkt het net zo, mits je na een wijziging aan de site opnieuw `publiceer` draait.

De dashboardblokken tonen hun criterium in de kopregel; wie de drempels aanpast, krijgt die in de eigen browser bewaard. De pagina "Over" legt de criteria uit en linkt naar de CSV. De voettekst noemt de begindatum van de gegevens, omdat "voor het eerst" en "nooit" altijd relatief zijn aan die datum.

## Catalogus onderhouden

Elk lied in `data/catalogus/*.yaml` heeft een `id`, `titel`, en optioneel `referenties` (bundel en nummer), `artiest` (alleen informatief), `eerste_regel`, `aliassen` (andere titels), `categorieen`, `taal`, `status` (`blacklist` of `favoriet`) en `opmerking`. Een lied hoort in het bestand van de bundel van zijn eerste verwijzing; de verwerking zet nieuwe liederen daar zelf neer. Verhuizen tussen bestanden is knippen en plakken, het id blijft gelijk.

De ontleding van liedregels is bewust ruim gehouden: bundel plus nummer wordt precies herkend, de rest van de regel wordt grof in fragmenten geknipt en tolerant met de catalogus vergeleken. Een enkele misser is acceptabel, want elk besluit in de wachtrij wordt een alias die het de volgende keer in een keer goed doet. Staat hetzelfde lied twee keer in de catalogus (bijvoorbeeld als Sela-lied en als Opwekkingsnummer), voeg dan de referenties en aliassen samen onder een id en verwijder de ander; de verwerking meldt aliassen die naar een verdwenen id wijzen.

Noemt de liturgie een bundelnummer dat nog niet in de catalogus staat terwijl de titel sterk lijkt op een bestaand lied, dan wordt dat niet stilzwijgend samengevoegd: het wachtrij-item krijgt een `twijfel`-regel en `--accepteer-referenties` slaat het over. Jij kiest dan `lied: <bestaand id>` (zelfde lied in een andere bundel; het nummer wordt dan als verwijzing aan dat lied toegevoegd) of `accepteer: true` (een ander lied met dezelfde titel).

### Aanvullen uit kerkliedwiki en sela.nl

De inhoudsopgaven van de grote bundels staan in `import/kerkliedwiki/`. Ophalen gaat met `importeer-kerkliedwiki` (tien seconden tussen verzoeken; de ruwe pagina's worden bewaard in `.tmp/kerkliedwiki-ruw/`, `--vers` haalt ze opnieuw op). Daarna vult `vul-catalogus` de catalogus aan:

```bash
.venv/bin/liturgiestatistiek vul-catalogus
```

Ontbrekende nummers worden nieuwe liederen met `herkomst` (`kerkliedwiki`, `sela.nl` of `psalm` voor DNP en PvN 1 t/m 150). Bestaande liederen houden hun titel en krijgen de bronnaam als alias, de kerkliedwiki-pagina en de rubriek; alleen een plaatshouder-titel als "Liedboek 2013 152" wordt vervangen. Het commando is herhaalbaar en meldt nummers waarvan onze titel sterk afwijkt van de bron (daar verandert het niets) en nummers die bij meer dan een lied staan.

Een lied met `herkomst` dat nog nooit gezongen is, wordt op bundelnummer gewoon herkend, maar op titel alleen als kandidaat in de wachtrij; bevestig met `lied: <id>`. Zo leveren duizenden ongezongen liederen geen verkeerde automatische koppelingen op.

### Samenvoegen van hetzelfde lied in verschillende bundels

```bash
.venv/bin/liturgiestatistiek samenvoegen
```

schrijft voorstellen naar `werk/samenvoegen.yaml`, in twee delen. `kerkliedwiki`: liederen met dezelfde kerkliedwiki-pagina (ook psalmen: een Liedboek- en een Kerkboekpsalm zijn alleen samen als kerkliedwiki ze aan dezelfde tekst koppelt); die staan standaard op `accepteer: true`. `titel`: een lied zonder bundelnummer (Sela, SvG, een losse artiest) met precies dezelfde titel als een bundellied; daar beslis je zelf. Per voorstel staat het `doel` (het id dat blijft, standaard uit de bovenste bundel van `bundels.yaml`) en de liederen met bundel en aantal keer gezongen. Je mag het doel veranderen en liederen uit de lijst halen. `negeer: true` onthoudt dat de groep niet samen moet; zo'n voorstel komt pas terug als er een lied bij de groep komt. Het commando is herhaalbaar en laat besluiten staan.

## Tests

```bash
.venv/bin/pytest
```

De tests op de hele verwerking gebruiken de PDF's in `archief/` en worden overgeslagen als die map leeg is. Een van die tests controleert dat geen woord uit de persoonsvelden van de PDF's in `data/` terechtkomt.
