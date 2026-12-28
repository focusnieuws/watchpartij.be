"""Leest de stemmingen uit een integraal verslag van de Kamer.

- stemmingen(): elke uitslag "(Stemming/vote N)" met totalen, uitslagzin, agendapunt en
  documentnummer (uit de HTML-versie);
- namen_html() / namen_pdf(): de naamstemmingen, per stemmingsnummer Ja/Nee/Onthoudingen.
"""
import html as htmlmod
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import CACHE  # noqa: E402

MAANDEN = {m: i for i, m in enumerate(
    "januari februari maart april mei juni juli augustus september oktober november december".split(), 1)}

# Soorten agendapunten die over een wet gaan (Nederlandse titel, begin van de regel).
WETSOORTEN = [
    (r"Ontwerp\s+van\s+bijzondere\s+wet", "Ontwerp van bijzondere wet"),
    (r"Voorstel\s+van\s+bijzondere\s+wet", "Voorstel van bijzondere wet"),
    (r"Ontwerp\s+van\s+(?:[\w-]+\s+)?[\w-]*wet\b", "Wetsontwerp"),  # programmawet, domaniale wet, ...
    (r"Ontwerp\s+van\s+(?:de\s+)?(?:algemene\s+uitgaven|rijksmiddelen|middelen)begroting", "Wetsontwerp"),
    (r"Wetsontwerp", "Wetsontwerp"),
    (r"Wetsvoorstel", "Wetsvoorstel"),
    (r"Voorstel\s+van\s+naturalisatiewet(?:ten)?", "Voorstel van naturalisatiewet"),
    (r"Voorstel\s+van\s+(?:[\w-]+\s+)?wet\b", "Wetsvoorstel"),     # interpretatieve wet
    (r"(?:Voorstel|Ontwerp)\s+(?:tot|van)\s+herziening\s+van", "Herziening van de Grondwet"),
]
TITEL = re.compile(
    r"(?m)^[ \t]*(?:\d{1,3}[ \t]*\n?[ \t]*)?(?:Geheel\s+van\s+(?:het|de)\s+(?:zoals\s+gewijzigde?\s+)?(?i:"
    + "|".join(p for p, _ in WETSOORTEN) + r")|(?:" + "|".join(p for p, _ in WETSOORTEN) + r"))\b")
DOCNR = re.compile(r"\((\d{1,4})/(\d{1,3})(?:[-+]\d{1,3})*\)")
STEMMING = re.compile(r"\((?:Stemming\s*/\s*vote|Vote\s*/\s*stemming)\s*(\d+)\s*\)")
TOTALEN = re.compile(r"\A\s*(?:Ja\s+(\d+)\s+Oui\s+Nee\s+(\d+)\s+Non\s+Onthoudingen\s+(\d+)\s+Abstentions"
                     r"|Oui\s+(\d+)\s+Ja\s+Non\s+(\d+)\s+Nee\s+Abstentions\s+(\d+)\s+Onthoudingen)")
# Bijzondere meerderheid: kolommen per taalgroep, bv. "F Tot. N / Oui 52 126 74 Ja / Non ..."
TOTALEN_TAAL = re.compile(
    r"\A\s*(F|N|Tot\.?)\s+(F|N|Tot\.?)\s+(F|N|Tot\.?)\s+(?:Oui|Ja)\s+(\d+)\s+(\d+)\s+(\d+)\s+(?:Ja|Oui)\s+"
    r"(?:Non|Nee)\s+(\d+)\s+(\d+)\s+(\d+)\s+(?:Nee|Non)\s+(?:Abstentions|Onthoudingen)\s+(\d+)\s+(\d+)\s+(\d+)")
# Voorstel van een commissie om een wetsvoorstel te verwerpen (minder belangrijk, aparte soort).
VERWERPING = re.compile(r"(?m)^[ \t]*(?:\d{1,3}[ \t]*\n?[ \t]*)?Voorstel\s+tot\s+verwerping\b")
VERWORPEN_WET = re.compile(r"\bvan\s+(?:het|de)\s+(?:w\s?etsvoorstel|w\s?etsontwerp|wetsvoorstellen|voorstel\s+van\s+bijzondere\s+wet|"
                           r"voorstel\s+tot\s+herziening)", re.I)
UITSLAG = re.compile(r"Bijgevolg\s+(neemt de Kamer|verwerpt de Kamer|is|zijn)\s+(.{0,160}?)(?:\.|$)", re.S)


def html_tekst(raw):
    h = raw.decode("cp1252", errors="replace")
    h = re.sub(r"(?is)<(script|style)\b.*?</\1>", "", h)
    t = re.sub(r"<[^>]+>", "\n", h)
    t = htmlmod.unescape(t).replace("\xa0", " ").replace("\u00ad", "").replace("\r", "")
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n", t)


