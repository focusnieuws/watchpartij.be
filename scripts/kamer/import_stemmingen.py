"""Importeert de eindstemmingen over wetten in de Kamer (legislaturen 54-56).

Invoer:  cache/kamer/pcri/<leg>/ipNNNx.html en cache/kamer/pcri_pdf/<leg>/ipNNN.pdf
         (zie download_verslagen.py), de ledenlijst in de databank (build_leden.py),
         data/kamer_naamvarianten.json
Uitvoer: tabellen stemming en stem (parlement = 'kamer'); een verslag in
         exports/kamer_controle.txt

Eindstemming = een naamstemming waarna "Bijgevolg neemt de Kamer het wetsontwerp /
wetsvoorstel / ontwerp of voorstel van bijzondere wet / ... aan" volgt, bij een
agendapunt dat over een wet gaat. Ook het voorstel van een commissie om een wetsvoorstel
te verwerpen telt mee, als aparte soort "Voorstel tot verwerping" (minder belangrijk).
Let op: daar betekent een stem "voor" een stem vóór de verwerping, dus tegen het
wetsvoorstel; de stemmen worden opgeslagen zoals ze zijn uitgebracht, "aangenomen" = de
verwerping is aangenomen. Stemmingen over amendementen, artikelen, moties, resoluties en
de agenda vallen weg.
Gebruik: python scripts/kamer/import_stemmingen.py [legislatuur ...]
"""
import collections
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CACHE, ROOT, connect  # noqa: E402
import verslag  # noqa: E402

EIND = re.compile(r"^(neemt de Kamer|verwerpt de Kamer) (het|de) (wetsontwerp|wetsvoorstel|ontwerp van bijzondere wet|"
                  r"voorstel van bijzondere wet|voorstel van naturalisatiewet|voorstel|ontwerp)\b", re.I)


def norm(s):
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z]", "", s.lower())


def leden_index(con, leg, varianten):
    idx = collections.defaultdict(set)
    for lid, vn, an in con.execute(
            "SELECT DISTINCT l.id, l.voornaam, l.achternaam FROM lid l JOIN lid_partij p ON p.lid_id=l.id "
            "WHERE p.legislatuur=?", (str(leg),)):
        idx[norm(f"{an} {vn}")].add(lid)
        idx[norm(f"{vn} {an}")].add(lid)
    for naam, lid in varianten.get(str(leg), {}).items():
        if not naam.startswith("_"):
            idx[norm(naam)] = {lid}
    return idx


def partij_op(con, lid, leg, datum):
    r = con.execute("SELECT partij_id, fractie FROM lid_partij WHERE lid_id=? AND legislatuur=? "
                    "AND van<=? AND (tot IS NULL OR ?<tot) ORDER BY van DESC LIMIT 1",
                    (lid, str(leg), datum, datum)).fetchone()
    return r if r else (None, None)


def tekst_url(leg, doc):
    if not doc:
        return None
    nr, volg = doc.split("/")
    return f"https://www.dekamer.be/FLWB/PDF/{leg}/{int(nr):04d}/{leg}K{int(nr):04d}{int(volg):03d}.pdf"


def schone_titel(titel):
    titel = re.sub(r"^Geheel\s+van\s+(het|de)\s+(zoals\s+gewijzigde?\s+)?", "", titel)
    return titel[:1].upper() + titel[1:]


def herschik(ns, tot, waar, log):
    """Soms zet het detail van de naamstemming een groep onder de verkeerde soort (bv. 27 namen
    onder 'onthoudingen' terwijl de uitslag 27 tegenstemmers en 0 onthoudingen meldt). Als de
    lijsten precies de aantallen van de uitslag hebben, maar in een andere volgorde, volgen we
    de uitslag en noteren we het."""
    soorten = ("voor", "tegen", "onthouding")
    lengtes = [len(ns.get(x, (0, []))[1]) for x in soorten]
    if lengtes == list(tot) or sorted(lengtes) != sorted(tot) or len(set(tot)) != 3:
        return ns
    nieuw = {}
    for x, verwacht in zip(soorten, tot):
        bron = soorten[lengtes.index(verwacht)]
        nieuw[x] = (verwacht, ns.get(bron, (0, []))[1])
    log.append(f"{waar}: soorten in het detail wijken af van de uitslag; uitslag gevolgd "
               f"(detail {dict(zip(soorten, lengtes))}, uitslag {dict(zip(soorten, tot))})")
    return nieuw


