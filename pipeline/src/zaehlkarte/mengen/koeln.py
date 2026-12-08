"""Adapter `koeln`: Köln, „KFZ Zählstellen und Werte“ – Werte der Knotenpunktzählungen auf den
Kanten eines VISUM-Netzexports (Shapefile im ZIP, Gauß-Krüger Zone 2 auf DHDN, mit TOWGS84 in der
.prj).

Je Kante und Jahr ein Wert je Richtung: `K_<Jahr>_24H` (Hinrichtung) und `R_K_<Jahr>…`
(Gegenrichtung; dBASE kürzt die Namen, etwa `R_K_2016~2`). Laut Stadt DTVw (Kfz an Werktagen),
hochgerechnet aus Videozählungen (6–10, 11–14 und 15–19 Uhr). Die meisten Kanten sind reines Netz
ohne Werte und fallen weg.

Je Kante (wie in vizsim/svz): das jüngste Jahr, in dem beide Richtungen einen Wert haben – deren
Summe ist der Querschnitt; sonst das jüngste Jahr mit einer Richtung, dann mit dem Hinweis „nur
eine Fahrtrichtung“ (eine Einbahnstraße oder eine nicht gezählte Gegenrichtung – das sagt die
Quelle nicht). Keine Straßenklasse in der Quelle: G; Name = `STR_NAME`, Kennung = `NO`.

Schlüssel der Quelldatei: `url`, `shapefile` (das Shapefile der Kanten). Ablage wie beim Adapter
`shape`.
"""

from __future__ import annotations

import re

from zaehlkarte.config import Pfade
from zaehlkarte.mengen import formate, shape
from zaehlkarte.mengen.modell import Abschnitt, zahl
from zaehlkarte.mengen.quelle import Bericht, abschnitt
from zaehlkarte.projektion import aus_prj

HIN = re.compile(r"^K_(\d{4})_24H$")
RUECK = re.compile(r"^R_K_(\d{4})")

hole = shape.hole


def waehle(satz: dict) -> tuple[int | None, int | None, bool]:
    """(Wert, Jahr, nur eine Richtung) einer Kante – siehe Kopf."""
    hin = {int(m[1]): k for k in satz if (m := HIN.match(k))}
    rueck = {int(m[1]): k for k in satz if (m := RUECK.match(k))}
    jahre = sorted(set(hin) | set(rueck), reverse=True)
    for beide in (True, False):
        for j in jahre:
            h = zahl(satz.get(hin.get(j)))
            r = zahl(satz.get(rueck.get(j)))
            h = h if h and h > 0 else None
            r = r if r and r > 0 else None
            if (h is not None and r is not None) if beide else (h is not None or r is not None):
                return int(round((h or 0) + (r or 0))), j, not beide
    return None, None, False


def lese(q: dict, pfade: Pfade, bericht: Bericht) -> list[Abschnitt]:
    shp = shape.lies(q, pfade)
    if not shp.prj:
        raise ValueError(f"{q['code']}: das Shapefile hat keine .prj – Bezugssystem unbekannt")
    proj = aus_prj(shp.prj)
    out = []
    for form, satz in zip(shp.formen, shp.saetze, strict=True):
        if satz is None:
            continue
        wert, jahr, eine = waehle(satz)
        if wert is None:
            bericht.zaehler["Kanten ohne Wert (reines Netz)"] += 1
            continue
        if form is not None:
            form = formate.nach_lonlat(form, proj)
        a = abschnitt(satz, form, q, bericht, extra={"kfz": wert, "jahr": jahr})
        if a:
            if eine:
                a.hinweis = "eine_richtung"
                bericht.zaehler["nur eine Fahrtrichtung mit Wert"] += 1
            out.append(a)
    return out
