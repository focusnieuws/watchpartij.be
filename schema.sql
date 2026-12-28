-- Watchpartij.be — databankschema (SQLite)
-- Eén databank voor Kamer en Vlaams Parlement.

-- Partijen: één doorlopende lijn per partij, ook na een naamswijziging.
CREATE TABLE IF NOT EXISTS partij (
    id          TEXT PRIMARY KEY,      -- vaste sleutel, bv. 'vooruit', 'anders'
    taal        TEXT                   -- 'nl', 'fr' of NULL
);

-- Naam van een partij per periode (sp.a -> Vooruit, Open Vld -> Anders, ...).
CREATE TABLE IF NOT EXISTS partij_naam (
    partij_id   TEXT NOT NULL REFERENCES partij(id),
    naam        TEXT NOT NULL,
    van         TEXT NOT NULL,         -- ISO-datum, inclusief
    tot         TEXT,                  -- ISO-datum, exclusief; NULL = nog steeds
    PRIMARY KEY (partij_id, van)
);

-- Parlementsleden. Sleutel = bron + id in die bron.
CREATE TABLE IF NOT EXISTS lid (
    id          TEXT PRIMARY KEY,      -- 'vp:4395' of 'kamer:01234'
    parlement   TEXT NOT NULL,         -- 'vlaams' of 'kamer'
    bron_id     TEXT NOT NULL,
    voornaam    TEXT,
    achternaam  TEXT,
    foto_url    TEXT
);

-- Fractie/partij van een lid per periode (alleen Kamer; in het Vlaams
-- Parlement staat de fractie bij elke stem zelf).
CREATE TABLE IF NOT EXISTS lid_partij (
    lid_id      TEXT NOT NULL REFERENCES lid(id),
    legislatuur TEXT NOT NULL,
    partij_id   TEXT,                  -- NULL = onafhankelijk
    fractie     TEXT,                  -- fractienaam zoals in de bron
    van         TEXT NOT NULL,
    tot         TEXT,
    PRIMARY KEY (lid_id, legislatuur, van)
);

-- Wetten en decreten (één rij per eindstemming).
CREATE TABLE IF NOT EXISTS stemming (
    id              TEXT PRIMARY KEY,  -- 'vp:1829226'
    parlement       TEXT NOT NULL,
    legislatuur     TEXT NOT NULL,
    datum           TEXT NOT NULL,     -- ISO-datum van de stemming
    soort           TEXT,              -- 'Ontwerp van decreet', ...
    documentnummer  TEXT,              -- bv. '155 (2024-2025)'
    titel           TEXT,
    materie         TEXT,              -- VP: Gemeenschap / Gewest
    aangenomen      INTEGER,
    aantal_voor     INTEGER,
    aantal_tegen    INTEGER,
    aantal_onthouding INTEGER,
    status          TEXT,
    staatsblad_datum TEXT,
    staatsblad_numac TEXT,
    staatsblad_url  TEXT,
    tekst_url       TEXT,
    bron_url        TEXT,
    procedure       TEXT,   -- Kamer: artikel Grondwet (bv. 74 monocamerale procedure)
    wet_datum       TEXT    -- Kamer: datum van de wet
);

CREATE TABLE IF NOT EXISTS stemming_thema (
    stemming_id TEXT NOT NULL REFERENCES stemming(id),
    thema       TEXT NOT NULL,         -- thema van het parlement zelf
    PRIMARY KEY (stemming_id, thema)
);

-- Eén stem per lid per stemming.
CREATE TABLE IF NOT EXISTS stem (
    stemming_id TEXT NOT NULL REFERENCES stemming(id),
    lid_id      TEXT NOT NULL REFERENCES lid(id),
    stem        TEXT NOT NULL CHECK (stem IN ('voor','tegen','onthouding')),
    partij_id   TEXT,                  -- partij op het moment van de stemming; NULL = onafhankelijk
    fractie     TEXT,                  -- fractienaam zoals in de bron
    PRIMARY KEY (stemming_id, lid_id)
);

CREATE INDEX IF NOT EXISTS idx_stem_lid ON stem(lid_id);
CREATE INDEX IF NOT EXISTS idx_stem_partij ON stem(partij_id);
CREATE INDEX IF NOT EXISTS idx_stemming_datum ON stemming(datum);