def datum(t):
    kop = t[:6000]
    m = re.search(r"\b(\d{2})-(\d{2})-(\d{4})\b", kop)
    if m:
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    m = re.search(r"(?i)(?:maandag|dinsdag|woensdag|donderdag|vrijdag|zaterdag|zondag)\s+(\d{1,2})\s+("
                  + "|".join(MAANDEN) + r")\s+(\d{4})", kop)
    if m:
        return f"{m.group(3)}-{MAANDEN[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"
    return None


def plat(s):
    return re.sub(r"\s+", " ", s).strip()


def stemmingen(t):
    """Geeft per uitslag een dict: nr, totalen (of None bij 'zelfde uitslag'), uitslag, titel, ..."""
    markers = list(STEMMING.finditer(t))
    uit = []
    for i, m in enumerate(markers):
        na = t[m.end(): markers[i + 1].start() if i + 1 < len(markers) else m.end() + 3000]
        tot = TOTALEN.match(na)
        if tot:
            totalen = tuple(int(x) for x in tot.groups() if x is not None)
        else:
            tt = TOTALEN_TAAL.match(na)
            totalen = None
            if tt:
                kol = [g.startswith("Tot") for g in tt.groups()[:3]].index(True)
                getallen = [int(x) for x in tt.groups()[3:]]
                totalen = tuple(getallen[3 * i + kol] for i in range(3))
        u = UITSLAG.search(na[:1500])
        uitslag = plat(u.group(1) + " " + u.group(2)) if u else None
        # agendapunt: de laatste wettitel vóór deze uitslag
        titels = list(TITEL.finditer(t, 0, m.start()))
        titel = soort = doc = None
        if titels:
            tm = titels[-1]
            kern = re.sub(r"^[\s\d]*(Geheel\s+van\s+(het|de)\s+(zoals\s+gewijzigde?\s+)?)?", "", tm.group(0))
            soort = next(s for p, s in WETSOORTEN if re.match(p, kern, re.I))
            rest = t[tm.start():tm.start() + 3000]
            d = DOCNR.search(rest)
            if d:
                titel = plat(rest[:d.start()])
                titel = re.sub(r"^\d{1,3}\s+", "", titel)
                doc = d.group(1)
            vorige = markers[i - 1].end() if i else 0
            in_segment = tm.start() >= vorige or "geannuleerd" in t[vorige:m.start()]
        else:
            in_segment = False
        if uitslag and "verwerping" in uitslag:
            # alleen als het agendapunt zelf een voorstel tot verwerping van een wet(svoorstel) is
            soort = titel = doc = None
            in_segment = False
            vorige = markers[i - 1].end() if i else 0
            vw = list(VERWERPING.finditer(t, vorige, m.start()))
            if vw:
                rest = t[vw[-1].start():vw[-1].start() + 3000]
                d = DOCNR.search(rest)
                if d and VERWORPEN_WET.search(rest[:d.start()]):
                    soort, doc, in_segment = "Voorstel tot verwerping", d.group(1), True
                    titel = re.sub(r"^\d{1,3}\s+", "", plat(rest[:d.start()]))
        aangenomen_doc = None
        if u:
            d2 = DOCNR.search(na[u.end():u.end() + 200])
            if d2:
                aangenomen_doc = f"{d2.group(1)}/{d2.group(2)}"
        uit.append({
            "nr": int(m.group(1)),
            "totalen": totalen,
            "uitslag": uitslag,
            "soort": soort, "titel": titel, "doc": doc, "titel_in_segment": in_segment,
            "aangenomen_doc": aangenomen_doc,
        })
    return uit


# ---------- naamstemmingen ----------

def _namen(regels):
    tekst = ""
    for r in regels:
        if tekst.endswith("-"):
            tekst += r
        else:
            tekst += " " + r
    return [plat(x) for x in tekst.split(",") if plat(x)]


KOP_HTML = re.compile(r"Naamstemming(?:\s*-\s*Vote\s+nominatif)?\s*:\s*(\d+)")
SOORT_HTML = re.compile(r"\n(Ja|Nee|Onthoudingen|Oui|Non|Abstentions)\n(\d+)\n(?:Oui|Non|Abstentions|Ja|Nee|Onthoudingen)(?=\n)")
NAAM_SOORT = {"Ja": "voor", "Nee": "tegen", "Onthoudingen": "onthouding",
              "Oui": "voor", "Non": "tegen", "Abstentions": "onthouding"}


