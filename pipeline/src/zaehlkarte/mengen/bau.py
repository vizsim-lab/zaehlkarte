"""Verkehrsmengen holen und bauen: je Quelle aus config/quellen/mengen/ der Adapter (`hole` ->
pipeline/data/raw/<code>/, `lese` -> Abschnitte), dann site.schreibe -> public/data/mengen/.

Letzter Stand wie bei den Dauerzählstellen (zaehlkarte.dauer.letzter_stand): Scheitert der Abruf
einer Quelle, gilt ihr Stand von vorher; fehlt im Bau eine Quelle, die im veröffentlichten Stand
war (`vorher`), schreibt der Bau nichts (VERLUST) – weglassen nur ausdrücklich (`ohne`)."""

from __future__ import annotations

import json
import traceback
from datetime import date
from pathlib import Path

from zaehlkarte.config import Pfade, mengenquellen
from zaehlkarte.dauer import letzter_stand
from zaehlkarte.mengen import koeln, kommunal_wfs, shape, st, tabelle, wfs
from zaehlkarte.mengen import site as site_
from zaehlkarte.mengen.modell import Abschnitt
from zaehlkarte.mengen.quelle import Bericht

ADAPTER = {"wfs": wfs, "shape": shape, "tabelle": tabelle, "st": st, "koeln": koeln,
           "kommunal_wfs": kommunal_wfs}


EINHEIT = ("Abschnitt/Zählstelle", "Abschnitte/Zählstellen")


def hole(pfade: Pfade | None = None, nur: list[str] | None = None) -> tuple[list[str], list[str]]:
    """-> (Log, Quellen mit Fehler). Scheitert eine Quelle, laufen die anderen weiter – gebaut
    wird dann mit dem, was schon da ist (Rohdaten im Cache). Erst laden, dann ersetzen: Scheitert
    der Abruf, gilt wieder der Stand der Quelle von vorher (letzter_stand.gesichert)."""
    from zaehlkarte import abruf

    pfade = pfade or Pfade()
    log: list[str] = []
    fehler: list[str] = []
    abruf.ausnahmen_setzen(mengenquellen(pfade), pfade=pfade)
    for code, q in mengenquellen(pfade).items():
        if nur and code not in nur:
            continue
        ordner = pfade.roh / code
        sicherung = pfade.roh / letzter_stand.SICHERUNG / code
        hatte = False
        try:
            log += letzter_stand.reste(ordner, sicherung)
            with letzter_stand.gesichert(ordner, sicherung) as hatte:
                log += ADAPTER[q["adapter"]].hole(q, pfade)
        except Exception as e:  # noqa: BLE001 – eine Quelle darf die anderen nicht aufhalten
            fehler.append(code)
            zurueck = hatte and not isinstance(e, letzter_stand.Zuruecklegen)
            log.append(f"FEHLER {code}: {e!r}"
                       + (" – es gilt der Stand vor dem Abruf" if zurueck else ""))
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
        if nur is not None and code not in nur:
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
         nur: list[str] | None = None, ohne: list[str] | None = None,
         vorher: dict | None = None) -> tuple[list[Path], list[str], list[str]]:
    """Alle Quellen lesen und die Kartendaten schreiben -> (Dateien, Bericht, Quellen mit
    Fehler). `ohne`: diese Quellen weglassen (von Hand; steht im Bericht). `vorher`: index.json
    des veröffentlichten Stands – fehlt eine Quelle, die dort Abschnitte oder Zählstellen hatte,
    schreibt der Bau nichts (letzter_stand.Verlust). Ohne `vorher` (erster Bau) fehlt eine Quelle
    ohne Daten einfach; der Bericht nennt sie."""
    pfade = pfade or Pfade()
    alle = list(mengenquellen(pfade))
    ohne = ohne or []
    if unbekannt := [c for c in ohne if c not in alle]:
        raise ValueError(f"unbekannte Quellen in `ohne`: {', '.join(unbekannt)}")
    auswahl = [c for c in alle if (not nur or c in nur) and c not in ohne]
    gelesen, zeilen, fehler = lese(pfade, auswahl)
    if vorher is not None:
        gebaut = {q["code"] for q, _ in gelesen}
        schutz = letzter_stand.geschuetzt(vorher, alle, ohne)
        if verloren := [f"{c}: im veröffentlichten Stand, jetzt nicht gebaut" for c in alle
                        if c in schutz and c in auswahl and c not in gebaut]:
            raise letzter_stand.Verlust(verloren)
    if not gelesen:
        raise ValueError("Verkehrsmengen: keine Quelle mit Daten – nichts zu bauen")
    dateien, z = site_.schreibe(gelesen, pfade, erzeugt)
    vergleich: list[str] = []
    if vorher is not None:
        neu = json.loads((pfade.karte / "mengen" / "index.json").read_text(encoding="utf-8"))
        vergleich, verloren = letzter_stand.vergleiche(vorher, neu, alle, ohne, EINHEIT)
        if verloren:  # gebaut, aber ohne Abschnitte und Zählstellen (etwa alle ohne Form)
            raise letzter_stand.Verlust(verloren)
    weg = [f"WEGGELASSEN (von Hand): {', '.join(ohne)}"] if ohne else []
    return dateien, weg + vergleich + zeilen + z, fehler
