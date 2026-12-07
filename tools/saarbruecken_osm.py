"""Saarbrücken, Passanten Bahnhofstraße: Lage aus OpenStreetMap (07.12.2026).

Die Quelle nennt den Ort des Zählers nicht. Gesucht: die Wege „Bahnhofstraße“ im Stadtzentrum
(Fußgängerzone, highway=pedestrian) und Messstationen in der Nähe; dazu die Mitte der
Fußgängerzone entlang des Wegs (wie Moers, Steinstraße).

Nur über tools/robots.py (RFC 9309 für die eigene Kennung, `*` und die Kennungen von Claude),
Overpass mit kleinem Ausschnitt, Server nacheinander. Nur stdlib.

    python3 tools/saarbruecken_osm.py <zielordner>
"""

from __future__ import annotations

import json
import math
import sys
import traceback
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import robots  # noqa: E402

ziel = Path(sys.argv[1])
ziel.mkdir(parents=True, exist_ok=True)
out: list[str] = []

OVERPASS = ("https://overpass.private.coffee/api/interpreter",
            "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
            "https://overpass.kumi.systems/api/interpreter")
BOX = "49.226,6.984,49.246,7.008"  # Süd, West, Nord, Ost: Hauptbahnhof bis Saar
ABFRAGE = f"""[out:json][timeout:60];
(
  way["highway"]["name"="Bahnhofstraße"]({BOX});
  node["man_made"="monitoring_station"]({BOX});
  node["monitoring:pedestrian"]({BOX});
  node["monitoring:pedestrians"]({BOX});
  node["description"~"[Pp]assant|[Ff]requenz|[Zz]ähl"]({BOX});
);
out geom;"""


def schreib() -> None:
    (ziel / "bericht.txt").write_text("\n".join(out) + "\n", encoding="utf-8")


def abstand(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Meter zwischen zwei Punkten (lon, lat), Haversine."""
    r = 6_371_000.0
    p1, p2 = math.radians(a[1]), math.radians(b[1])
    dp, dl = p2 - p1, math.radians(b[0] - a[0])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def kette(wege: list[dict]) -> list[list[tuple[float, float]]]:
    """Wege an gemeinsamen Endknoten zu Linien verbinden (je Teilnetz eine Linie, so weit es
    ohne Verzweigung geht)."""
    rest = [(w["nodes"], [(p["lon"], p["lat"]) for p in w["geometry"]]) for w in wege]
    linien = []
    while rest:
        knoten, punkte = rest.pop(0)
        knoten, punkte = list(knoten), list(punkte)
        weiter = True
        while weiter:
            weiter = False
            for i, (k, p) in enumerate(rest):
                if k[0] == knoten[-1]:
                    knoten += k[1:]; punkte += p[1:]
                elif k[-1] == knoten[-1]:
                    knoten += k[-2::-1]; punkte += p[-2::-1]
                elif k[-1] == knoten[0]:
                    knoten = k[:-1] + knoten; punkte = p[:-1] + punkte
                elif k[0] == knoten[0]:
                    knoten = k[:0:-1] + knoten; punkte = p[:0:-1] + punkte
                else:
                    continue
                rest.pop(i)
                weiter = True
                break
        linien.append(punkte)
    return linien


def mitte(punkte: list[tuple[float, float]]) -> tuple[tuple[float, float], float]:
    laengen = [abstand(a, b) for a, b in zip(punkte, punkte[1:])]
    gesamt = sum(laengen)
    halb, s = gesamt / 2, 0.0
    for (a, b), l in zip(zip(punkte, punkte[1:]), laengen):
        if s + l >= halb and l > 0:
            f = (halb - s) / l
            return (a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])), gesamt
        s += l
    return punkte[-1], gesamt


try:
    out.append("== OpenStreetMap (Overpass), Ausschnitt " + BOX)
    antwort = None
    for server in OVERPASS:
        try:
            if not robots.erlaubt(server):
                out.append(f"   {server}: gesperrt (robots.txt)")
                continue
            daten = urllib.parse.urlencode({"data": ABFRAGE}).encode()
            inhalt, _, _ = robots.oeffne(server, daten=daten, zeit=90, grenze=20_000_000)
            antwort = json.loads(inhalt)
            out.append(f"   {server}: {len(antwort.get('elements', []))} Elemente")
            break
        except Exception as e:  # noqa: BLE001
            out.append(f"   {server}: Fehler {e!r}"[:300])
    schreib()
    if antwort:
        (ziel / "osm.json").write_text(json.dumps(antwort, ensure_ascii=False, indent=1),
                                      encoding="utf-8")
        wege = []
        for el in antwort.get("elements", []):
            tags = el.get("tags", {})
            geom = el.get("geometry") or ([{"lat": el["lat"], "lon": el["lon"]}]
                                          if "lat" in el else [])
            punkte = " ".join(f"{p['lon']:.6f},{p['lat']:.6f}" for p in geom[:8])
            laenge = sum(abstand((a["lon"], a["lat"]), (b["lon"], b["lat"]))
                         for a, b in zip(geom, geom[1:]))
            out.append(f"   {el['type']} {el['id']}: " + ", ".join(
                f"{k}={v}" for k, v in sorted(tags.items())
                if k in ("name", "highway", "man_made", "monitoring:pedestrian", "description",
                         "operator", "area", "foot", "access", "motor_vehicle"))
                + f" | {len(geom)} Punkte, {laenge:.0f} m: {punkte}")
            if el["type"] == "way" and tags.get("highway") == "pedestrian" \
                    and tags.get("area") != "yes":
                wege.append(el)
        out.append(f"== Fußgängerzone: {len(wege)} Wege highway=pedestrian")
        for linie in kette(wege):
            (lon, lat), gesamt = mitte(linie)
            out.append(f"   Linie {gesamt:.0f} m von {linie[0][0]:.6f},{linie[0][1]:.6f} bis "
                       f"{linie[-1][0]:.6f},{linie[-1][1]:.6f}; Mitte entlang des Wegs: "
                       f"lon {lon:.5f}, lat {lat:.5f}")
except Exception:  # noqa: BLE001
    out.append(traceback.format_exc())
schreib()
