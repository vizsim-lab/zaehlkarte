"""Formate der Verkehrsmengen holen und lesen – WFS (GeoJSON oder GML), Shapefile im ZIP, CSV und
Excel –, ohne Geo-Bibliothek. Jede Anfrage über `zaehlkarte.abruf` (robots.txt).

Rohdaten liegen unverändert unter pipeline/data/raw/<code>/ – je WFS-Ebene eine Datei
(`<ebene>.json` bzw. `.gml`, Name aus dem Typnamen). Gelesen wird je Objekt
(Eigenschaften, Form): die Form als `Form` aus `zaehlkarte.shapefile` in den Koordinaten der
Quelle; `nach_lonlat` rechnet sie mit `zaehlkarte.projektion` um.
"""

from __future__ import annotations

import csv
import io
import json
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from pathlib import Path

import numpy as np

from zaehlkarte import abruf
from zaehlkarte.projektion import Projektion, aus_epsg
from zaehlkarte.shapefile import FLAECHE, LINIE, PUNKT, Form

Objekt = tuple[dict, Form | None]


def dateiname(typ: str, endung: str) -> str:
    """Ablage einer WFS-Ebene: „BAYSIS_Verkehrsdaten:svz2021_zaehlstellenbereiche“ ->
    „svz2021_zaehlstellenbereiche.json“."""
    return re.sub(r"[^A-Za-z0-9_.-]", "_", typ.rsplit(":", 1)[-1]) + endung


def hole_wfs(ziel_ordner: Path, dienst: str, typ: str, *, version: str = "2.0.0",
             format_: str | None = "application/json", srs: str | None = None,
             timeout: float = 600) -> Path:
    """GetFeature für eine Ebene, die Antwort unverändert nach `ziel_ordner` (JSON oder GML).
    Ein Dienst, der statt Daten einen Fehler (ExceptionReport) liefert, ist ein Fehler."""
    params = {"service": "WFS", "version": version, "request": "GetFeature",
              ("typeNames" if version >= "2.0.0" else "typeName"): typ}
    if srs:
        params["srsName"] = srs
    if format_:
        params["outputFormat"] = format_
    r = abruf.hole(dienst, params=params, timeout=timeout)
    anfang = r.content[:2000].lstrip()
    if b"ExceptionReport" in anfang or b"ServiceException" in anfang:
        raise ValueError(f"{typ}: der Dienst meldet einen Fehler: {anfang[:300]!r}")
    endung = ".json" if anfang[:1] in (b"{", b"[") else ".gml"
    ziel_ordner.mkdir(parents=True, exist_ok=True)
    ziel = ziel_ordner / dateiname(typ, endung)
    for alt in ziel_ordner.glob(dateiname(typ, ".*")):
        alt.unlink()
    ziel.write_bytes(r.content)
    return ziel


def wfs_datei(ordner: Path, typ: str) -> Path:
    """Die Rohdatei einer WFS-Ebene (JSON oder GML)."""
    for endung in (".json", ".gml"):
        if (p := ordner / dateiname(typ, endung)).is_file():
            return p
    raise FileNotFoundError(f"{ordner}: {typ} fehlt (zaehlkarte mengen fetch)")


# --- GeoJSON ----------------------------------------------------------------------------------


def _form_aus_geojson(g: dict | None) -> Form | None:
    if not g or not g.get("type"):
        return None
    t, c = g["type"], g.get("coordinates")
    if t == "Point":
        p = np.array([c[:2]], dtype=float)
        return Form(PUNKT, (*p[0], *p[0]), [p])
    if t == "MultiPoint" and c:
        p = np.array([c[0][:2]], dtype=float)
        return Form(PUNKT, (*p[0], *p[0]), [p])
    if t == "LineString":
        teile = [np.array([q[:2] for q in c], dtype=float)]
    elif t == "MultiLineString":
        teile = [np.array([q[:2] for q in linie], dtype=float) for linie in c if linie]
    elif t in ("Polygon", "MultiPolygon"):
        ringe = c if t == "Polygon" else [r for poly in c for r in poly]
        teile = [np.array([q[:2] for q in r], dtype=float) for r in ringe if r]
        return Form(FLAECHE, _box(teile), teile)
    else:
        return None
    teile = [x for x in teile if len(x)]
    return Form(LINIE, _box(teile), teile) if teile else None


