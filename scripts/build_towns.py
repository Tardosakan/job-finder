"""Build src/job_finder/data/hu_towns.csv: every Hungarian settlement with its county and
coordinates (docs/plan-distance-sort.md, Task 1). A dev tool, not part of the package.

Names and counties come from the KSH settlement list (Helységnévtár, CC-style reuse with
the source named); coordinates from GeoNames (CC BY 4.0). GeoNames alone mixes real
settlements with farmsteads and town parts ("Hermanntanya", "Bükkpuszta"), so it only
gives the coordinates of the names KSH lists.

Run: uv run --with openpyxl python scripts/build_towns.py
"""

import csv
import io
import sys
import unicodedata
import urllib.request
import zipfile
from pathlib import Path

import openpyxl

KSH_URL = "https://www.ksh.hu/docs/helysegnevtar/hnt_letoltes_2025.xlsx"
GEONAMES_URL = "https://download.geonames.org/export/dump/HU.zip"
OUT = Path(__file__).parents[1] / "src" / "job_finder" / "data" / "hu_towns.csv"
AGENT = "job-finder build_towns.py (one-off download of open data)"

# GeoNames' admin1 codes for Hungary, as KSH names the counties.
COUNTIES = {
    "01": "Bács-Kiskun",
    "02": "Baranya",
    "03": "Békés",
    "04": "Borsod-Abaúj-Zemplén",
    "05": "Budapest",
    "06": "Csongrád-Csanád",
    "08": "Fejér",
    "09": "Győr-Moson-Sopron",
    "10": "Hajdú-Bihar",
    "11": "Heves",
    "12": "Komárom-Esztergom",
    "14": "Nógrád",
    "16": "Pest",
    "17": "Somogy",
    "18": "Szabolcs-Szatmár-Bereg",
    "20": "Jász-Nagykun-Szolnok",
    "21": "Tolna",
    "22": "Vas",
    "23": "Veszprém",
    "24": "Zala",
}
# A settlement, not a town part ("PPLX") or a farmstead's ruin ("PPLQ").
CODES = {"PPLC": 0, "PPLA": 1, "PPLA2": 2, "PPLA3": 3, "PPL": 4}


def fold(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text)
    return "".join(c for c in plain if not unicodedata.combining(c)).casefold()


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def ksh_settlements(raw: bytes) -> list[tuple[str, str]]:
    sheet = openpyxl.load_workbook(io.BytesIO(raw), read_only=True).worksheets[0]
    rows = sheet.iter_rows(min_row=4, values_only=True)
    found = [(str(r[0]).strip(), str(r[3]).strip()) for r in rows if r[0] and r[3]]
    # KSH lists the capital as 23 districts ("Budapest 11. ker.", county "főváros");
    # jobs name "Budapest", so it is one town, measured from its centre.
    towns = [(n, c) for n, c in found if c != "főváros"]
    return [*towns, ("Budapest", "Budapest")]


def geonames_points(raw: bytes) -> dict[str, list[tuple[int, int, str, float, float]]]:
    """Folded name → (code rank, -population, county, lat, lon), best first."""
    text = zipfile.ZipFile(io.BytesIO(raw)).read("HU.txt").decode("utf-8")
    points: dict[str, list[tuple[int, int, str, float, float]]] = {}
    for line in text.splitlines():
        f = line.split("\t")
        if f[6] != "P" or f[7] not in CODES:
            continue
        county = COUNTIES.get(f[10], "")
        point = (CODES[f[7]], -int(f[14] or 0), county, float(f[4]), float(f[5]))
        for name in {f[1], f[2]}:
            points.setdefault(fold(name), []).append(point)
    for found in points.values():
        found.sort()
    return points


def main() -> int:
    settlements = ksh_settlements(fetch(KSH_URL))
    points = geonames_points(fetch(GEONAMES_URL))
    rows, missing = [], []
    for name, county in settlements:
        found = points.get(fold(name), [])
        # Its own county first; else the name's only point in the country (GeoNames
        # sometimes files a town by the Budapest border under the wrong county).
        here = [p for p in found if p[2] == county]
        best = here[0] if here else found[0] if len(found) == 1 else None
        if best is None:
            missing.append(f"{name} ({county})")
            continue
        rows.append((name, county, f"{best[3]:.4f}", f"{best[4]:.4f}"))
    rows.sort(key=lambda r: (fold(r[0]), r[1]))
    with OUT.open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(("name", "county", "lat", "lon"))
        writer.writerows(rows)
    print(f"{len(rows)} towns written to {OUT}; {len(missing)} without coordinates:")
    print(", ".join(missing))
    return 0


if __name__ == "__main__":
    sys.exit(main())
