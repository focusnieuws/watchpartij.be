"""Leest de ledenlijsten en cv-pagina's van de Kamer (legislaturen 54-56).

Bron: dekamer.be
  - ledenlijst:  cvlist54.cfm?legis=NN&today=n   (alle leden die ooit zetelden)
  - cv per lid:  cvview54.cfm?key=NNNNN&lactivity=NN (sleutel blijft gelijk over legislaturen)

Resultaat: cache/kamer/cv_parsed.json met per lid en legislatuur:
naam, kieskring, partij volgens de cv (tussen haakjes) en fractie volgens de cv.
"""
import html
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import CACHE, fetch  # noqa: E402

BASE = "https://www.dekamer.be/kvvcr/showpage.cfm?section=/depute&language=nl&cfm="
LEGS = (54, 55, 56)
KIESKRINGEN = ("Antwerpen|Limburg|Oost-Vlaanderen|West-Vlaanderen|Vlaams-Brabant|Brussel-Hoofdstad|"
               "Waals-Brabant|Waals Brabant|Henegouwen|Luik|Luxemburg|Namen")


def decode(raw):
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def ledenlijst(leg):
    h = decode(fetch(BASE + f"cvlist54.cfm?legis={leg}&today=n", f"kamer/cvlist_{leg}.html"))
    rows = re.findall(r'cvview54\.cfm\?key=(\w+)&lactivity=%d">\s*<b>([^<]+)</b>' % leg, h)
    return {k: html.unescape(n).strip() for k, n in rows}


def cv_tekst(key, leg):
    h = decode(fetch(BASE + f"cvview54.cfm?key={key}&lactivity={leg}", f"kamer/cv/{key}_{leg}.html"))
    if "Request Rejected" in h:
        raise RuntimeError(f"Blokkeerpagina voor {key}/{leg}")
    m = re.search(r"CV\s*:\s*Zittingsperiode", h)
    if not m:
        return ""
    blok = h[m.start():m.start() + 4000]
    blok = blok.split('<div id="titre"')[0]
    blok = re.sub(r"<[^>]+>", "\n", blok)
    blok = html.unescape(blok)
    return re.sub(r"[ \t]+", " ", "\n".join(l.strip() for l in blok.split("\n") if l.strip()))


def parse(tekst):
    out = {"kieskring": None, "partij_cv": None, "fractie_cv": None}
    m = re.search(r"olksvertegenwoordiger\s*(?:[\"«][^\"»]*[\"»]\s*)?(?:\(([^)]*)\))?\s*voor de kieskring\s+(%s)" % KIESKRINGEN, tekst)
    if m:
        out["partij_cv"] = (m.group(1) or "").strip() or None
        out["kieskring"] = m.group(2).replace("Waals Brabant", "Waals-Brabant")
    m = re.search(r"Fractie\s*:\s*([^|\n]+)", tekst)
    if m:
        out["fractie_cv"] = m.group(1).strip().rstrip(".")
    else:
        m = re.search(r"Lid van de\s+(.+?)-fractie", tekst)
        if m:
            out["fractie_cv"] = m.group(1).strip()
    return out


def main():
    jobs, namen = [], {}
    for leg in LEGS:
        for key, naam in ledenlijst(leg).items():
            jobs.append((key, leg))
            namen[(key, leg)] = naam
    with ThreadPoolExecutor(6) as ex:
        teksten = list(ex.map(lambda j: cv_tekst(*j), jobs))
    res = []
    for (key, leg), t in zip(jobs, teksten):
        r = {"key": key, "legislatuur": leg, "naam": namen[(key, leg)]}
        r.update(parse(t))
        r["cv"] = t[:600]
        res.append(r)
    with open(os.path.join(CACHE, "kamer", "cv_parsed.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(f"{len(res)} lid-legislaturen, {len({r['key'] for r in res})} personen")


if __name__ == "__main__":
    main()
