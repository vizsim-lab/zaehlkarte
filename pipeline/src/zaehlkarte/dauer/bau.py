"""Dauerzählstellen holen und bauen: je Quelle aus config/quellen/dauer/ der Adapter
(`hole` -> pipeline/data/raw/, `lese` -> Messreihe), dann site.schreibe -> public/data/dauer/."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from zaehlkarte import gemeinden as gemeinden_
from zaehlkarte.config import Pfade, dauerquellen
from zaehlkarte.dauer import (
    aachen_rad,
    augsburg_fuss,
    augsburg_rad,
    bast_stunden,
    baysis_dauz,
    berlin_rad,
    berlin_viz,
    bochum_rad,
    bonn_rad,
    bw_land,
    dortmund_rad,
    dresden_rad,
    duesseldorf_rad,
    essen_rad,
    hamburg_sta,
    leipzig_rad,
    mobidata_eco,
    moers_fuss,
    muenchen_rad,
    muenster_rad,
    ods_eco,
    ods_stunden,
    planegg_rad,
    readi_urbanpulse,
    rostock_rad,
    saarbruecken_fuss,
    vmz_rad,
)
from zaehlkarte.dauer import site as site_
from zaehlkarte.dauer.modell import Messreihe

ADAPTER = {"berlin_viz": berlin_viz, "hamburg_sta": hamburg_sta,
           "readi_urbanpulse": readi_urbanpulse, "mobidata_eco": mobidata_eco,
           "muenster_rad": muenster_rad, "aachen_rad": aachen_rad, "berlin_rad": berlin_rad,
           "muenchen_rad": muenchen_rad, "ods_eco": ods_eco, "dortmund_rad": dortmund_rad,
           "essen_rad": essen_rad, "leipzig_rad": leipzig_rad, "rostock_rad": rostock_rad,
           "bochum_rad": bochum_rad, "bonn_rad": bonn_rad, "duesseldorf_rad": duesseldorf_rad,
           "vmz_rad": vmz_rad, "dresden_rad": dresden_rad, "augsburg_fuss": augsburg_fuss,
           "ods_stunden": ods_stunden, "augsburg_rad": augsburg_rad, "bw_land": bw_land,
           "planegg_rad": planegg_rad, "moers_fuss": moers_fuss,
           "baysis_dauz": baysis_dauz, "saarbruecken_fuss": saarbruecken_fuss,
           "bast_stunden": bast_stunden}


def mit_gedaechtnis(pfade: Pfade | None = None) -> list[str]:
    """Codes der live-Quellen, deren Adapter die Stunden selbst aufhebt (`GEDAECHTNIS = True` im
    Modul) – für sie prüft `zaehlkarte dauer frische`, ob das Gedächtnis noch wächst."""
    return [c for c, q in dauerquellen(pfade).items()
            if getattr(ADAPTER[q["adapter"]], "GEDAECHTNIS", False)]


def hole(pfade: Pfade | None = None, nur: list[str] | None = None) -> tuple[list[str], list[str]]:
    """-> (Log, Quellen mit Fehler). Scheitert eine Quelle, laufen die anderen weiter – gebaut
    wird dann mit dem, was schon da ist (Rohdaten im Cache, Gedächtnis aus dem Release)."""
    import traceback

    from zaehlkarte import abruf

    pfade = pfade or Pfade()
    log: list[str] = []
    fehler: list[str] = []
    abruf.ausnahmen_setzen(dauerquellen(pfade), pfade=pfade)
    try:  # Gemeindegrenzen (ags je Stelle): ohne sie baut die Karte trotzdem, nur ags bleibt leer
        log += gemeinden_.hole(pfade)
    except Exception as e:  # noqa: BLE001
        log.append(f"FEHLER gemeinden: {e!r}")
    for code, q in dauerquellen(pfade).items():
        if nur and code not in nur:
            continue
        try:
            log += ADAPTER[q["adapter"]].hole(q, pfade)
        except Exception as e:  # noqa: BLE001 – eine Quelle darf die anderen nicht aufhalten
            fehler.append(code)
            log.append(f"FEHLER {code}: {e!r}")
            log += [f"  {z}" for z in traceback.format_exc().splitlines()[-6:]]
    return log, fehler


def baue(pfade: Pfade | None = None, nur: list[str] | None = None
         ) -> tuple[list[tuple[dict, Messreihe]], dict[str, list[str]]]:
    """Jede Quelle lesen. `ohne_doppelte` in einer Quelldatei nennt Quellen, die dieselben
    Zählstellen schon in die Karte bringen (BASt: die Landes-Dauerzählstellen Baden-Württembergs):
    Deren Kennungen bekommt der Adapter als `ohne_kennungen` – darum vorher gelesen (nach `nr`)."""
    pfade = pfade or Pfade()
    gelesen, berichte = [], {}
    kennungen: dict[str, set[str]] = {}
    for code, q in dauerquellen(pfade).items():
        if nur and code not in nur:
            continue
        modul = ADAPTER[q["adapter"]]
        bericht = modul.Bericht()
        q_lese = q
        if (andere := q.get("ohne_doppelte")) and all(c in kennungen for c in andere):
            q_lese = {**q, "ohne_kennungen": set().union(*(kennungen[c] for c in andere))}
        reihe = modul.lese(q_lese, pfade, bericht)
        kennungen[code] = {s.kennung for s in reihe.stellen}
        gelesen.append((q, reihe))
        berichte[code] = bericht.zeilen()
    return gelesen, berichte


def site(pfade: Pfade | None = None, erzeugt: date | None = None,
         ohne: list[str] | None = None) -> tuple[list[Path], list[str]]:
    """Kartendaten aller Quellen – `ohne`: diese Quellen weglassen (Vorschauen; auf main nur
    auf Beschluss, etwa solange eine Quelle nicht antwortet und kein Rückfall da ist; steht im
    Bericht)."""
    pfade = pfade or Pfade()
    alle_codes = list(dauerquellen(pfade))
    if unbekannt := [c for c in (ohne or []) if c not in alle_codes]:
        raise ValueError(f"unbekannte Quellen in `ohne`: {', '.join(unbekannt)}")
    nur = [c for c in alle_codes if c not in (ohne or [])] if ohne else None
    gelesen, berichte = baue(pfade, nur)
    gemeinden, fehlt = gemeinden_.lese(pfade)
    dateien, zeilen = site_.schreibe(gelesen, pfade, erzeugt, gemeinden)
    alle = [f"{c}: {z}" for c, zs in berichte.items() for z in zs]
    weg = [f"WEGGELASSEN (von Hand): {', '.join(ohne)}"] if ohne else []
    return dateien, [*weg, *alle, *fehlt, *zeilen, *site_.statistik(gelesen)]
