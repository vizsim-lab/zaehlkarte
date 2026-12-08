"""Adapter `wfs`: Verkehrsmengen aus einem WFS – GeoJSON oder GML, Linien oder Punkte, eine oder
mehrere Ebenen; Werte auch aus einer zweiten Ebene (Berlin: Lkw, Thüringen: alle Werte).

Schlüssel der Quelldatei:
- `dienst`: URL des WFS; `version` (Standard 2.0.0); `format` (outputFormat, etwa
  `application/json` oder `GEOJSON` bei ArcGIS; fehlt es: GML, wie der Dienst liefert); `srs`
  (srsName; ohne Angabe das Bezugssystem des Dienstes – bei GML wird es aus der Antwort gelesen).
- `ebenen`: die Typnamen mit Form und Werten (mehrere: zusammen, Hamburg: Hauptverkehrsstraßen
  und Autobahnen).
- `felder`, `klassen`, `klasse_standard`: wie in `zaehlkarte.mengen.quelle`.
- `werte` (optional): eine Ebene ohne brauchbare Form, deren Werte über gemeinsame Felder
  (`schluessel`) dazukommen – `felder` darin wie oben. Je Schlüssel zählt der erste Satz.
- `breite_laenge: true`: die Quelle liefert Breite vor Länge (nur nötig, wenn ein Dienst das bei
  EPSG:4326 tut; die Prüfung auf Deutschland fiele sonst durch).

Alles wie geliefert unter pipeline/data/raw/<code>/<ebene>.json bzw. .gml.
"""

from __future__ import annotations

from zaehlkarte.config import Pfade
from zaehlkarte.mengen import formate
from zaehlkarte.mengen.modell import Abschnitt
from zaehlkarte.mengen.quelle import Bericht, abschnitt


def _ebenen(q: dict) -> list[str]:
    return list(q["ebenen"]) + ([q["werte"]["ebene"]] if q.get("werte") else [])


def hole(q: dict, pfade: Pfade) -> list[str]:
    ordner = pfade.roh / q["code"]
    log = []
    for typ in _ebenen(q):
        p = formate.hole_wfs(ordner, q["dienst"], typ, version=str(q.get("version", "2.0.0")),
                             format_=q.get("format"), srs=q.get("srs"))
        log.append(f"{q['code']}: {typ} -> {p.name} ({p.stat().st_size / 1e6:.1f} MB)")
    return log


def _schluessel(props: dict, felder: list[str]) -> tuple:
    return tuple(str(props.get(f, "")).strip().removesuffix(".0") for f in felder)


def lese(q: dict, pfade: Pfade, bericht: Bericht) -> list[Abschnitt]:
    ordner = pfade.roh / q["code"]
    werte: dict[tuple, dict] = {}
    if w := q.get("werte"):
        objekte, _ = formate.objekte_wfs(formate.wfs_datei(ordner, w["ebene"]))
        for props, _ in objekte:
            werte.setdefault(_schluessel(props, w["schluessel"]), props)
    out: list[Abschnitt] = []
    for typ in q["ebenen"]:
        objekte, srs = formate.objekte_wfs(formate.wfs_datei(ordner, typ))
        proj = formate.projektion_aus_srs(srs or q.get("srs"))
        for props, form in objekte:
            extra = None
            if w:
                gefunden = werte.get(_schluessel(props, w["schluessel"]))
                if gefunden is None:
                    bericht.zaehler["ohne Satz in der Werte-Ebene"] += 1
                extra = {k: (gefunden or {}).get(spalte) for k, spalte in w["felder"].items()}
            if form is not None:
                form = formate.nach_lonlat(form, proj, lat_lon=bool(q.get("breite_laenge")))
            if a := abschnitt(props, form, q, bericht, extra=extra):
                out.append(a)
    return out
