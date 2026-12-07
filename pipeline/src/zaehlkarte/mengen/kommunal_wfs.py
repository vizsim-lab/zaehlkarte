"""Adapter `kommunal_wfs`: Städte, die je Fahrzeugart eine WFS-Ebene veröffentlichen (Düsseldorf,
Frankfurt am Main) – Kfz aus einer Ebene, der Schwerverkehr als Summe der Ebenen, die die Quelle
dafür nennt (`sv_ebenen`; Düsseldorf: Lkw ohne und mit Anhänger und Busse, Frankfurt: Lkw mit und
ohne Anhänger – der Hinweis an der Quelle sagt, was jeweils dazugehört).

Die Ebenen teilen die Abschnitte: verbunden über eine gemeinsame Nummer (`verbinde: feld`, in
Frankfurt `str_nr` – dort ist die Digitalisierrichtung zwischen den Ebenen teils gedreht) oder
über die identische Form (`verbinde: form`, Düsseldorf: eigene IDs je Ebene).

Der Wert je Abschnitt (`wert`):
- `spalte`: eine Spalte (Frankfurt `mittl_bel`); Jahr aus `jahr_aus_datum` (Zähltag, Frankfurt
  `zaehldatum`);
- `spalten`: mehrere der Reihe nach, die erste mit Wert gilt (Düsseldorf: Mittel der letzten fünf,
  sonst zehn Jahre) – dazu je Spalte die Spalte mit dem Zeitraum („2020 - 2024“); Jahr = dessen
  Ende, `zeitraum` = der Zeitraum.

Weitere Schlüssel: `dienst`, `version`, `format`, `srs`, `kfz_ebene`, `felder` (Name, Straße,
Kennung), `klasse_standard`, `zeitraum` (die Jahre des Mittels, wenn sie für alle gleich sind und
nicht in den Daten stehen). Straßenklasse und -nummer aus dem Namen („Autobahn A46“, „B 8“),
sonst G. Ablage wie beim Adapter `wfs`.
"""

from __future__ import annotations

import re
from datetime import date

import numpy as np

from zaehlkarte.config import Pfade
from zaehlkarte.mengen import formate
from zaehlkarte.mengen.modell import Abschnitt, zahl
from zaehlkarte.mengen.quelle import Bericht, abschnitt

ENDJAHR = re.compile(r"(\d{4})\s*$")
JAHRE = re.compile(r"(\d{4})\D+(\d{4})")
STRASSE_IM_NAMEN = re.compile(r"\b(A|B|L|K)\s?(\d{1,4}[a-z]?)\b")


def hole(q: dict, pfade: Pfade) -> list[str]:
    ordner = pfade.roh / q["code"]
    log = []
    for typ in [q["kfz_ebene"], *q.get("sv_ebenen", [])]:
        p = formate.hole_wfs(ordner, q["dienst"], typ, version=str(q.get("version", "2.0.0")),
                             format_=q.get("format"), srs=q.get("srs"))
        log.append(f"{q['code']}: {typ} -> {p.name} ({p.stat().st_size / 1e6:.1f} MB)")
    return log


def _wert(props: dict, w: dict) -> tuple[float | None, int | None, str | None]:
    """(Wert, Jahr, Zeitraum) eines Abschnitts laut `wert` der Quelldatei."""
    if "spalte" in w:
        x = zahl(props.get(w["spalte"]))
        jahr = None
        if d := w.get("jahr_aus_datum"):
            try:
                jahr = date.fromisoformat(str(props.get(d) or "")[:10]).year
            except ValueError:
                jahr = None
        return x, jahr, None
    for spalte, zeitraum_spalte in w["spalten"]:
        x = zahl(props.get(spalte))
        if x is not None:
            zr = str(props.get(zeitraum_spalte) or "")
            m, e = JAHRE.search(zr), ENDJAHR.search(zr)
            return (x, int(e[1]) if e else None,
                    f"{m[1]}–{m[2]}" if m else None)
    return None, None, None


def _schluessel(props: dict, form, q: dict):
    if q["verbinde"] == "form":
        if form is None:
            return None
        return tuple(np.round(np.vstack(form.teile), 7).ravel().tolist())
    v = zahl(props.get(q["verbinde"]))
    return int(v) if v is not None else None


def lese(q: dict, pfade: Pfade, bericht: Bericht) -> list[Abschnitt]:
    ordner = pfade.roh / q["code"]
    sv: dict = {}
    mit_sv: set = set()
    for typ in q.get("sv_ebenen", []):
        objekte, _ = formate.objekte_wfs(formate.wfs_datei(ordner, typ))
        gesehen = set()
        for props, form in objekte:
            k = _schluessel(props, form, q)
            if k is None or k in gesehen:
                continue
            gesehen.add(k)
            x, _, _ = _wert(props, q["wert"])
            if x is not None:
                sv[k] = sv.get(k, 0.0) + x
                mit_sv.add(k)
    objekte, srs = formate.objekte_wfs(formate.wfs_datei(ordner, q["kfz_ebene"]))
    proj = formate.projektion_aus_srs(srs or q.get("srs"))
    out = []
    for props, form in objekte:
        x, jahr, zeitraum = _wert(props, q["wert"])
        if x is None or not x > 0:
            bericht.zaehler["Abschnitte ohne Kfz-Wert (nicht in der Karte)"] += 1
            continue
        k = _schluessel(props, form, q)
        name = props.get(q.get("felder", {}).get("name", "")) or ""
        m = STRASSE_IM_NAMEN.search(str(name))
        extra = {"kfz": x, "jahr": jahr,
                 "sv": round(sv[k]) if k in mit_sv else None,
                 "strasse": f"{m[1]} {m[2]}" if m else None,
                 "klasse": m[1] if m else None}
        if form is not None:
            form = formate.nach_lonlat(form, proj, lat_lon=bool(q.get("breite_laenge")))
        if a := abschnitt(props, form, q, bericht, extra=extra):
            a.zeitraum = zeitraum or q.get("zeitraum")
            if k not in mit_sv:
                bericht.zaehler["ohne Schwerverkehr in den Ebenen dazu"] += 1
            out.append(a)
    return out
