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
| `scripts/kamer/import_dossiers.py` | Status van het dossier, datum van de wet en Belgisch Staatsblad (fiche op dekamer.be) |
| `data/themas.json` | Gemeenschappelijke themalijst (concept, ter controle) |
| `scripts/ai/samenvattingen.py` | AI-samenvatting en thema's per wet en decreet (Claude Haiku, Batch API) |
| `.github/workflows/samenvattingen.yml` | Start de samenvattingen op GitHub (geheim `ANTHROPIC_API_KEY` nodig) |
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
python3 scripts/kamer/import_dossiers.py 54 55 56
python3 scripts/export_xlsx.py
```

Vereist: Python 3.10+, `openpyxl`, `pdftotext` (poppler-utils).

## Bronnen

- Vlaams Parlement: open-data-API `ws.vlpar.be/e/opendata` (JSON met `Accept: application/json`).
- Kamer: dekamer.be (ledenlijsten, cv's, integrale verslagen). Geen API; vraagt een browser-User-Agent.

## Stand (25 december 2026)

- Vlaams Parlement 2014–2026: 1.263 eindstemmingen over decreten (2014–2019: 542, 2019–2024: 557, 2024–2029: 164 tot
  17 december 2026), 133.725 stemmen. Bij elke stemming klopt het aantal stemmen per lid met de totalen.
- Kamer: 388 leden, 551 periodes (lid × legislatuur × partij), legislaturen 54–56.
- Kamer, eindstemmingen van november 2014 tot 17 december 2026: 2.422 (legislatuur 54: 1.047, 55: 1.021,
  56: 354), met 323.655 stemmen per lid. Bij 2.404 eindstemmingen (99,3 %) klopt het aantal namen precies met
  de uitslag (soms via de tweede pdf-versie ipNNNx.pdf of een naamstemming met een verschoven nummer); de andere staan in `exports/kamer_eindstemmingen_2014-2026.xlsx`, blad "Te controleren".
- Status en Staatsblad (fiche van het dossier op dekamer.be): 2.191 van de 2.317 aangenomen wetten hebben een datum
  in het Belgisch Staatsblad. De andere zijn vooral instemmingswetten met verdragen (worden vaak pas na de
  bekrachtiging gepubliceerd) en recente wetten. De link gaat naar de inhoudstafel van het Staatsblad van die dag.
- Eindstemming = naamstemming waarna de Kamer een wetsontwerp, wetsvoorstel, (ontwerp of voorstel van)
  bijzondere wet, naturalisatiewet of herziening van de Grondwet aanneemt of verwerpt.
- Ook mee, als aparte, minder belangrijke soort "Voorstel tot verwerping" (102): het voorstel van een commissie
  om een wetsvoorstel te verwerpen. Een stem "voor" is daar een stem vóór de verwerping, dus tegen het
  wetsvoorstel. De stemmen staan in de databank zoals ze zijn uitgebracht.
- Vallen weg: resoluties en voorstellen tot verwerping ervan, moties, het Reglement van de Kamer,
  onderzoekscommissies, verwerping van naturalisatiedossiers en verklaringen tot herziening.
