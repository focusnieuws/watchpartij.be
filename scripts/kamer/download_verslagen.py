"""Haalt de integrale verslagen van de plenaire vergaderingen van de Kamer op (cache/).

HTML voor alle verslagen; de pdf-versie alleen voor verslagen met stemmingen waarvan de
naamstemmingen in een aparte bijlage staan (legislaturen 54 en 55, en 56 tot verslag 46).
Gebruik: python scripts/kamer/download_verslagen.py [legislatuur ...]
"""
import concurrent.futures as cf
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import CACHE, fetch  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from verslag import heeft_stemmingen, naamstemmingen_in_pdf  # noqa: E402

HTML = "https://www.dekamer.be/doc/PCRI/html/{leg}/ip{n:03d}x.html"
PDF = "https://www.dekamer.be/doc/PCRI/pdf/{leg}/ip{n:03d}.pdf"


def html_pad(leg, n):
    return f"kamer/pcri/{leg}/ip{n:03d}x.html"


def pdf_pad(leg, n):
    return f"kamer/pcri_pdf/{leg}/ip{n:03d}.pdf"


def haal(leg, n):
    try:
        raw = fetch(HTML.format(leg=leg, n=n), html_pad(leg, n))
    except RuntimeError:
        return leg, n, None
    if heeft_stemmingen(raw):
        if naamstemmingen_in_pdf(leg, n):
            try:
                fetch(PDF.format(leg=leg, n=n), pdf_pad(leg, n))
            except RuntimeError:
                return leg, n, "html, pdf mislukt"
            return leg, n, "html+pdf"
    return leg, n, "html"


def main():
    legs = [int(x) for x in sys.argv[1:]] or [54, 55, 56]
    for leg in legs:
        n, missers = 1, 0
        with cf.ThreadPoolExecutor(4) as ex:
            while missers < 8:
                batch = list(ex.map(lambda k: haal(leg, k), range(n, n + 8)))
                for _, k, status in batch:
                    if status is None:
                        missers += 1
                    else:
                        missers = 0
                        if status != "html":
                            print(leg, k, status, flush=True)
                n += 8
        aanwezig = len(os.listdir(os.path.join(CACHE, "kamer", "pcri", str(leg))))
        print(f"Legislatuur {leg}: {aanwezig} verslagen", flush=True)


if __name__ == "__main__":
    main()
