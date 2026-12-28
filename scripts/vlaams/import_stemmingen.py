"""Import van de eindstemmingen over decreten in het Vlaams Parlement.

Werkwijze (open-data-API ws.vlpar.be/e/opendata, JSON via Accept-header):
  1. lijst van plenaire vergaderingen in de legislatuur
  2. per vergadering de details -> parlementaire initiatieven in de journaallijnen
  3. per initiatief waarvan het objecttype 'decreet' bevat: /pi/<id>
     -> 'journaallijn-stemmingen' bevat de plenaire stemming en elke stem per lid.

Gebruik:  python scripts/vlaams/import_stemmingen.py [legislatuur-id ...]
          (standaard 17 = 2024-2029; 16 = 2019-2024; 13 = 2014-2019)
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import connect, fetch, load_partijen  # noqa: E402

API = "https://ws.vlpar.be/e/opendata"
JSON = "application/json"
STEM = {"stemming-voor": "voor", "stemming-tegen": "tegen", "stemming-onthouding": "onthouding"}


def get(path, cache, refresh=False):
    return json.loads(fetch(API + path, "vlaams/" + cache, accept=JSON, refresh=refresh))


def ddmmyyyy(iso):
    return datetime.fromisoformat(iso[:10]).strftime("%d%m%Y")


def import_legislatuur(con, leg_id, fractie_map):
    legs = get("/leg/alle", "leg_alle.json", refresh=True)["items"]
    leg = next(x["legislatuur"] for x in legs if x["legislatuur"]["id"] == leg_id)
    naam = leg["naam"]
    van = leg["start-legislatuur"]
    tot = min(leg["eind-legislatuur"][:10], date.today().isoformat())
    lijst = get(f"/verg/vorige?type=plen&dagen=999999&limiet=999999"
                f"&datumvan={ddmmyyyy(van)}&datumtot={ddmmyyyy(tot)}",
                f"verg_lijst_{leg_id}.json", refresh=True)
    verg_ids = [x["vergadering"]["id"] for x in lijst["items"]]

    with ThreadPoolExecutor(8) as ex:
        vergs = list(ex.map(lambda i: get(f"/verg/{i}", f"verg/{i}.json"), verg_ids))

    pi_ids = set()
    for v in vergs:
        for jl in v["vergadering"].get("journaallijn", []):
            for pi in jl.get("parlementair-initiatief", []):
                if "decreet" in pi["objecttype"]["naam"].lower():
                    pi_ids.add(pi["id"])

    with ThreadPoolExecutor(8) as ex:
        pis = list(ex.map(lambda i: get(f"/pi/{i}", f"pi/{i}.json"), sorted(pi_ids)))

    onbekend = set()
    n_stemmingen = n_stemmen = 0
    for d in pis:
        js = d.get("journaallijn-stemmingen")
        if not js or not js.get("stemming"):
            continue  # (nog) geen plenaire eindstemming
        s = js["stemming"][0]
        sid = f"vp:{d['id']}"
        datum = js["journaalLijn"]["datum"][:10]
        sb = (d.get("staatsblad") or [{}])[0]
        status = "; ".join(x["status"] for x in d.get("status", []))
        con.execute("DELETE FROM stem WHERE stemming_id = ?", (sid,))
        con.execute("DELETE FROM stemming_thema WHERE stemming_id = ?", (sid,))
        con.execute(
            "INSERT OR REPLACE INTO stemming(id, parlement, legislatuur, datum, soort, documentnummer, titel, materie, "
            "aangenomen, aantal_voor, aantal_tegen, aantal_onthouding, status, staatsblad_datum, staatsblad_numac, "
            "staatsblad_url, tekst_url, bron_url) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, "vlaams", naam, datum, d["objecttype"]["naam"],
             f"{d.get('nummer')} ({d.get('zittingsjaar')})", d.get("titel"),
             s.get("materie"), int(bool(s.get("aangenomen"))),
             s.get("aantal-voor"), s.get("aantal-tegen"), s.get("aantal-onthouding"),
             status, (sb.get("publicatieDatum") or "")[:10] or None,
             sb.get("referentieNr") or d.get("numac"), sb.get("url"),
             d.get("filewebpath"), f"{API}/pi/{d['id']}"))
        for t in d.get("thema", []):
            con.execute("INSERT OR IGNORE INTO stemming_thema VALUES (?,?)", (sid, t))
        geteld = 0
        for key, stem in STEM.items():
            for x in s.get(key, []):
                p = x["persoon"]
                lid = f"vp:{p['id']}"
                con.execute(
                    "INSERT OR REPLACE INTO lid(id, parlement, bron_id, voornaam, achternaam, foto_url)"
                    " VALUES (?,?,?,?,?,?)",
                    (lid, "vlaams", str(p["id"]), p.get("voornaam"), p.get("naam"), p.get("fotowebpath")))
                fractie = (p.get("fractie") or {}).get("naam")
                if fractie not in fractie_map:
                    onbekend.add(fractie)
                con.execute("INSERT INTO stem VALUES (?,?,?,?,?)",
                            (sid, lid, stem, fractie_map.get(fractie), fractie))
                geteld += 1
        if geteld != s.get("aantal-totaal"):
            print(f"  LET OP: {sid} totaal {s.get('aantal-totaal')} maar {geteld} stemmen per lid")
        n_stemmingen += 1
        n_stemmen += geteld
    con.commit()
    print(f"Legislatuur {naam}: {len(verg_ids)} plenaire vergaderingen, "
          f"{len(pi_ids)} decreet-initiatieven, {n_stemmingen} eindstemmingen, {n_stemmen} stemmen")
    if onbekend:
        print("  Onbekende fracties (voeg toe aan data/partijen.json):", onbekend)


def main():
    legs = [int(a) for a in sys.argv[1:]] or [17]
    fractie_map = load_partijen()["fractie_vlaams"]
    con = connect()
    for leg in legs:
        import_legislatuur(con, leg, fractie_map)


if __name__ == "__main__":
    main()