def herstel_komma(lijst, idx):
    """Soms staat er een komma midden in een naam ('Verhaert, Marianne'): voeg twee stukken
    samen als ze los niet, maar samen wel een lid zijn."""
    uit, i = [], 0
    while i < len(lijst):
        if i + 1 < len(lijst) and norm(lijst[i]) not in idx and norm(lijst[i + 1]) not in idx \
                and norm(lijst[i] + " " + lijst[i + 1]) in idx:
            uit.append(lijst[i] + " " + lijst[i + 1])
            i += 2
        else:
            uit.append(lijst[i])
            i += 1
    return uit


def lengtes(ns):
    return tuple(len(ns.get(x, (0, []))[1]) for x in ("voor", "tegen", "onthouding"))


def elders(ns, namen, tot, waar, log, nr=None):
    """Past de naamlijst met hetzelfde nummer niet bij de uitslag, dan zoeken we in hetzelfde verslag
    de naamstemming met exact die aantallen die het dichtst bij dat nummer ligt (de nummering in het
    verslag en in de bijlage loopt soms een of twee nummers uiteen). Bij gelijke afstand: niets."""
    if lengtes(ns) == tuple(tot):
        return ns
    kand = [k for k, x in namen.items() if lengtes(x) == tuple(tot)]
    if not kand:
        return ns
    if nr is not None:
        kand.sort(key=lambda k: abs(k - nr))
        if len(kand) > 1 and abs(kand[0] - nr) == abs(kand[1] - nr):
            return ns
        if abs(kand[0] - nr) > 3:
            return ns
    elif len(kand) != 1:
        return ns
    log.append(f"{waar}: naamlijst past niet bij de uitslag; naamstemming {kand[0]} heeft exact "
               f"dezelfde aantallen en is gebruikt")
    return namen[kand[0]]