def namen_html(t, is_naam):
    """{nr: {'voor': (aantal, [namen]), ...}} uit de HTML (legislatuur 56 vanaf verslag 47).

    is_naam(s) zegt of s een bekende naam is; nodig om namen die over twee regels zijn
    afgebroken (bv. 'Van' / 'Lysebettens Jeroen') juist samen te voegen."""
    uit = {}
    koppen = list(KOP_HTML.finditer(t))
    for i, k in enumerate(koppen):
        blok = "\n" + t[k.end(): koppen[i + 1].start() if i + 1 < len(koppen) else len(t)]
        delen = list(SOORT_HTML.finditer(blok))
        res = {}
        for j, d in enumerate(delen):
            e = delen[j + 1].start() if j + 1 < len(delen) else len(blok)
            regels = [r.strip() for r in blok[d.end():e].split("\n") if r.strip()]
            aantal = int(d.group(2))
            gekozen = []
            for r in regels:
                if len(_namen(gekozen)) >= aantal and gekozen and not gekozen[-1].endswith(",") \
                        and is_naam(_namen(gekozen)[-1]):
                    break
                gekozen.append(r)
            res[NAAM_SOORT[d.group(1)]] = (aantal, _namen(gekozen))
        uit[int(k.group(1))] = res
    return uit


PDF_KOP = re.compile(r"^(?:Vote nominatif - Naamstemming|Naamstemming - Vote nominatif):\s*(\d+)\s*$")
PDF_INLINE = re.compile(r"(KAMER|CHAMBRE)-\d+E\s+ZITTING.*?L\S{1,3}GISLATURE|\d{2}/\d{2}/\d{4}\s+CRIV\s+\d+\s+PLEN\s+\d+|CRIV\s+\d+\s+PLEN\s+\d+\s+\d{2}/\d{2}/\d{4}")
PDF_SOORT = re.compile(r"^(Oui|Non|Abstentions|Ja|Nee|Onthoudingen)\s+(\d+)\s+(Ja|Nee|Onthoudingen|Oui|Non|Abstentions)\s*$")
PDF_RUIS = [re.compile(p) for p in (
    r"^\d{2}/\d{2}/\d{4}\s+CRIV\b", r"^CRIV\s+\d+\s+PLEN\b.*\d{2}/\d{2}/\d{4}\s*$",
    r"^KAMER-.*GISLATURE\s*$", r"^\d{1,4}\s*$", r"^DETAIL VAN DE NAAMSTEMMINGEN",
    r"^CHAMBRE-.*ZITTINGSPERIODE")]


def pdf_tekst(pad):
    txt = pad[:-4] + ".txt"
    if not os.path.exists(txt):
        subprocess.run(["pdftotext", "-raw", "-enc", "UTF-8", pad, txt], check=True)
    with open(txt, encoding="utf-8", errors="replace") as f:
        return f.read()


def namen_pdf(leg, n, variant=""):
    """variant "x": de pdf ipNNNx.pdf, die soms naamstemmingen bevat die in ipNNN.pdf ontbreken."""
    if variant:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from common import fetch
        try:
            fetch(f"https://www.dekamer.be/doc/PCRI/pdf/{leg}/ip{n:03d}{variant}.pdf",
                  f"kamer/pcri_pdf_extra/{leg}/ip{n:03d}{variant}.pdf")
        except RuntimeError:
            return None
        pad = os.path.join(CACHE, "kamer", "pcri_pdf_extra", str(leg), f"ip{n:03d}{variant}.pdf")
    else:
        pad = os.path.join(CACHE, "kamer", "pcri_pdf", str(leg), f"ip{n:03d}.pdf")
    if not os.path.exists(pad):
        return None
    regels = pdf_tekst(pad).replace("\f", "\n").split("\n")
    uit, nr, soort, buf, aantal, res = {}, None, None, [], 0, None

    def sluit():
        if res is not None and soort:
            tekst = PDF_INLINE.sub(" ", " ".join(buf))  # paginakoppen die over twee regels lopen
            res[soort] = (aantal, _namen([tekst]))

    for r in regels:
        r = r.strip()
        if not r:
            continue
        k = PDF_KOP.match(r)
        if k:
            sluit()
            nr, soort, buf, res = int(k.group(1)), None, [], {}
            uit[nr] = res
            continue
        if nr is None:
            continue
        s = PDF_SOORT.match(r)
        if s:
            sluit()
            soort, aantal, buf = NAAM_SOORT[s.group(1)], int(s.group(2)), []
            continue
        if any(p.match(r) for p in PDF_RUIS):
            continue
        r = plat(PDF_INLINE.sub(" ", r))
        if not r:
            continue
        if soort:
            buf.append(r)
    sluit()
    return uit


def naamstemmingen_in_pdf(leg, n):
    """Staan de naamstemmingen in een aparte bijlage (dus in de pdf-versie)?"""
    return leg in (54, 55) or (leg == 56 and n <= 46)


def heeft_stemmingen(raw):
    return re.search(rb"\(\s*(?:Stemming\s*/|Vote\s*/\s*stemming)", raw) is not None
