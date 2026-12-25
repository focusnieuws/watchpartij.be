"""Bouwt de ledenlijst van de Kamer met partij per periode (legislaturen 54-56).

Invoer:  cache/kamer/cv_parsed.json (zie parse_cv.py), data/kamer_wijzigingen.json
Uitvoer: tabellen lid en lid_partij in data/watchpartij.sqlite

Regels (projectoverzicht):
  - partij uit de cv (tussen haakjes), anders uit de fractie;
  - Groen/Ecolo uit de kieskring (Vlaams = Groen, Waals = Ecolo), in Brussel uit de taalgroep;
  - fractiewissels en onafhankelijken uit data/kamer_wijzigingen.json;
  - onafhankelijken: partij NULL.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import CACHE, ROOT, connect  # noqa: E402

VLAAMS = {"Antwerpen", "Limburg", "Oost-Vlaanderen", "West-Vlaanderen", "Vlaams-Brabant"}
WAALS = {"Waals-Brabant", "Henegouwen", "Luik", "Luxemburg", "Namen"}

PARTIJ = {
    "n-va": "nva", "vb": "vb", "vlaams belang": "vb", "vooruit": "vooruit", "sp.a": "vooruit",
    "cd&v": "cdv", "open vld": "anders", "anders": "anders", "anders.": "anders",
    "pvda": "pvda", "ptb": "pvda", "ptb-go!": "pvda", "ptb*pvda": "pvda", "pvda-ptb": "pvda",
    "ps": "ps", "mr": "mr", "cdh": "lesengages", "les engagés": "lesengages",
    "défi": "defi", "defi": "defi", "fdf": "defi", "pp": "pp",
    "groen": "groen", "ecolo": "ecolo", "ecolo-groen": "groen/ecolo",
}


def normaliseer(s):
    if not s:
        return None
    s = re.sub(r"\(voorzitter\)", "", s).strip().lower()
    return PARTIJ.get(s)


def splits_naam(naam):
    """'Van der Straeten Tinne' -> ('Tinne', 'Van der Straeten'): voornaam = laatste woord,
    tenzij het laatste woord met een kleine letter begint."""
    delen = naam.split()
    return delen[-1], " ".join(delen[:-1])


def main():
    with open(os.path.join(CACHE, "kamer", "cv_parsed.json"), encoding="utf-8") as f:
        cvs = json.load(f)
    with open(os.path.join(ROOT, "data", "kamer_wijzigingen.json"), encoding="utf-8") as f:
        w = json.load(f)
    legs = w["legislaturen"]
    brussel_groen = {k for k in w["taalgroep_brussel_groen"] if not k.startswith("_")}
    wissels = {(x["key"], x["legislatuur"]): x for x in w["fractiewissels"]}
    zonder_fractie = {k: v["partij"] for k, v in w["partij_zonder_fractie"].items() if not k.startswith("_")}

    con = connect()
    con.execute("DELETE FROM lid_partij WHERE lid_id LIKE 'kamer:%'")
    problemen, n_periodes = [], 0
    for r in cvs:
        key, leg = r["key"], r["legislatuur"]
        lid = f"kamer:{key}"
        voornaam, achternaam = splits_naam(r["naam"])
        con.execute("INSERT OR REPLACE INTO lid(id, parlement, bron_id, voornaam, achternaam, foto_url)"
                    " VALUES (?,?,?,?,?,?)", (lid, "kamer", key, voornaam, achternaam, None))
        lv = legs[str(leg)]
        if (key, leg) in wissels:
            per = wissels[(key, leg)]["periodes"]
            for i, p in enumerate(per):
                tot = per[i + 1]["van"] if i + 1 < len(per) else lv["tot"]
                con.execute("INSERT INTO lid_partij VALUES (?,?,?,?,?,?)",
                            (lid, str(leg), p["partij"], p["fractie"], p["van"], tot))
                n_periodes += 1
            continue
        fractie = re.sub(r"\s*\(voorzitter\)", "", r["fractie_cv"] or "") or None
        if fractie and len(fractie) > 30:  # parsefout in de cv-tekst
            fractie = None
        partij = normaliseer(r["partij_cv"]) or normaliseer(fractie) or zonder_fractie.get(key)
        if partij in ("groen", "ecolo", "groen/ecolo"):
            if key in brussel_groen:
                partij = "groen"
            elif r["kieskring"] in VLAAMS:
                partij = "groen"
            elif r["kieskring"] in WAALS or r["kieskring"] == "Brussel-Hoofdstad":
                partij = "ecolo"
            else:
                problemen.append((key, leg, r["naam"], "geen kieskring voor Groen/Ecolo"))
        if partij is None:
            problemen.append((key, leg, r["naam"], f"geen partij: {r['partij_cv']} / {r['fractie_cv']}"))
        con.execute("INSERT INTO lid_partij VALUES (?,?,?,?,?,?)",
                    (lid, str(leg), partij, fractie or r["partij_cv"], lv["van"], lv["tot"]))
        n_periodes += 1
    con.commit()
    n_personen = con.execute("SELECT COUNT(*) FROM lid WHERE parlement='kamer'").fetchone()[0]
    print(f"Kamer: {n_personen} personen, {n_periodes} periodes")
    for p in problemen:
        print("  PROBLEEM:", p)


if __name__ == "__main__":
    main()
