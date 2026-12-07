"""Verkehrsmengen holen und bauen: je Quelle aus config/quellen/mengen/ der Adapter (`hole` ->
pipeline/data/raw/<code>/, `lese` -> Abschnitte), dann site.schreibe -> public/data/mengen/."""

from __future__ import annotations

import traceback
from datetime import date
from pathlib import Path

from zaehlkarte.config import Pfade, mengenquellen
from zaehlkarte.mengen import koeln, kommunal_wfs, shape, st, tabelle, wfs
from zaehlkarte.mengen import site as site_
from zaehlkarte.mengen.modell import Abschnitt
from zaehlkarte.mengen.quelle import Bericht

ADAPTER = {"wfs": wfs, "shape": shape, "tabelle": tabelle, "st": st, "koeln": koeln,
           "kommunal_wfs": kommunal_wfs}


def hole(pfade: Pfade | None = None, nur: list[str] | None = None) -> tuple[list[str], list[str]]:
    """-> (Log, Quellen mit Fehler). Scheitert eine Quelle, laufen die anderen weiter – gebaut
    wird dann mit dem, was schon da ist (Rohdaten im Cache)."""
    from zaehlkarte import abruf

    pfade = pfade or Pfade()
    log: list[str] = []
    fehler: list[str] = []
    abruf.ausnahmen_setzen(mengenquellen(pfade), pfade=pfade)
    for code, q in mengenquellen(pfade).items():
        if nur and code not in nur:
            continue
        try:
            log += ADAPTER[q["adapter"]].hole(q, pfade)
        except Exception as e:  # noqa: BLE001 – eine Quelle darf die anderen nicht aufhalten
            fehler.append(code)
            log.append(f"FEHLER {code}: {e!r}")
            log += ["    " + z for z in traceback.format_exc().splitlines()[-3:]]
    return log, fehler


def lese(pfade: Pfade | None = None, nur: list[str] | None = None
         ) -> tuple[list[tuple[dict, list[Abschnitt]]], list[str], list[str]]:
    """-> (je Quelle ihre Abschnitte, Bericht, Quellen ohne Daten). Eine Quelle ohne Rohdaten
    oder mit einem Fehler beim Lesen fehlt in der Karte; der Bericht nennt sie."""
    pfade = pfade or Pfade()
    gelesen: list[tuple[dict, list[Abschnitt]]] = []
    zeilen: list[str] = []
    fehler: list[str] = []
    for code, q in mengenquellen(pfade).items():
        if nur and code not in nur:
            continue
        bericht = Bericht()
        try:
            abschnitte = ADAPTER[q["adapter"]].lese(q, pfade, bericht)
        except Exception as e:  # noqa: BLE001
            fehler.append(code)
            zeilen.append(f"FEHLER {code}: {e!r}")
            zeilen += ["    " + z for z in traceback.format_exc().splitlines()[-3:]]
            continue
        if not abschnitte:
            fehler.append(code)
            zeilen.append(f"FEHLER {code}: keine Abschnitte")
            continue
        gelesen.append((q, abschnitte))
        zeilen += bericht.zeilen(code)
    return gelesen, zeilen, fehler


def site(pfade: Pfade | None = None, erzeugt: date | None = None,
         nur: list[str] | None = None) -> tuple[list[Path], list[str], list[str]]:
    """Alle Quellen lesen und die Kartendaten schreiben -> (Dateien, Bericht, Quellen mit
    Fehler)."""
    pfade = pfade or Pfade()
    gelesen, zeilen, fehler = lese(pfade, nur)
    if not gelesen:
        raise ValueError("Verkehrsmengen: keine Quelle mit Daten – nichts zu bauen")
    dateien, z = site_.schreibe(gelesen, pfade, erzeugt)
    return dateien, zeilen + z, fehler
