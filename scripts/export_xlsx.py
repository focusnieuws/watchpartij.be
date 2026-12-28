"""Maakt Excel-overzichten uit de databank (map exports/)."""
import os
import sys

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, connect  # noqa: E402


def partijnaam(con, partij_id, datum):
    if partij_id is None:
        return "onafhankelijk"
    r = con.execute("SELECT naam FROM partij_naam WHERE partij_id=? AND van<=? AND (tot IS NULL OR tot>?)",
                    (partij_id, datum, datum)).fetchone()
    return r[0] if r else partij_id


def blad(wb, titel, kop, rijen):
    ws = wb.create_sheet(titel)
    ws.append(kop)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
    for r in rijen:
        ws.append(list(r))
    for i, k in enumerate(kop, 1):
        breedte = max([len(str(k))] + [len(str(r[i - 1] or "")) for r in rijen[:500]])
        ws.column_dimensions[get_column_letter(i)].width = min(60, breedte + 2)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def kamerleden(con):
    wb = Workbook()
    wb.remove(wb.active)
    rijen = []
    for lid, vn, an, leg, pid, fr, van, tot in con.execute(
            "SELECT l.id, l.voornaam, l.achternaam, p.legislatuur, p.partij_id, p.fractie, p.van, p.tot "
            "FROM lid_partij p JOIN lid l ON l.id=p.lid_id ORDER BY l.achternaam, l.voornaam, p.legislatuur, p.van"):
        rijen.append((lid.split(":")[1], an, vn, int(leg), partijnaam(con, pid, van), fr, van, tot or ""))
    blad(wb, "Periodes", ["Sleutel", "Achternaam", "Voornaam", "Legislatuur", "Partij (naam op de begindatum)",
                          "Fractie volgens bron", "Van", "Tot"], rijen)
    samen = con.execute(
        "SELECT legislatuur, coalesce(partij_id,'onafhankelijk'), count(DISTINCT lid_id) FROM lid_partij "
        "GROUP BY 1,2 ORDER BY 1,3 DESC").fetchall()
    blad(wb, "Per partij", ["Legislatuur", "Partij", "Aantal leden"], samen)
    pad = os.path.join(ROOT, "exports", "kamerleden_2014-2026.xlsx")
    wb.save(pad)
    print("Geschreven:", pad, len(rijen), "periodes")


def vlaams(con):
    wb = Workbook()
    wb.remove(wb.active)
    st = con.execute(
        "SELECT datum, legislatuur, documentnummer, soort, titel, materie, CASE aangenomen WHEN 1 THEN 'aangenomen' ELSE 'verworpen' END,"
        " aantal_voor, aantal_tegen, aantal_onthouding, staatsblad_datum, tekst_url FROM stemming"
        " WHERE parlement='vlaams' ORDER BY datum, documentnummer").fetchall()
    blad(wb, "Eindstemmingen", ["Datum", "Legislatuur", "Document", "Soort", "Titel", "Materie", "Uitslag", "Voor", "Tegen",
                                "Onthouding", "Staatsblad", "Tekst"], st)
    pp = []
    for pid, voor, tegen, ont in con.execute(
            "SELECT coalesce(partij_id,'onafhankelijk'), sum(stem='voor'), sum(stem='tegen'), sum(stem='onthouding')"
            " FROM stem s JOIN stemming t ON t.id=s.stemming_id WHERE t.parlement='vlaams' GROUP BY 1 ORDER BY 2 DESC"):
        pp.append((pid, voor, tegen, ont, voor + tegen + ont))
    blad(wb, "Stemmen per partij", ["Partij", "Voor", "Tegen", "Onthouding", "Totaal"], pp)
    pad = os.path.join(ROOT, "exports", "vlaams_parlement_2014-2026.xlsx")
    wb.save(pad)
    print("Geschreven:", pad, len(st), "eindstemmingen")


PARTIJEN_KAMER = ["nva", "vb", "mr", "ps", "pvda", "lesengages", "vooruit", "cdv", "groen", "ecolo", "anders",
                  "defi", "vuyewouters", "pp"]


def kamer(con):
    wb = Workbook()
    wb.remove(wb.active)
    houding = {}
    for sid, pid, stem, n in con.execute(
            "SELECT s.stemming_id, s.partij_id, s.stem, count(*) FROM stem s JOIN stemming t ON t.id=s.stemming_id "
            "WHERE t.parlement='kamer' AND s.partij_id IS NOT NULL GROUP BY 1,2,3"):
        houding.setdefault(sid, {}).setdefault(pid, {})[stem] = n
    rijen, controle = [], []
    for (sid, datum, leg, doc, soort, titel, aang, v, t, o, url, bron, status, wet, sb) in con.execute(
            "SELECT id, datum, legislatuur, documentnummer, soort, titel, aangenomen, aantal_voor, aantal_tegen,"
            " aantal_onthouding, tekst_url, bron_url, status, wet_datum, staatsblad_datum FROM stemming"
            " WHERE parlement='kamer' ORDER BY datum, id"):
        n = con.execute("SELECT count(*) FROM stem WHERE stemming_id=?", (sid,)).fetchone()[0]
        volledig = "ja" if n == v + t + o else ("geen namen" if n == 0 else f"{n} van {v + t + o}")
        per = []
        for pid in PARTIJEN_KAMER:
            h = houding.get(sid, {}).get(pid)
            if not h:
                per.append("")
            elif len(h) == 1:
                per.append(next(iter(h)))
            else:
                per.append("verdeeld: " + ", ".join(f"{k} {x}" for k, x in sorted(h.items())))
        rij = (datum, int(leg), doc, soort, titel, "aangenomen" if aang else "verworpen", v, t, o, volledig,
               *per, (status or "").title(), wet or "", sb or "", url or "", bron, sid)
        rijen.append(rij)
        if volledig != "ja":
            controle.append((datum, int(leg), doc, titel, v, t, o, volledig, bron, sid))
    kop = (["Datum", "Legislatuur", "Document", "Soort", "Titel", "Uitslag", "Voor", "Tegen", "Onthouding",
            "Namen volledig"] + [partijnaam(con, p, "2026-12-01") if p not in ("vuyewouters", "pp") else
                                 {"vuyewouters": "Vuye&Wouters", "pp": "PP"}[p] for p in PARTIJEN_KAMER]
           + ["Status dossier", "Datum wet", "Staatsblad", "Aangenomen tekst", "Verslag", "Id"])
    blad(wb, "Eindstemmingen", kop, rijen)
    blad(wb, "Te controleren", ["Datum", "Legislatuur", "Document", "Titel", "Voor", "Tegen", "Onthouding",
                                "Namen", "Verslag", "Id"], controle)
    pad = os.path.join(ROOT, "exports", "kamer_eindstemmingen_2014-2026.xlsx")
    wb.save(pad)
    print("Geschreven:", pad, len(rijen), "eindstemmingen")


if __name__ == "__main__":
    c = connect()
    kamerleden(c)
    vlaams(c)
    kamer(c)