def _box(teile: list[np.ndarray]) -> tuple[float, float, float, float]:
    alle = np.vstack(teile) if teile else np.zeros((1, 2))
    return (*alle.min(axis=0).tolist(), *alle.max(axis=0).tolist())


def geojson(pfad: Path) -> list[Objekt]:
    """Objekte einer GeoJSON-FeatureCollection (Koordinaten wie geliefert)."""
    dok = json.loads(pfad.read_bytes())
    return [(f.get("properties") or {}, _form_aus_geojson(f.get("geometry")))
            for f in dok.get("features", [])]


# --- GML (WFS 1.1/2.0) --------------------------------------------------------------------------

_GEOM = {"Point", "LineString", "LineStringSegment", "MultiCurve", "MultiLineString", "Curve",
         "MultiPoint", "Polygon", "MultiSurface", "Surface", "MultiPolygon", "LinearRing",
         "CompositeCurve"}


def _lokal(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _zahlen(elem: ET.Element, dim: int) -> np.ndarray:
    name = _lokal(elem.tag)
    if name == "coordinates":  # GML 2: „x,y x,y“
        werte = [float(v) for paar in (elem.text or "").split() for v in paar.split(",")[:2]]
        return np.array(werte, dtype=float).reshape(-1, 2)
    werte = np.array((elem.text or "").split(), dtype=float)
    dim = int(elem.get("srsDimension") or elem.get("dimension") or dim)
    return werte.reshape(-1, dim)[:, :2]


def _form_aus_gml(g: ET.Element) -> tuple[Form | None, str | None]:
    """Form und srsName eines GML-Geometrieelements (Linien, Punkte; Flächen nur als Ringe)."""
    srs = g.get("srsName")
    dim = int(g.get("srsDimension") or 2)
    linien, punkte, ringe = [], [], []
    for e in g.iter():
        n = _lokal(e.tag)
        if n in ("LineString", "LineStringSegment"):
            for k in e:
                if _lokal(k.tag) in ("posList", "coordinates"):
                    linien.append(_zahlen(k, dim))
                elif _lokal(k.tag) == "pos":  # einzelne Punkte hintereinander
                    linien.append(np.vstack([_zahlen(p, dim) for p in e if _lokal(p.tag) == "pos"]))
                    break
        elif n == "Point":
            for k in e:
                if _lokal(k.tag) in ("pos", "coordinates"):
                    punkte.append(_zahlen(k, dim)[:1])
        elif n == "LinearRing":
            for k in e:
                if _lokal(k.tag) in ("posList", "coordinates"):
                    ringe.append(_zahlen(k, dim))
    if linien:
        return Form(LINIE, _box(linien), linien), srs
    if punkte:
        return Form(PUNKT, _box(punkte), [punkte[0]]), srs
    if ringe:
        return Form(FLAECHE, _box(ringe), ringe), srs
    return None, srs


def gml(pfad: Path) -> tuple[list[Objekt], str | None]:
    """Objekte einer WFS-Antwort in GML (Eigenschaften als Text, eine Geometrie je Objekt) und das
    Bezugssystem (srsName der ersten Geometrie)."""
    objekte: list[Objekt] = []
    srs_alle: str | None = None
    for _, elem in ET.iterparse(str(pfad), events=("end",)):
        name = _lokal(elem.tag)
        if name not in ("member", "featureMember", "featureMembers"):
            continue
        for objekt in list(elem):
            props: dict = {}
            form = None
            for k in objekt:
                kinder = list(k)
                if kinder and _lokal(kinder[0].tag) in _GEOM:
                    form, srs = _form_aus_gml(kinder[0])
                    srs_alle = srs_alle or srs
                elif not kinder:
                    props[_lokal(k.tag)] = (k.text or "").strip()
            objekte.append((props, form))
        elem.clear()
    return objekte, srs_alle


# --- Umrechnen ----------------------------------------------------------------------------------


def projektion_aus_srs(srs: str | None) -> Projektion | None:
    """Projektion zu einem srsName („EPSG:25833“, „urn:ogc:def:crs:EPSG::25832“,
    „http://www.opengis.net/def/crs/EPSG/0/25832“); None bei Länge/Breite oder ohne Angabe."""
    if not srs or srs.upper() in ("CRS:84", "OGC:CRS84"):
        return None
    m = re.search(r"(\d{4,5})\s*$", srs)
    return aus_epsg(int(m[1])) if m else None


def nach_lonlat(form: Form, proj: Projektion | None, *, lat_lon: bool = False) -> Form:
    """Die Form in Länge/Breite: projizierte Koordinaten zurückrechnen; `lat_lon`: die Quelle
    liefert Breite vor Länge (EPSG:4326 in GML)."""
    if proj is None:
        teile = [t[:, ::-1].copy() if lat_lon else t for t in form.teile]
    else:
        teile = [np.column_stack(proj.zurueck(t[:, 0], t[:, 1])) for t in form.teile]
    return Form(form.art, _box(teile), teile)


# --- Tabellen -----------------------------------------------------------------------------------


def csv_zeilen(pfad: Path) -> list[dict[str, str]]:
    """Zeilen einer CSV (UTF-8, sonst Windows-1252; Trennzeichen aus der ersten Zeile)."""
    roh = pfad.read_bytes()
    try:
        textinhalt = roh.decode("utf-8-sig")
    except UnicodeDecodeError:
        textinhalt = roh.decode("cp1252")
    erste = textinhalt.split("\n", 1)[0]
    trenner = ";" if erste.count(";") > erste.count(",") else ","
    return list(csv.DictReader(io.StringIO(textinhalt), delimiter=trenner))


def excel_zeilen(pfad: Path, blatt: str | int = 0, kopfzeile: int | None = None
                 ) -> list[dict[str, object]]:
    """Zeilen eines Excel-Blatts als dict (Kopf: die erste Zeile mit mindestens drei Texten, oder
    `kopfzeile`, von 1 gezählt). Leere Zeilen fallen weg."""
    import openpyxl

    mappe = openpyxl.load_workbook(pfad, read_only=True, data_only=True)
    ws = mappe[blatt] if isinstance(blatt, str) else mappe.worksheets[blatt]
    zeilen = list(ws.iter_rows(values_only=True))
    mappe.close()
    if kopfzeile is None:
        kopfzeile = next(i for i, z in enumerate(zeilen, start=1)
                         if sum(isinstance(v, str) and v.strip() != "" for v in z) >= 3)
    kopf = [str(v).strip() if v is not None else f"_{i}"
            for i, v in enumerate(zeilen[kopfzeile - 1])]
    return [dict(zip(kopf, z, strict=False)) for z in zeilen[kopfzeile:]
            if any(v is not None and str(v).strip() != "" for v in z)]


def objekte_wfs(pfad: Path) -> tuple[list[Objekt], str | None]:
    """Objekte einer WFS-Rohdatei, gleich ob JSON oder GML; dazu das Bezugssystem (JSON: aus
    `crs`, sonst None = Länge/Breite)."""
    if pfad.suffix == ".json":
        dok = json.loads(pfad.read_bytes())
        crs = ((dok.get("crs") or {}).get("properties") or {}).get("name")
        return ([(f.get("properties") or {}, _form_aus_geojson(f.get("geometry")))
                 for f in dok.get("features", [])], crs)
    return gml(pfad)


def eigenschaften(objekte: list[Objekt]) -> Iterator[dict]:
    for props, _ in objekte:
        yield props
