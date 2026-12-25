"""Toetst de ledenlijst aan de naamstemmingen in de HTML-verslagen van legislatuur 56.

Elke naam in "Detail van de naamstemmingen" moet aan precies één lid van de
legislatuur koppelen, en het aantal namen moet gelijk zijn aan het opgegeven aantal.
Gebruik: python scripts/kamer/toets_namen.py [eerste_verslag] [laatste_verslag]
"""
import collections
import html
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import connect, fetch  # noqa: E402

LEDEN = {}
KOP = re.compile(r"Naamstemming\s*-\s*Vote nominatif\s*:\s*(\d+)")
STEM = re.compile(r"\n(Ja|Nee|Onthoudingen)\n(\d+)\n(?:Oui|Non|Abstentions)(?=\n)")


def norm(s):
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z]", "", s.lower())


def tekst(n):
    raw = fetch(f"https://www.dekamer.be/doc/PCRI/html/56/ip{n:03d}x.html",
                f"kamer/pcri/56/ip{n:03d}x.html")
    h = raw.decode("cp1252", errors="replace")
    h = re.sub(r"(?is)<(script|style)\b.*?</\1>", "", h)
    t = re.sub(r"<[^>]+>", "\n", h)
    t = html.unescape(t).replace("\xa0", " ")
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n", t)


def aantal_namen(regels):
    return len([x for x in " ".join(regels).split(",") if x.strip()])


def half_afgebroken(regels):
    """Is de laatste naam over twee regels afgebroken (bv. 'Van' + 'Lysebettens Jeroen')?"""
    laatste = regels[-1].split(",")[-1].split()
    if LEDEN and norm(" ".join(laatste)) not in LEDEN:
        return True
    return len(laatste) < 2 or laatste[-1] in {"Van", "van", "den", "der", "De", "de", "Vander", "Di", "Le", "La"}


def stemmingen(t):
    koppen = list(KOP.finditer(t))
    for i, k in enumerate(koppen):
        eind = koppen[i + 1].start() if i + 1 < len(koppen) else len(t)
        blok = t[k.end():eind]
        delen = list(STEM.finditer("\n" + blok))
        for j, d in enumerate(delen):
            b = d.end()
            e = delen[j + 1].start() if j + 1 < len(delen) else len("\n" + blok)
            regels = [r.strip() for r in ("\n" + blok)[b:e].split("\n") if r.strip()]
            gekozen = []
            for r in regels:
                if r.startswith("Naamstemming") or (aantal_namen(gekozen) >= int(d.group(2))
                                                    and gekozen and not gekozen[-1].endswith(",")
                                                    and not half_afgebroken(gekozen)):
                    break
                gekozen.append(r)
            namen = [x.strip() for x in " ".join(gekozen).split(",") if x.strip()]
            yield int(k.group(1)), d.group(1), int(d.group(2)), namen


def main():
    eerste = int(sys.argv[1]) if len(sys.argv) > 1 else 47
    laatste = int(sys.argv[2]) if len(sys.argv) > 2 else 200
    con = connect()
    leden = LEDEN
    for lid, vn, an in con.execute(
            "SELECT DISTINCT l.id, l.voornaam, l.achternaam FROM lid l JOIN lid_partij p ON p.lid_id=l.id "
            "WHERE p.legislatuur='56'"):
        leden.setdefault(norm(f"{an} {vn}"), set()).add(lid)
        leden.setdefault(norm(f"{vn} {an}"), set()).add(lid)  # soms "Voornaam Achternaam" in de bron
    n_stem = n_namen = 0
    fout_aantal, onbekend, dubbel = [], collections.Counter(), collections.Counter()
    for n in range(eerste, laatste + 1):
        try:
            t = tekst(n)
        except RuntimeError:
            continue
        for nr, soort, aantal, namen in stemmingen(t):
            n_stem += soort == "Ja"
            if len(namen) != aantal:
                fout_aantal.append((n, nr, soort, aantal, len(namen)))
            for nm in namen:
                n_namen += 1
                hits = leden.get(norm(nm), set())
                if not hits:
                    onbekend[nm] += 1
                elif len(hits) > 1:
                    dubbel[nm] += 1
    print(f"Verslagen {eerste}-{laatste}: {n_stem} naamstemmingen, {n_namen} namen")
    print(f"  aantal klopt niet: {len(fout_aantal)}", fout_aantal[:10])
    print(f"  onbekende namen: {sum(onbekend.values())}", onbekend.most_common(15))
    print(f"  dubbelzinnig: {sum(dubbel.values())}", dubbel.most_common(5))


if __name__ == "__main__":
    main()
