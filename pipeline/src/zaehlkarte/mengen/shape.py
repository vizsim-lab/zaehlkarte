"""Adapter `shape`: Verkehrsmengen aus einem Shapefile im ZIP (INSPIRE-Downloaddienste von
Niedersachsen und Sachsen, opengeodata.nrw.de).

Schlüssel der Quelldatei: `url` (das ZIP), `shapefile` (Name des Shapefiles ohne Endung; nur
nötig, wenn das ZIP mehrere enthält), `felder`, `klassen`, `klasse_standard` wie in
`zaehlkarte.mengen.quelle`. Das Bezugssystem steht in der .prj (UTM auf ETRS89 oder Gauß-Krüger,
`zaehlkarte.projektion`). Das ZIP liegt unverändert unter pipeline/data/raw/<code>/daten.zip.
"""

from __future__ import annotations

from zaehlkarte import abruf, shapefile
from zaehlkarte.config import Pfade
from zaehlkarte.mengen import formate
from zaehlkarte.mengen.modell import Abschnitt
from zaehlkarte.mengen.quelle import Bericht, abschnitt
from zaehlkarte.projektion import aus_prj


def hole(q: dict, pfade: Pfade) -> list[str]:
    ziel = abruf.lade(q["url"], pfade.roh / q["code"] / "daten.zip")
    return [f"{q['code']}: {ziel.name} ({ziel.stat().st_size / 1e6:.1f} MB)"]


def lies(q: dict, pfade: Pfade) -> shapefile.Shapefile:
    return shapefile.lese_zip(pfade.roh / q["code"] / "daten.zip", q.get("shapefile"))


def lese(q: dict, pfade: Pfade, bericht: Bericht) -> list[Abschnitt]:
    shp = lies(q, pfade)
    if not shp.prj:
        raise ValueError(f"{q['code']}: das Shapefile hat keine .prj – Bezugssystem unbekannt")
    proj = aus_prj(shp.prj)
    out = []
    for form, satz in zip(shp.formen, shp.saetze, strict=True):
        if satz is None:
            continue
        if form is not None:
            form = formate.nach_lonlat(form, proj)
        if a := abschnitt(satz, form, q, bericht):
            out.append(a)
    return out
