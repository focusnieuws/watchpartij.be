"""Korte samenvatting en thema's per wet of decreet, met Claude Haiku via de Message Batches API.

Stappen (elk apart te starten, zodat een onderbroken run verder kan):
  python scripts/ai/samenvattingen.py teksten   # haalt de teksten op (cache/teksten/), geen API nodig
  python scripts/ai/samenvattingen.py proef 20  # schrijft de eerste 20 aanvragen naar exports/, geen API
  python scripts/ai/samenvattingen.py start     # stuurt de batch (ANTHROPIC_API_KEY nodig)
  python scripts/ai/samenvattingen.py ophalen   # wacht tot de batch klaar is en schrijft de resultaten weg

Welke tekst: Kamer = het eerste stuk van het dossier (ontwerp of voorstel met toelichting,
.../<leg>K<nr>001.pdf); Vlaams Parlement = de tekst van het initiatief (filewebpath).
De eerste ± 4.000 tokens volstaan: daar staan de samenvatting en de toelichting.
Een samenvatting heeft op de site altijd het label "automatisch".
"""
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import CACHE, ROOT, connect, fetch  # noqa: E402

MODEL = "claude-haiku-5-5"
MAX_TEKENS = 16000          # ± 4.000 tokens
BATCH_BESTAND = os.path.join(ROOT, "data", "ai_batch.json")

SYSTEEM = """Je vat Belgische wetten en Vlaamse decreten samen voor een breed publiek op de site Watchpartij.be.
Regels:
- Schrijf in eenvoudig Nederlands (taalniveau B1), in 2 tot 3 korte zinnen, samen hoogstens 60 woorden.
- Zeg wat er concreet verandert en voor wie. Geen juridisch jargon, geen artikelnummers.
- Blijf neutraal: geen oordeel, geen bijvoeglijke naamwoorden als "belangrijk" of "omstreden",
  en neem geen standpunt van indieners of partijen over.
- Baseer je alleen op de gegeven tekst. Staat er te weinig in, schrijf dan alleen wat zeker is.
- Kies 1 tot 3 thema's uit de lijst, met hun code, het belangrijkste eerst.
Antwoord alleen met JSON: {"samenvatting": "...", "themas": ["code", ...], "zeker": true|false}
"zeker" is false als de tekst onvolledig of onduidelijk was."""


def themalijst():
    with open(os.path.join(ROOT, "data", "themas.json"), encoding="utf-8") as f:
        return json.load(f)["themas"]


def zorg_voor_kolommen(con):
    kol = {r[1] for r in con.execute("PRAGMA table_info(stemming)")}
    for k, t in (("samenvatting", "TEXT"), ("samenvatting_zeker", "INTEGER"), ("samenvatting_model", "TEXT")):
        if k not in kol:
            con.execute(f"ALTER TABLE stemming ADD COLUMN {k} {t}")
    con.execute("CREATE TABLE IF NOT EXISTS stemming_thema_eigen (stemming_id TEXT NOT NULL, thema TEXT NOT NULL,"
                " volgorde INTEGER, PRIMARY KEY (stemming_id, thema))")


def bron_url(sid, parlement, legislatuur, documentnummer, tekst_url):
    if parlement == "kamer":
        nr = int(documentnummer.split("K")[1])
        return f"https://www.dekamer.be/FLWB/PDF/{legislatuur}/{nr:04d}/{legislatuur}K{nr:04d}001.pdf"
    return tekst_url


def tekst_pad(sid):
    return os.path.join(CACHE, "teksten", re.sub(r"[^\w-]", "_", sid) + ".txt")


def haal_tekst(rij):
    sid = rij[0]
    pad = tekst_pad(sid)
    if os.path.exists(pad):
        return True
    url = bron_url(*rij)
    if not url:
        return False
    try:
        data = fetch(url, "teksten_bron/" + re.sub(r"[^\w.-]", "_", url.split("//")[1])[-150:])
    except RuntimeError:
        return False
    os.makedirs(os.path.dirname(pad), exist_ok=True)
    if data[:4] == b"%PDF":
        tmp = pad + ".pdf"
        with open(tmp, "wb") as f:
            f.write(data)
        r = subprocess.run(["pdftotext", "-l", "8", "-enc", "UTF-8", tmp, "-"], capture_output=True)
        os.remove(tmp)
        tekst = r.stdout.decode("utf-8", "replace")
    else:
        tekst = re.sub(r"<[^>]+>", " ", data.decode("utf-8", "replace"))
    tekst = re.sub(r"[ \t]+", " ", tekst)
    tekst = re.sub(r"\n\s*\n+", "\n", tekst).strip()
    if len(tekst) < 200:
        return False
    with open(pad, "w", encoding="utf-8") as f:
        f.write(tekst[:MAX_TEKENS])
    return True


