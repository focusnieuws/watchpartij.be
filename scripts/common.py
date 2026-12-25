"""Gedeelde hulpfuncties: databank, partijen, downloads met cache."""
import json
import os
import sqlite3
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "data", "watchpartij.sqlite")
CACHE = os.path.join(ROOT, "cache")
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")


def load_partijen():
    with open(os.path.join(ROOT, "data", "partijen.json"), encoding="utf-8") as f:
        return json.load(f)


def connect():
    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA foreign_keys = ON")
    with open(os.path.join(ROOT, "schema.sql"), encoding="utf-8") as f:
        con.executescript(f.read())
    p = load_partijen()
    for partij in p["partijen"]:
        con.execute("INSERT OR REPLACE INTO partij(id, taal) VALUES (?, ?)",
                    (partij["id"], partij["taal"]))
        con.execute("DELETE FROM partij_naam WHERE partij_id = ?", (partij["id"],))
        for n in partij["namen"]:
            con.execute("INSERT INTO partij_naam(partij_id, naam, van, tot) VALUES (?,?,?,?)",
                        (partij["id"], n["naam"], n["van"], n.get("tot")))
    con.commit()
    return con


def fetch(url, cache_path, accept=None, retries=3, refresh=False):
    """Download url naar cache_path (tenzij al aanwezig) en geef de bytes terug."""
    full = os.path.join(CACHE, cache_path)
    if not refresh and os.path.exists(full) and os.path.getsize(full) > 0:
        with open(full, "rb") as f:
            return f.read()
    os.makedirs(os.path.dirname(full), exist_ok=True)
    headers = {"User-Agent": UA}
    if accept:
        headers["Accept"] = accept
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            with open(full, "wb") as f:
                f.write(data)
            return data
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"Download mislukt: {url}: {last}")
