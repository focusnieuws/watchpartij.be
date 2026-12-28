"""Vult voor elke Kamerstemming de status van het dossier, de datum van de wet en het Belgisch
Staatsblad aan, uit de fiche van het parlementair document op dekamer.be ("Wetgevend bestand").

Velden op de fiche: status (bv. "AANGENOMEN KAMER"), "Artikel Grondwet" (procedure),
"Datum wet", "Staatsblad datum", "Staatsblad nr.". Een numac staat er niet op; de link verwijst
naar de inhoudstafel van het Staatsblad van die dag.
Gebruik: python scripts/kamer/import_dossiers.py [legislatuur ...]
"""
import concurrent.futures as cf
import html
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import connect, fetch  # noqa: E402

FICHE = ("https://www.dekamer.be/kvvcr/showpage.cfm?section=/flwb&language=nl&cfm=/site/wwwcfm/flwb/"
         "flwbn.cfm?legislist=legisnr&dossierID={nr:04d}&legislat={leg}")
STAATSBLAD = "https://www.ejustice.just.fgov.be/cgi/summary.pl?language=nl&sum_date={datum}"


def tekst(raw):
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", "", raw.decode("cp1252", errors="replace"))
    t = html.unescape(re.sub(r"<[^>]+>", "\n", t)).replace("\xa0", " ")
    return re.sub(r"\s*\n\s*", "\n", t)


def veld(t, naam):
    m = re.search(r"\n" + re.escape(naam) + r"\n([^\n]+)\n", t)
    return m.group(1).strip() if m else None


def iso(d):
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", d or "")
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None


def fiche(leg, nr):
    raw = fetch(FICHE.format(nr=nr, leg=leg), f"kamer/flwb/{leg}/{nr:04d}.html")
    t = tekst(raw)
    m = re.search(r"\nVolledige Fiche\n([A-Z][A-Z ]+)\n", t)
    status = m.group(1).strip() if m else None
    if not status:  # bv. naturalisaties: alleen "Status / 16 AANGENOMEN" bij het hoofddocument
        s = veld(t, "Status")
        status = re.sub(r"^\d+\s+", "", s) + " KAMER" if s else None
    return {
        "status": status,
        "procedure": veld(t, "Artikel Grondwet"),
        "wet_datum": iso(veld(t, "Datum wet")),
        "staatsblad_datum": iso(veld(t, "Staatsblad datum")),
        "staatsblad_nr": veld(t, "Staatsblad nr."),
    }


def main():
    legs = [str(x) for x in sys.argv[1:]] or ["54", "55", "56"]
    con = connect()
    kolommen = {r[1] for r in con.execute("PRAGMA table_info(stemming)")}
    for k in ("procedure", "wet_datum"):
        if k not in kolommen:
            con.execute(f"ALTER TABLE stemming ADD COLUMN {k} TEXT")
    for leg in legs:
        docs = sorted({int(r[0].split("K")[1]) for r in con.execute(
            "SELECT documentnummer FROM stemming WHERE parlement='kamer' AND legislatuur=?", (leg,))})
        with cf.ThreadPoolExecutor(6) as ex:
            res = dict(zip(docs, ex.map(lambda n: fiche(int(leg), n), docs)))
        met_sb = 0
        for nr, f in res.items():
            url = STAATSBLAD.format(datum=f["staatsblad_datum"]) if f["staatsblad_datum"] else None
            met_sb += bool(url)
            con.execute(
                "UPDATE stemming SET status=?, procedure=?, wet_datum=?, staatsblad_datum=?, staatsblad_url=? "
                "WHERE parlement='kamer' AND legislatuur=? AND documentnummer=?",
                (f["status"], f["procedure"], f["wet_datum"], f["staatsblad_datum"], url,
                 leg, f"{leg}K{nr:04d}"))
        con.commit()
        statussen = {}
        for f in res.values():
            statussen[f["status"]] = statussen.get(f["status"], 0) + 1
        print(f"Legislatuur {leg}: {len(docs)} dossiers, {met_sb} met Staatsblad. Status: {statussen}", flush=True)


if __name__ == "__main__":
    main()
