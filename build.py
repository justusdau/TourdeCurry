#!/usr/bin/env python3
"""
build.py – Le Tour de Curry
============================
Liest die Excel (Blatt "Bewertung (1-10)") und schreibt die Daten in app.js.

Verwendung:
    python build.py                      -> nimmt die neueste AA_Stand*.xlsx im Ordner
    python build.py MeineDatei.xlsx      -> nimmt genau diese Datei

Die Spalten werden über ihre Überschrift gefunden – die Reihenfolge in der
Excel ist also egal. Benötigte Spalten:
    Bude, Wurst_10, Sosse_10, Pommes_10, Mayo_10, Ambiente_10,
    Preisleistung_10, Gesamtbewertung_10er, Jahr, google maps, Koordinaten
Optional:  Preis  (Preis in Euro)
"""

import zipfile
import xml.etree.ElementTree as ET
import json
import re
import sys
from pathlib import Path

HERE     = Path(__file__).parent
APP_FILE = HERE / "app.js"
NS_MAIN  = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_REL   = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS       = {"x": NS_MAIN}
SHEET_NAME = "Bewertung (1-10)"   # Fallback: zweites Blatt


def col_of(ref):
    """'M39' -> 'M'"""
    return re.match(r"[A-Z]+", ref).group(0)


def read_sheet(xlsx_path):
    with zipfile.ZipFile(xlsx_path) as z:
        strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("x:si", NS):
                strings.append("".join(t.text or "" for t in si.iter(f"{{{NS_MAIN}}}t")))

        wb     = ET.fromstring(z.read("xl/workbook.xml"))
        rels   = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        target = {r.get("Id"): r.get("Target") for r in rels}
        sheets = wb.findall(".//x:sheet", NS)
        sheet  = next((s for s in sheets if s.get("name") == SHEET_NAME), sheets[1])
        path   = target[sheet.get(f"{{{NS_REL}}}id")].lstrip("/")
        if not path.startswith("xl/"):
            path = "xl/" + path

        rows = []
        for row in ET.fromstring(z.read(path)).findall(".//x:row", NS):
            values = {}
            for c in row.findall("x:c", NS):
                v = c.find("x:v", NS)
                if c.get("t") == "inlineStr":
                    val = "".join(t.text or "" for t in c.iter(f"{{{NS_MAIN}}}t"))
                elif v is None:
                    continue
                elif c.get("t") == "s":
                    val = strings[int(v.text)]
                else:
                    val = v.text or ""
                values[col_of(c.get("r"))] = val.strip()
            rows.append(values)
        return rows


def load_places(xlsx_path):
    rows   = read_sheet(xlsx_path)
    header = {name.strip(): col for col, name in rows[0].items()}

    def need(name):
        if name not in header:
            print(f"❌  Spalte '{name}' fehlt in der Excel.")
            sys.exit(1)
        return header[name]

    C = {k: need(v) for k, v in {
        "name": "Bude", "wurst": "Wurst_10", "sosse": "Sosse_10", "pommes": "Pommes_10",
        "mayo": "Mayo_10", "ambiente": "Ambiente_10", "preis": "Preisleistung_10",
        "gesamt": "Gesamtbewertung_10er", "jahr": "Jahr", "gmaps": "google maps",
        "coords": "Koordinaten",
    }.items()}
    C_EUR = header.get("Preis")

    num = lambda r, k: round(float(r[C[k]]), 2)
    places, skipped = [], []

    for i, r in enumerate(rows[1:]):
        name = r.get(C["name"], "")
        if not name:
            continue
        coords = r.get(C["coords"], "")
        if "," not in coords:
            skipped.append(name)
            continue
        lat, lng = (float(x) for x in coords.split(",", 1))
        eur = r.get(C_EUR) if C_EUR else None

        places.append({
            "id":       f"row_{i}",
            "name":     name,
            "lat":      lat,
            "lng":      lng,
            "rating10": num(r, "gesamt"),
            "rating5":  max(1, min(5, round(float(r[C["gesamt"]]) / 2))),
            "year":     int(float(r[C["jahr"]])),
            "wurst":    num(r, "wurst"),
            "sosse":    num(r, "sosse"),
            "pommes":   num(r, "pommes"),
            "mayo":     num(r, "mayo"),
            "ambiente": num(r, "ambiente"),
            "preis":    num(r, "preis"),
            "euro":     round(float(eur), 2) if eur else None,
            "note":     None,
            "gmaps":    r.get(C["gmaps"], ""),
        })

    return places, skipped


def inject(app_path, places):
    content  = app_path.read_text(encoding="utf-8")
    json_str = json.dumps(places, ensure_ascii=False, separators=(",", ":"))
    new_content, count = re.subn(r"const PLACES\s*=\s*\[.*?\];",
                                 lambda m: f"const PLACES = {json_str};",
                                 content, count=1, flags=re.DOTALL)
    if count == 0:
        print("❌  'const PLACES = [...]' nicht in app.js gefunden.")
        sys.exit(1)
    app_path.write_text(new_content, encoding="utf-8")


def find_excel():
    if len(sys.argv) > 1:
        return Path(sys.argv[1])
    files = sorted(HERE.glob("AA_Stand*.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        print("❌  Keine AA_Stand*.xlsx im Ordner gefunden.")
        sys.exit(1)
    return files[0]


def main():
    xlsx = find_excel()
    if not xlsx.exists():
        print(f"❌  Excel nicht gefunden: {xlsx}")
        sys.exit(1)
    if not APP_FILE.exists():
        print("❌  app.js nicht gefunden.")
        sys.exit(1)

    places, skipped = load_places(xlsx)
    inject(APP_FILE, places)
    years = sorted({p["year"] for p in places}, reverse=True)
    print(f"✅  {len(places)} Orte aus {xlsx.name} → app.js geschrieben (Jahre: {', '.join(map(str, years))}).")
    for name in skipped:
        print(f"⚠️   Übersprungen (keine Koordinaten): {name}")


if __name__ == "__main__":
    main()
