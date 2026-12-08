"""Adapter `st`: Sachsen-Anhalt – das Straßennetz aus dem WFS des Geodatenportals (nur Form, je
Abschnitt die Netzknoten `vnk`/`nnk`) und die Werte der SVZ aus dem Ergebnis-Excel der
Landesstraßenbaubehörde (Blatt mit `VonNK`/`NachNK`), verbunden über die beiden Netzknoten. Netz
und Werte haben verschiedene Lizenzen (`netz` in der Quelldatei, mengen/site.py).

Wie in vizsim/svz: Ein Zählabschnitt des Excels kommt nur in die Karte, wenn genau ein
Netzabschnitt dieselben Netzknoten hat (2021: rund 1.180 von 1.430); Zählabschnitte über mehrere
Netzabschnitte fehlen – sie aus Teilen zusammenzusetzen hieße, die Lage zu erfinden.

Schlüssel der Quelldatei: `dienst`, `srs`, `ebenen` (die Netzklassen), `werte_url`, `blatt`,
`felder` (Spalten des Excels), `klasse_standard`. Ablage: die Ebenen wie beim Adapter `wfs`, das
Excel als pipeline/data/raw/<code>/werte.xlsx.
"""

from __future__ import annotations

from zaehlkarte import abruf
from zaehlkarte.config import Pfade
from zaehlkarte.mengen import formate
from zaehlkarte.mengen.modell import Abschnitt, zahl
from zaehlkarte.mengen.quelle import Bericht, abschnitt


def _knoten(v) -> str:
    x = zahl(v)
    return str(int(x)) if x is not None else ""


def hole(q: dict, pfade: Pfade) -> list[str]:
    ordner = pfade.roh / q["code"]
    log = []
    for typ in q["ebenen"]:
        p = formate.hole_wfs(ordner, q["dienst"], typ, version=str(q.get("version", "2.0.0")),
                             format_=q.get("format"), srs=q.get("srs"))
        log.append(f"{q['code']}: {typ} -> {p.name} ({p.stat().st_size / 1e6:.1f} MB)")
    ziel = abruf.lade(q["werte_url"], ordner / "werte.xlsx")
    log.append(f"{q['code']}: Werte -> {ziel.name} ({ziel.stat().st_size / 1e6:.1f} MB)")
    return log


def lese(q: dict, pfade: Pfade, bericht: Bericht) -> list[Abschnitt]:
    ordner = pfade.roh / q["code"]
    netz: dict[str, tuple] = {}
    doppelt: set[str] = set()
    for typ in q["ebenen"]:
        objekte, srs = formate.objekte_wfs(formate.wfs_datei(ordner, typ))
        proj = formate.projektion_aus_srs(srs or q.get("srs"))
        for props, form in objekte:
            k = f"{_knoten(props.get('vnk'))}_{_knoten(props.get('nnk'))}"
            if k in netz:
                doppelt.add(k)
                continue
            netz[k] = (form, proj)
    out = []
    gesehen: set[str] = set()
    for z in formate.excel_zeilen(ordner / "werte.xlsx", q.get("blatt", 0)):
        k = f"{_knoten(z.get('VonNK'))}_{_knoten(z.get('NachNK'))}"
        if k in gesehen:
            continue
        gesehen.add(k)
        if k not in netz:
            bericht.zaehler["Zählabschnitt ohne Netzabschnitt mit denselben Netzknoten"] += 1
            continue
        form, proj = netz[k]
        if k in doppelt:
            bericht.zaehler["Netzknoten mehrfach im Netz (erster Abschnitt genommen)"] += 1
        if form is not None:
            form = formate.nach_lonlat(form, proj)
        if a := abschnitt(z, form, q, bericht):
            out.append(a)
    return out