def main():
    legs = [int(x) for x in sys.argv[1:]] or [54, 55, 56]
    with open(os.path.join(ROOT, "data", "kamer_naamvarianten.json"), encoding="utf-8") as f:
        varianten = json.load(f)
    con = connect()
    log = []
    for leg in legs:
        idx = leden_index(con, leg, varianten)
        con.execute("DELETE FROM stem WHERE stemming_id LIKE ?", (f"kamer:{leg}-%",))
        con.execute("DELETE FROM stemming WHERE id LIKE ?", (f"kamer:{leg}-%",))
        map_ = os.path.join(CACHE, "kamer", "pcri", str(leg))
        nummers = sorted(int(f[2:5]) for f in os.listdir(map_) if f.endswith("x.html"))
        n_eind = n_stem = 0
        onbekend, fout_aantal, overgeslagen = collections.Counter(), [], collections.Counter()
        for n in nummers:
            raw = open(os.path.join(map_, f"ip{n:03d}x.html"), "rb").read()
            if not verslag.heeft_stemmingen(raw):
                continue
            t = verslag.html_tekst(raw)
            datum = verslag.datum(t)
            alle = verslag.stemmingen(t)
            totalen = {}
            for s in alle:
                if s["totalen"]:
                    totalen.setdefault(s["nr"], s["totalen"])
            if verslag.naamstemmingen_in_pdf(leg, n):
                namen = verslag.namen_pdf(leg, n) or {}
            else:
                namen = verslag.namen_html(t, lambda x: norm(x) in idx)
            gezien = collections.Counter()
            alt = None
            for s in alle:
                u = s["uitslag"] or ""
                if not EIND.match(u):
                    continue
                if not (s["soort"] and s["titel_in_segment"]):
                    overgeslagen[re.sub(r"\d+", "N", u[:60])] += 1
                    continue
                tot = totalen.get(s["nr"])
                if not tot:
                    log.append(f"{leg}/{n} stemming {s['nr']}: geen totalen")
                    continue
                gezien[s["nr"]] += 1
                sid = f"kamer:{leg}-{n:03d}-{s['nr']}" + (f"-{gezien[s['nr']]}" if gezien[s["nr"]] > 1 else "")
                aangenomen = 0 if u.lower().startswith("verwerpt") else 1
                con.execute(
                    "INSERT INTO stemming(id, parlement, legislatuur, datum, soort, documentnummer, titel, "
                    "aangenomen, aantal_voor, aantal_tegen, aantal_onthouding, tekst_url, bron_url) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (sid, "kamer", str(leg), datum, s["soort"], f"{leg}K{int(s['doc']):04d}",
                     schone_titel(s["titel"]), aangenomen, *tot,
                     tekst_url(leg, s["aangenomen_doc"]),
                     f"https://www.dekamer.be/doc/PCRI/html/{leg}/ip{n:03d}x.html"))
                n_eind += 1
                ns = namen.get(s["nr"]) or {}
                ns = elders(ns, namen, tot, f"{leg}/{n} stemming {s['nr']}", log, s["nr"])
                if not ns:
                    log.append(f"{leg}/{n} stemming {s['nr']}: geen naamlijst")
                    continue
                if lengtes(ns) != tuple(tot) and verslag.naamstemmingen_in_pdf(leg, n):
                    if alt is None:
                        alt = verslag.namen_pdf(leg, n, "x") or {}
                    ns2 = elders(alt.get(s["nr"]) or {}, alt, tot, f"{leg}/{n} stemming {s['nr']} (ip{n:03d}x.pdf)",
                                 log, s["nr"])
                    if lengtes(ns2) == tuple(tot):
                        ns = ns2
                ns = herschik(ns, tot, f"{leg}/{n} stemming {s['nr']}", log)
                ns = elders(ns, namen, tot, f"{leg}/{n} stemming {s['nr']}", log, s["nr"])
                for stem, verwacht in zip(("voor", "tegen", "onthouding"), tot):
                    aantal, lijst = ns.get(stem, (0, []))
                    if len(lijst) > verwacht:
                        lijst = herstel_komma(lijst, idx)
                    if len(lijst) != verwacht:
                        # liever geen namen dan verkeerde namen: deze soort slaan we over
                        fout_aantal.append((n, s["nr"], stem, verwacht, aantal, len(lijst)))
                        continue
                    for nm in lijst:
                        hits = idx.get(norm(nm), set())
                        if len(hits) != 1:
                            onbekend[(nm, len(hits))] += 1
                            continue
                        lid = next(iter(hits))
                        partij, fractie = partij_op(con, lid, leg, datum)
                        con.execute("INSERT OR IGNORE INTO stem VALUES (?,?,?,?,?)",
                                    (sid, lid, stem, partij, fractie))
                        n_stem += 1
        con.commit()
        log.append(f"== Legislatuur {leg}: {n_eind} eindstemmingen, {n_stem} stemmen gekoppeld")
        log.append(f"   aantallen kloppen niet: {len(fout_aantal)} {fout_aantal[:20]}")
        log.append(f"   niet gekoppelde namen: {sum(onbekend.values())} {onbekend.most_common(40)}")
        log.append(f"   overgeslagen (geen wettitel in het agendapunt): {dict(overgeslagen)}")
        print("\n".join(log[-4:]), flush=True)
    os.makedirs(os.path.join(ROOT, "exports"), exist_ok=True)
    with open(os.path.join(ROOT, "exports", "kamer_controle.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(log) + "\n")


if __name__ == "__main__":
    main()
