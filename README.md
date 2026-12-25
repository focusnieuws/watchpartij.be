# Watchpartij.be

Hoe stemden de Belgische partijen en parlementsleden over elke wet en elk decreet?
Deze repository bevat de code en de data achter Watchpartij.be: eindstemmingen in de
Kamer van volksvertegenwoordigers en het Vlaams Parlement, legislaturen 2014–2029.

Werk in uitvoering. De afspraken over inhoud, datamodel en bronnen staan in de
projectnotities (projectoverzicht, aandachtsscore, kiesbeloften).

## Inhoud

| Map / bestand | Wat |
|---|---|
| `schema.sql` | Databankschema (SQLite): partijen, leden, stemmingen, stemmen |
| `data/partijen.json` | Doorlopende partijen en hun namen per periode (sp.a → Vooruit, Open Vld → Anders, ...) |
| `data/kamer_wijzigingen.json` | Handmatige aanvullingen voor de Kamer: fractiewissels, Groen/Ecolo in Brussel, partij zonder fractie |
| `data/watchpartij.sqlite` | De databank zelf |
| `exports/` | Excel-overzichten om na te kijken |
| `scripts/vlaams/import_stemmingen.py` | Eindstemmingen over decreten uit de open-data-API van het Vlaams Parlement |
| `scripts/kamer/parse_cv.py` | Ledenlijsten en cv's van de Kamer (legislaturen 54–56) |
| `scripts/kamer/build_leden.py` | Ledenlijst Kamer met partij per periode |
| `scripts/kamer/toets_namen.py` | Toets van de ledenlijst aan de naamstemmingen in de verslagen |
| `scripts/kamer/download_verslagen.py` | Integrale verslagen van de Kamer ophalen (HTML, en pdf waar de naamstemmingen in een bijlage staan) |
| `scripts/kamer/verslag.py` | Leest stemmingen, uitslagen, agendapunten en naamstemmingen uit een verslag |
| `scripts/kamer/import_stemmingen.py` | Eindstemmingen over wetten in de Kamer, met de stem van elk lid |
| `data/kamer_naamvarianten.json` | Namen in de naamstemmingen die afwijken van de ledenlijst |
| `scripts/export_xlsx.py` | Excel-overzichten |

Ruwe downloads komen in `cache/` en staan niet in de repository; de scripts halen ze opnieuw op.

## Opnieuw opbouwen

```bash
python3 scripts/vlaams/import_stemmingen.py 17     # 17 = 2024-2029, 16 = 2019-2024, 13 = 2014-2019
python3 scripts/kamer/parse_cv.py
python3 scripts/kamer/build_leden.py
python3 scripts/kamer/toets_namen.py 47 999        # legislatuur 56, HTML-verslagen
python3 scripts/kamer/download_verslagen.py 54 55 56
python3 scripts/kamer/import_stemmingen.py 54 55 56 # verslag in exports/kamer_controle.txt
python3 scripts/export_xlsx.py
```

Vereist: Python 3.10+, `openpyxl`, `pdftotext` (poppler-utils).

## Bronnen

- Vlaams Parlement: open-data-API `ws.vlpar.be/e/opendata` (JSON met `Accept: application/json`).
- Kamer: dekamer.be (ledenlijsten, cv's, integrale verslagen). Geen API; vraagt een browser-User-Agent.

## Stand (25 december 2026)

- Vlaams Parlement 2024–2029: 156 eindstemmingen over decreten, 17.409 stemmen, 133 leden.
- Kamer: 388 leden, 551 periodes (lid × legislatuur × partij), legislaturen 54–56.
- Kamer, eindstemmingen over wetten van november 2014 tot 17 december 2026: 2.328 (legislatuur 54: 1.023,
  55: 971, 56: 334), met 309.483 stemmen per lid. Bij 2.299 eindstemmingen (98,8 %) klopt het aantal namen
  precies met de uitslag; de andere staan in `exports/kamer_eindstemmingen_2014-2026.xlsx`, blad "Te controleren".
- Eindstemming = naamstemming waarna de Kamer een wetsontwerp, wetsvoorstel, (ontwerp of voorstel van)
  bijzondere wet, naturalisatiewet of herziening van de Grondwet aanneemt of verwerpt. Resoluties, moties,
  voorstellen tot verwerping, het Reglement van de Kamer en verklaringen tot herziening vallen weg.