def te_doen(con, opnieuw=False):
    """Eén samenvatting per dossier volstaat: stemmingen over hetzelfde document delen ze."""
    waar = "" if opnieuw else " AND samenvatting IS NULL"
    rijen = con.execute("SELECT id, parlement, legislatuur, documentnummer, tekst_url, titel, soort FROM stemming"
                        " WHERE soort != 'Voorstel tot verwerping'" + waar + " ORDER BY datum DESC").fetchall()
    gezien, uit = set(), []
    for r in rijen:
        sleutel = (r[1], r[3])
        if sleutel not in gezien:
            gezien.add(sleutel)
            uit.append(r)
    return uit


def aanvraag(rij, themas):
    sid, _, _, _, _, titel, soort = rij
    with open(tekst_pad(sid), encoding="utf-8") as f:
        tekst = f.read()
    lijst = "\n".join(f"- {t['code']}: {t['naam']} ({t['omschrijving']})" for t in themas)
    return {
        "custom_id": re.sub(r"[^\w-]", "_", sid)[:64],
        "params": {
            "model": MODEL,
            "max_tokens": 300,
            "system": SYSTEEM,
            "messages": [{"role": "user", "content":
                          f"Thema's:\n{lijst}\n\nSoort: {soort}\nTitel: {titel}\n\nTekst (begin):\n{tekst}"}],
        },
    }


def main():
    stap = sys.argv[1] if len(sys.argv) > 1 else "teksten"
    con = connect()
    zorg_voor_kolommen(con)
    themas = themalijst()
    rijen = te_doen(con)

    if stap == "teksten":
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(6) as ex:
            ok = list(ex.map(haal_tekst, [r[:5] for r in rijen]))
        print(f"{sum(ok)} van {len(rijen)} teksten beschikbaar")
        return

    klaar = [r for r in rijen if os.path.exists(tekst_pad(r[0]))]
    if stap == "proef":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 20
        pad = os.path.join(ROOT, "exports", "ai_proefaanvragen.jsonl")
        with open(pad, "w", encoding="utf-8") as f:
            for r in klaar[:n]:
                f.write(json.dumps(aanvraag(r, themas), ensure_ascii=False) + "\n")
        print("Geschreven:", pad)
        return

    import anthropic
    client = anthropic.Anthropic()

    if stap == "start":
        if os.path.exists(BATCH_BESTAND):
            sys.exit(f"Er loopt al een batch ({BATCH_BESTAND}); haal die eerst op.")
        verzoeken = [aanvraag(r, themas) for r in klaar]
        if not verzoeken:
            print("Niets te doen.")
            return
        ids = {v["custom_id"]: r[0] for v, r in zip(verzoeken, klaar)}
        batch = client.messages.batches.create(requests=verzoeken)
        with open(BATCH_BESTAND, "w") as f:
            json.dump({"batch_id": batch.id, "ids": ids}, f)
        print(f"Batch {batch.id} gestart met {len(verzoeken)} aanvragen")
        return

    if stap == "ophalen":
        with open(BATCH_BESTAND) as f:
            info = json.load(f)
        while True:
            b = client.messages.batches.retrieve(info["batch_id"])
            if b.processing_status == "ended":
                break
            print("Nog bezig:", b.request_counts, flush=True)
            time.sleep(60)
        codes = {t["code"] for t in themas}
        ok = fout = 0
        for res in client.messages.batches.results(info["batch_id"]):
            sid = info["ids"].get(res.custom_id)
            if res.result.type != "succeeded" or not sid:
                fout += 1
                continue
            tekst = "".join(b.text for b in res.result.message.content if b.type == "text")
            m = re.search(r"\{.*\}", tekst, re.S)
            try:
                data = json.loads(m.group(0))
            except (AttributeError, json.JSONDecodeError):
                fout += 1
                continue
            par, doc = con.execute("SELECT parlement, documentnummer FROM stemming WHERE id=?", (sid,)).fetchone()
            for (s,) in con.execute("SELECT id FROM stemming WHERE parlement=? AND documentnummer=?", (par, doc)):
                con.execute("UPDATE stemming SET samenvatting=?, samenvatting_zeker=?, samenvatting_model=? WHERE id=?",
                            (data.get("samenvatting"), int(bool(data.get("zeker"))), MODEL, s))
                con.execute("DELETE FROM stemming_thema_eigen WHERE stemming_id=?", (s,))
                for i, c in enumerate([c for c in data.get("themas", []) if c in codes][:3]):
                    con.execute("INSERT OR IGNORE INTO stemming_thema_eigen VALUES (?,?,?)", (s, c, i + 1))
            ok += 1
        con.commit()
        os.remove(BATCH_BESTAND)
        print(f"Klaar: {ok} samenvattingen opgeslagen, {fout} mislukt (die gaan mee in een volgende run)")


if __name__ == "__main__":
    main()
