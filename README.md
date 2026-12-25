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
| `scripts/export_xlsx.py` | Excel-overzichten |

Ruwe downloads komen in `cache/` en staan niet in de repository; de scripts halen ze opnieuw op.

## Opnieuw opbouwen

```bash
python3 scripts/vlaams/import_stemmingen.py 17     # 17 = 2024-2029, 16 = 2019-2024, 13 = 2014-2019
python3 scripts/kamer/parse_cv.py
python3 scripts/kamer/build_leden.py
python3 scripts/kamer/toets_namen.py 47 999        # legislatuur 56, HTML-verslagen
python3 scripts/export_xlsx.py
```

Vereist: Python 3.10+, `openpyxl`. Voor de Kamer later ook `pdftotext` (poppler-utils).

## Bronnen

- Vlaams Parlement: open-data-API `ws.vlpar.be/e/opendata` (JSON met `Accept: application/json`).
- Kamer: dekamer.be (ledenlijsten, cv's, integrale verslagen). Geen API; vraagt een browser-User-Agent.

## Stand (7 december 2026)

- Vlaams Parlement 2024–2029: 156 eindstemmingen over decreten, 17.409 stemmen, 133 leden.
- Kamer: 388 leden, 551 periodes (lid × legislatuur × partij), legislaturen 54–56.
  Getoetst aan alle 914 naamstemmingen in de verslagen 47–153 van legislatuur 56: elke naam koppelt aan precies één lid.
- Volgende stap: import van de eindstemmingen in de Kamer.
