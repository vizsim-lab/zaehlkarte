"""Das Modell der Verkehrsmengen: ein Abschnitt (Linie) oder eine Zählstelle (Punkt) mit dem
Kennwert der Quelle – und die Regeln, die für alle Quellen gelten.

- **Kennzahl** je Quelle (`kennzahl` in der Quelldatei): `DTV` = Mittel aller Tage eines Jahres,
  `DTVw` = Mittel der Werktage, `24h` = Mittel einzelner 24-Stunden-Zählungen an Werktagen ohne
  Hochrechnung aufs Jahr. Nie ineinander umrechnen; die Kennzahl steht bei jedem Wert.
- **0 heißt „nicht gezählt“:** Fast jede Quelle füllt Abschnitte ohne Wert mit 0 (vizsim/svz,
  Issue #2) – ein Kfz-Wert 0 wird leer, Schwerverkehr 0 bleibt nur neben einem Kfz-Wert stehen.
- **Straßenklasse** A, B, L, K oder G (Gemeinde- bzw. Stadtstraße, auch: unbekannt); Staats-
  straßen (Bayern „St“, Sachsen „S“) sind L.
- **Wann ein Abschnitt in der Karte erscheint** (`minzoom`, wie in vizsim/svz): bei kleinem Maßstab
  nur das Hauptnetz – Zoom 5 ab 10.000 Kfz/24 h, 6 ab 2.000, 7 ab 1.000, sonst ab 8; Abschnitte
  ohne Wert und Kommunen erst ab Zoom 8. So bleiben die Kacheln klein, ohne dass manby nach
  Zufall Abschnitte weglässt.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

import numpy as np

KENNZAHLEN = ("DTV", "DTVw", "24h")
KLASSEN = ("A", "B", "L", "K", "G")
EBENEN = ("bund", "land", "kommune")
LEITER = ((10_000, 5), (2_000, 6), (1_000, 7))
ZOOM_KOMMUNE = 8
ZOOM_SONST = 8
NACHKOMMA = 6  # Länge/Breite auf rund 0,1 m
# Hinweise zu einzelnen Werten (Kürzel in den Kacheln, Text im Frontend)
HINWEISE = {"eine_richtung": "Wert nur einer Fahrtrichtung (die Quelle nennt für die andere "
                             "keinen)"}


@dataclass
class Abschnitt:
    """Ein Abschnitt (Linien) oder eine Zählstelle (ein Punkt): Teile in Länge/Breite."""

    teile: list[np.ndarray]  # je Teil [n, 2]; ein Punkt: ein Teil mit einer Zeile
    punkt: bool
    kfz: int | None
    sv: int | None = None  # Schwerverkehr, Fahrzeuge je Tag
    svp: float | None = None  # Anteil des Schwerverkehrs in %, nur wo die Quelle nur ihn nennt
    jahr: int | None = None
    klasse: str = "G"
    strasse: str | None = None  # Straßennummer („B 285“)
    name: str | None = None  # Name laut Quelle (Straße, Abschnitt, Zählstelle)
    kennung: str | None = None  # Nummer der Zählstelle bzw. des Abschnitts laut Quelle
    zeitraum: str | None = None  # Jahre des Mittels, wo die Quelle mehrere nennt („2020–2024“)
    hinweis: str | None = None  # Kürzel eines Hinweises zum Wert (HINWEISE)

    def geometrie(self) -> dict | None:
        """GeoJSON-Geometrie (Länge/Breite, sechs Nachkommastellen); None ohne gültige Teile."""
        if self.punkt:
            x, y = self.teile[0][0]
            if not (math.isfinite(x) and math.isfinite(y)):
                return None
            return {"type": "Point", "coordinates": [round(float(x), NACHKOMMA),
                                                     round(float(y), NACHKOMMA)]}
        linien = []
        for t in self.teile:
            t = np.round(np.asarray(t, dtype=float), NACHKOMMA)
            t = t[np.isfinite(t).all(axis=1)]
            if len(t) > 1:  # doppelte Punkte hintereinander weg
                t = t[np.r_[True, (np.diff(t, axis=0) != 0).any(axis=1)]]
            if len(t) >= 2:
                linien.append(t.tolist())
        if not linien:
            return None
        if len(linien) == 1:
            return {"type": "LineString", "coordinates": linien[0]}
        return {"type": "MultiLineString", "coordinates": linien}


def zahl(v) -> float | None:
    """Zahl aus dem Wert einer Quelle („1281.0“, „12,5“, 1281, leer, „-“): None, wenn keine."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, int | float):
        x = float(v)
    else:
        s = str(v).strip().replace(" ", "")
        if not s:
            return None
        if "," in s and "." not in s:
            s = s.replace(",", ".")
        try:
            x = float(s)
        except ValueError:
            return None
    return x if math.isfinite(x) else None


def menge(v) -> int | None:
    """Fahrzeuge je Tag als ganze Zahl; 0 und Negatives heißen „nicht gezählt“ (None)."""
    x = zahl(v)
    return None if x is None or x <= 0 else int(round(x))


def anzahl(v) -> int | None:
    """Wie `menge`, aber 0 bleibt 0 (Schwerverkehr: 0 neben einem Kfz-Wert heißt keiner)."""
    x = zahl(v)
    return None if x is None or x < 0 else int(round(x))


def kennung(v) -> str | None:
    """Nummer laut Quelle als Text: „12345.0“ -> „12345“, leer -> None."""
    if v is None:
        return None
    s = str(v).strip()
    if re.fullmatch(r"-?\d+\.0+", s):
        s = s.split(".")[0]
    return s or None


def text(v) -> str | None:
    s = " ".join(str(v).split()) if v is not None else ""
    return s or None


STRASSE = re.compile(r"^\s*(A|B|L|K|S|St|Kr|BAB)\s?(\d{1,4}[a-zA-Z]?)\b")


def klasse(v, abbildung: dict | None = None, standard: str = "G") -> str:
    """Straßenklasse aus dem Wert der Quelle: erst die Abbildung der Quelldatei (`klassen`), dann
    der Anfang einer Straßennummer („St 2294“ -> L, „B285“ -> B), sonst `standard`."""
    s = str(v).strip() if v is not None else ""
    if abbildung and s in abbildung:
        return abbildung[s]
    if s in KLASSEN:
        return s
    m = STRASSE.match(s)
    if m:
        return {"S": "L", "St": "L", "Kr": "K", "BAB": "A"}.get(m.group(1), m.group(1))
    return standard


def strasse(v) -> str | None:
    """Straßennummer einheitlich mit Leerzeichen: „B285“ -> „B 285“, „St 2294“ bleibt."""
    s = text(v)
    if not s:
        return None
    m = STRASSE.match(s)
    return f"{m.group(1)} {m.group(2)}" if m else s


def minzoom(kfz: int | None, ebene: str) -> int:
    """Ab welchem Zoom ein Abschnitt in der Karte steht (DTV-Leiter, Kommunen ab Zoom 8)."""
    z = ZOOM_SONST
    for ab, zoom in LEITER:
        if kfz is not None and kfz >= ab:
            z = zoom
            break
    return max(z, ZOOM_KOMMUNE) if ebene == "kommune" else z


def bereinige(a: Abschnitt) -> Abschnitt:
    """Regel „0 heißt nicht gezählt“ auch für den Schwerverkehr: ohne Kfz-Wert kein SV von 0."""
    if a.kfz is None and a.sv == 0:
        a.sv = None
    return a
