"""Shapefiles lesen, ohne Geo-Bibliothek: Formen (.shp), Sachdaten (.dbf), Projektion (.prj).

Gelesen werden die Formtypen, die die Quellen der Zählkarte liefern: Punkte (1, 11, 21), Linien
(3, 13, 23) und Flächen (5, 15, 25) – Z- und M-Werte fallen weg. Je Satz kommen die Teile (Linien
bzw. Ringe) als Arrays [n, 2] in den Koordinaten der Datei; welche das sind, sagt die .prj
(`zaehlkarte.projektion.aus_prj`). Formatbeschreibung: ESRI Shapefile Technical Description
(1998). Gelöschte dBASE-Sätze und leere Formen bleiben als None stehen, damit Form und Satz
zusammenpassen.
"""

from __future__ import annotations

import struct
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

PUNKT, LINIE, FLAECHE = "punkt", "linie", "flaeche"
ART = {1: PUNKT, 11: PUNKT, 21: PUNKT, 3: LINIE, 13: LINIE, 23: LINIE, 5: FLAECHE, 15: FLAECHE,
       25: FLAECHE}


@dataclass
class Form:
    art: str  # punkt | linie | flaeche
    box: tuple[float, float, float, float]  # xmin, ymin, xmax, ymax
    teile: list[np.ndarray]  # je Teil [n, 2]; ein Punkt: ein Teil mit einer Zeile


def dbf(daten: bytes, kodierung: str) -> list[dict[str, str] | None]:
    """Sätze einer dBASE-Datei als Text (gelöschte Sätze: None, damit die Reihenfolge der Formen
    stimmt)."""
    anzahl = struct.unpack_from("<I", daten, 4)[0]
    kopf, laenge = struct.unpack_from("<HH", daten, 8)
    felder, pos = [], 32
    while daten[pos] != 0x0D:
        felder.append((daten[pos:pos + 11].split(b"\0", 1)[0].decode("ascii"), daten[pos + 16]))
        pos += 32
    saetze: list[dict[str, str] | None] = []
    for i in range(anzahl):
        satz = daten[kopf + i * laenge: kopf + (i + 1) * laenge]
        if satz[:1] == b"*":
            saetze.append(None)
            continue
        werte, p = {}, 1
        for name, breite in felder:
            werte[name] = satz[p:p + breite].decode(kodierung, errors="replace").strip()
            p += breite
        saetze.append(werte)
    return saetze


def formen(daten: bytes) -> list[Form | None]:
    """Formen eines Shapefiles (Punkte, Linien, Flächen); leere Formen (Typ 0) None."""
    out: list[Form | None] = []
    pos = 100
    while pos + 8 <= len(daten):
        laenge = struct.unpack_from(">i", daten, pos + 4)[0] * 2  # in 16-Bit-Worten
        inhalt = pos + 8
        typ = struct.unpack_from("<i", daten, inhalt)[0]
        if typ == 0:
            out.append(None)
        elif ART.get(typ) == PUNKT:
            x, y = struct.unpack_from("<2d", daten, inhalt + 4)
            out.append(Form(PUNKT, (x, y, x, y), [np.array([[x, y]])]))
        elif typ in ART:
            box = struct.unpack_from("<4d", daten, inhalt + 4)
            n_teile, n_punkte = struct.unpack_from("<ii", daten, inhalt + 36)
            teile = struct.unpack_from(f"<{n_teile}i", daten, inhalt + 44)
            punkte = np.frombuffer(daten, "<f8", 2 * n_punkte,
                                   inhalt + 44 + 4 * n_teile).reshape(-1, 2).copy()
            grenzen = [*teile, n_punkte]
            out.append(Form(ART[typ], box, [punkte[a:b] for a, b in
                                             zip(grenzen, grenzen[1:], strict=False) if b > a]))
        else:
            raise ValueError(f"Shapefile: Formtyp {typ} wird nicht gelesen")
        pos = inhalt + laenge
    return out


def kodierung_aus(cpg: bytes | None, standard: str = "latin-1") -> str:
    """Zeichensatz der .dbf laut .cpg („UTF-8“, „1252“ …), sonst `standard`."""
    k = (cpg or b"").decode("ascii", errors="replace").strip() or standard
    return f"cp{k}" if k.isdigit() else k


@dataclass
class Shapefile:
    formen: list[Form | None]
    saetze: list[dict[str, str] | None]
    prj: str | None


def lese_zip(pfad: Path, ebene: str | None = None, *, kodierung: str | None = None) -> Shapefile:
    """Ein Shapefile aus einem ZIP – `ebene` ist der Name ohne Endung (Groß-/Kleinschreibung
    gleich); ohne `ebene` das einzige im ZIP. Zeichensatz der .dbf laut .cpg, sonst `kodierung`
    bzw. Latin-1."""
    with zipfile.ZipFile(pfad) as z:
        namen = {n.upper(): n for n in z.namelist()}
        shps = [n for n in z.namelist() if n.lower().endswith(".shp")]
        if ebene is None:
            if len(shps) != 1:
                raise ValueError(f"{pfad.name}: {len(shps)} Shapefiles – welches? ({shps})")
            stamm = shps[0][:-4]
        else:
            treffer = [n for n in shps if Path(n).stem.upper() == ebene.upper()]
            if not treffer:
                raise ValueError(f"{pfad.name}: kein Shapefile {ebene} ({shps})")
            stamm = treffer[0][:-4]

        def lies(endung: str) -> bytes | None:
            name = namen.get(f"{stamm}.{endung}".upper())
            return z.read(name) if name else None

        shp, dbf_, prj, cpg = lies("shp"), lies("dbf"), lies("prj"), lies("cpg")
    if shp is None or dbf_ is None:
        raise ValueError(f"{pfad.name}: {stamm}.shp oder .dbf fehlt")
    f, s = formen(shp), dbf(dbf_, kodierung_aus(cpg, kodierung or "latin-1"))
    if len(f) != len(s):
        raise ValueError(f"{pfad.name}: {len(f)} Formen, aber {len(s)} Sätze")
    return Shapefile(f, s, prj.decode("latin-1") if prj else None)
