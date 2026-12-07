"""Adapter `tabelle`: Zählstellen als Punkte aus einer Tabelle mit Koordinaten – CSV (Baden-
Württemberg, MobiData BW) oder Excel (BASt, Autobahnen und Bundesstraßen).

Schlüssel der Quelldatei:
- `urls`: die Dateien (mehrere: zusammen); oder `ckan: {basis, datensatz, muster}` – dann die
  jüngste Ressource des Datensatzes, deren URL auf `muster` passt (MobiData BW legt die Tabelle mit
  dem Stand im Dateinamen ab; die URL ändert sich mit jeder Fassung).
- `blatt`: Name des Excel-Blatts; `x`, `y`: die Spalten der Koordinaten; `epsg`: ihr
  Bezugssystem (4326: Länge/Breite; 25832: UTM 32 – bei der BASt bundesweit, auch mit
  erweitertem Ostwert).
- `felder`, `klassen`, `klasse_standard` wie in `zaehlkarte.mengen.quelle`; für die Straßennummer
  aus zwei Spalten (Klasse und Nummer, Baden-Württemberg) `strasse_aus: [klasse, nummer]`.

Die Dateien liegen unverändert unter pipeline/data/raw/<code>/ (`daten_1.<endung>` …).
"""

from __future__ import annotations

import re
import urllib.parse
from pathlib import Path

import numpy as np

from zaehlkarte import abruf
from zaehlkarte.config import Pfade
from zaehlkarte.mengen import formate
from zaehlkarte.mengen.modell import Abschnitt, zahl
from zaehlkarte.mengen.quelle import Bericht, abschnitt
from zaehlkarte.projektion import aus_epsg
from zaehlkarte.shapefile import PUNKT, Form


def _urls(q: dict) -> list[str]:
    if "urls" in q:
        return list(q["urls"])
    from zaehlkarte import ckan

    k = q["ckan"]
    treffer = [r for r in ckan.paket(k["basis"], k["datensatz"], wege=("dcat",))["resources"]
               if re.search(k["muster"], r.get("url") or "")]
    if not treffer:
        raise ValueError(f"{q['code']}: keine Ressource auf {k['muster']} in {k['datensatz']}")
    neueste = max(treffer, key=lambda r: (r.get("last_modified") or r.get("created") or "",
                                          r["url"]))
    return [neueste["url"]]


def _endung(url: str) -> str:
    return Path(urllib.parse.urlsplit(url).path).suffix.lower() or ".dat"


def hole(q: dict, pfade: Pfade) -> list[str]:
    """Erst alles neu laden (`neu_*`), dann den alten Stand ersetzen – scheitert ein Abruf (etwa
    die CKAN-API mit 502, 07.12.2026), bleibt der alte Stand aus dem Cache für den Bau."""
    ordner = pfade.roh / q["code"]
    for rest in ordner.glob("neu_*"):
        rest.unlink()
    geladen = [(i, url, abruf.lade(url, ordner / f"neu_{i}{_endung(url)}"))
               for i, url in enumerate(_urls(q), start=1)]
    for alt in ordner.glob("daten_*"):
        alt.unlink()
    log = []
    for i, url, neu in geladen:
        ziel = neu.rename(ordner / f"daten_{i}{_endung(url)}")
        (ordner / f"daten_{i}.url").write_text(url + "\n", encoding="utf-8")
        log.append(f"{q['code']}: {url} -> {ziel.name} ({ziel.stat().st_size / 1e6:.1f} MB)")
    return log


def dateien(q: dict, pfade: Pfade) -> list[Path]:
    ordner = pfade.roh / q["code"]
    d = sorted(p for p in ordner.glob("daten_*") if p.suffix not in (".url", ".teil"))
    if not d:
        raise FileNotFoundError(f"{ordner}: keine Daten (zaehlkarte mengen fetch)")
    return d


def zeilen(q: dict, pfad: Path) -> list[dict]:
    if pfad.suffix in (".xlsx", ".xlsm"):
        return formate.excel_zeilen(pfad, q.get("blatt", 0))
    return formate.csv_zeilen(pfad)


def lese(q: dict, pfade: Pfade, bericht: Bericht) -> list[Abschnitt]:
    proj = aus_epsg(q.get("epsg", 4326))
    out = []
    for pfad in dateien(q, pfade):
        for z in zeilen(q, pfad):
            x, y = zahl(z.get(q["x"])), zahl(z.get(q["y"]))
            form = None
            if x is not None and y is not None:
                if proj is not None and x > 10_000_000:  # Ostwert mit Zonenkennziffer (32…)
                    x -= (x // 1_000_000) * 1_000_000
                p = np.array([[x, y]], dtype=float)
                form = formate.nach_lonlat(Form(PUNKT, (x, y, x, y), [p]), proj)
            extra = None
            if sa := q.get("strasse_aus"):
                teile = [str(z.get(s) or "").strip() for s in sa]
                extra = {"strasse": " ".join(t for t in teile if t) or None}
            if a := abschnitt(z, form, q, bericht, extra=extra):
                out.append(a)
    return out
