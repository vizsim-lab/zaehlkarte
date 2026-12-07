"""Kartendaten der Verkehrsmengen schreiben: public/data/mengen/ (gitignored, gebaut vom Workflow
„Verkehrsmengen bauen“ und mit der Seite ausgeliefert).

Vertrag mit dem Frontend (js/data/mengen.js, tests/web/vertrag.spec.js) – wer ihn ändert, zieht
beide im selben Schritt mit und erhöht VERSION (= MENGEN_VERSION in js/data/mengen.js):
- mengen/mengen.pmtiles: Vektorkacheln (MVT, gzip) mit den Ebenen `linien` (Abschnitte) und
  `punkte` (Zählstellen), Zoom `minzoom` bis `maxzoom` (darüber vergrößert die Karte). Je Objekt:
  `q` Nummer der Quelle (Stelle in `quellen`), `k` Kennzahl (DTV, DTVw, 24h), `kfz` Fahrzeuge je
  Tag (fehlt: die Quelle nennt keinen Wert), `sv` Schwerverkehr je Tag oder `svp` sein Anteil in %
  (nur wo die Quelle keinen absoluten Wert nennt), `j` Jahr, `zr` Zeitraum eines Mittels über
  mehrere Jahre, `kl` Straßenklasse (A, B, L, K, G), `s` Straßennummer, `n` Name, `id` Nummer laut
  Quelle, `h` Kürzel eines Hinweises (`hinweise`). Fehlende Werte fehlen, nie 0 oder leer.
  Wann ein Objekt erscheint, regelt die DTV-Leiter (`leiter`, `zaehlkarte.mengen.modell`).
- mengen/index.json: `version`, `erzeugt`, `datei`, `ebenen`, `minzoom`, `maxzoom`, `leiter`,
  `hinweise` (Kürzel -> Text), `anzahl` (linien, punkte, ohne_wert), `bbox` und `quellen`: je
  Quelle (in der Reihenfolge von `nr`) Code, Name, Ebene (bund, land, kommune), Land, Gemeinde-
  schlüssel (Kommunen), Kennzahl, `sv_name` (wie die Quelle ihren Schwerverkehr nennt, etwa
  „Lkw“; fehlt: Schwerverkehr), Jahre, Anzahl Linien und Punkte, Umriss, Art, Weg, Portal,
  Hinweise und Lizenzen (wie in dauer/index.json; ohne Lizenz mit `ohne_lizenz`).

Gebaut werden die Kacheln mit manby (Optionen wie tippecanoe) aus GeoJSON-Zeilen in
pipeline/data/interim/mengen/.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import date
from pathlib import Path

import numpy as np

from zaehlkarte.config import Pfade
from zaehlkarte.lizenz import ohne_lizenz
from zaehlkarte.mengen.modell import HINWEISE, LEITER, ZOOM_SONST, Abschnitt, minzoom

VERSION = 1
MINZOOM, MAXZOOM = 5, 14
DATEI = "mengen.pmtiles"


def _lizenzen(q: dict) -> list[dict]:
    return [{
        "code": q["code"],
        "titel": q.get("titel") or q["name"],
        "herausgeber": q.get("herausgeber") or q.get("traeger"),
        "lizenz": q.get("lizenz"),
        "lizenz_url": q.get("lizenz_url"),
        "herkunft_url": q.get("portal"),
        **ohne_lizenz(q),
    }]


def eigenschaften(a: Abschnitt, qi: int, q: dict) -> dict:
    """Die Eigenschaften eines Objekts in den Kacheln (kurze Namen, fehlende Werte fehlen)."""
    p = {"q": qi, "k": q["kennzahl"], "kfz": a.kfz, "sv": a.sv,
         "svp": round(a.svp, 1) if a.svp is not None else None, "j": a.jahr, "zr": a.zeitraum,
         "kl": a.klasse, "s": a.strasse, "n": a.name, "id": a.kennung, "h": a.hinweis}
    return {k: v for k, v in p.items() if v is not None}


def _box(boxen: list[list[float]]) -> list[float] | None:
    if not boxen:
        return None
    b = np.array(boxen)
    return [round(float(b[:, 0].min()), 4), round(float(b[:, 1].min()), 4),
            round(float(b[:, 2].max()), 4), round(float(b[:, 3].max()), 4)]


def schreibe(gelesen: list[tuple[dict, list[Abschnitt]]], pfade: Pfade | None = None,
             erzeugt: date | None = None, *, kacheln: bool = True) -> tuple[list[Path], list[str]]:
    """GeoJSON-Zeilen schreiben, mit manby kacheln, index.json schreiben -> (Dateien, Bericht).
    `kacheln=False`: ohne manby (Tests des Index)."""
    pfade = pfade or Pfade()
    erzeugt = erzeugt or date.today()
    ziel = pfade.karte / "mengen"
    ziel.mkdir(parents=True, exist_ok=True)
    zwischen = pfade.interim / "mengen"
    zwischen.mkdir(parents=True, exist_ok=True)
    pfad = {"linien": zwischen / "linien.geojsonl", "punkte": zwischen / "punkte.geojsonl"}
    anzahl: Counter = Counter()
    quellen_meta = []
    kfz_linien: list[int] = []
    sv_linien: list[int] = []
    with pfad["linien"].open("w", encoding="utf-8") as fl, \
            pfad["punkte"].open("w", encoding="utf-8") as fp:
        for qi, (q, abschnitte) in enumerate(gelesen):
            n: Counter = Counter()
            jahre, boxen = [], []
            for a in abschnitte:
                g = a.geometrie()
                if g is None:
                    n["ohne_form"] += 1
                    continue
                f = {"type": "Feature", "geometry": g, "properties": eigenschaften(a, qi, q),
                     "tippecanoe": {"minzoom": minzoom(a.kfz, q["ebene"])}}
                (fp if a.punkt else fl).write(json.dumps(f, ensure_ascii=False,
                                                         separators=(",", ":")) + "\n")
                art = "punkte" if a.punkt else "linien"
                n[art] += 1
                if a.kfz is None:
                    n["ohne_wert"] += 1
                elif not a.punkt:
                    kfz_linien.append(a.kfz)
                    if a.sv is not None:
                        sv_linien.append(a.sv)
                if a.jahr:
                    jahre.append(a.jahr)
                pts = np.vstack(a.teile)
                boxen.append([*pts.min(axis=0).tolist(), *pts.max(axis=0).tolist()])
            anzahl.update({k: n[k] for k in ("linien", "punkte", "ohne_wert")})
            quellen_meta.append({
                "code": q["code"], "name": q["name"], "ebene": q["ebene"], "land": q.get("land"),
                "ags": q.get("ags"), "kennzahl": q["kennzahl"], "sv_name": q.get("sv_name"),
                "jahre": [min(jahre), max(jahre)] if jahre else None,
                "linien": n["linien"], "punkte": n["punkte"], "ohne_wert": n["ohne_wert"],
                "bbox": _box(boxen), "traeger": q.get("traeger"), "art": q.get("art"),
                "weg": q.get("weg"), "portal": q.get("portal"),
                "quellenvermerk": q.get("quellenvermerk"), "lizenzen": _lizenzen(q),
                "hinweise": [" ".join(h.split()) for h in q.get("hinweise", [])],
            })
    dateien = []
    bericht = [f"Verkehrsmengen: {anzahl['linien']} Abschnitte, {anzahl['punkte']} Zählstellen "
               f"aus {len(gelesen)} Quellen ({anzahl['ohne_wert']} ohne Kfz-Wert)"]
    for name, werte in (("Kfz", kfz_linien), ("Schwerverkehr", sv_linien)):
        if werte:
            q5 = np.percentile(werte, [20, 40, 60, 80]).round(-1).astype(int).tolist()
            bericht.append(f"Verkehrsmengen: Quintile {name} der Abschnitte {q5} ({len(werte)})")
    if kacheln:
        dateien.append(_kacheln(pfad, ziel / DATEI, bericht))
    index = {
        "version": VERSION, "erzeugt": erzeugt.isoformat(), "datei": DATEI,
        "ebenen": ["linien", "punkte"], "minzoom": MINZOOM, "maxzoom": MAXZOOM,
        "leiter": [[ab, z] for ab, z in LEITER] + [[0, ZOOM_SONST]],
        "hinweise": HINWEISE,
        "anzahl": {k: anzahl[k] for k in ("linien", "punkte", "ohne_wert")},
        "bbox": _box([m["bbox"] for m in quellen_meta if m["bbox"]]),
        "quellen": quellen_meta,
    }
    (ziel / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
    dateien.append(ziel / "index.json")
    return dateien, bericht


def _kacheln(pfad: dict[str, Path], ziel: Path, bericht: list[str]) -> Path:
    import manby

    daten = {name: str(p) for name, p in pfad.items() if p.stat().st_size}
    manby.tile(daten, str(ziel), minimum_zoom=MINZOOM, maximum_zoom=MAXZOOM,
               no_feature_limit=True, no_tile_size_limit=True, quiet=True, name="Verkehrsmengen",
               attribution="Verkehrsmengen: BASt, Straßenbauverwaltungen der Länder, Städte "
                           "– Lizenzen in der Zählkarte")
    bericht.append(f"Verkehrsmengen: {ziel.name} {ziel.stat().st_size / 1e6:.1f} MB")
    return ziel
