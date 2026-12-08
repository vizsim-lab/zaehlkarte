"""Abruftakt der Dauerzählstellen: Manche Quellen holt der Wochenlauf nur einmal im Monat.

`abruftakt: monatlich` in der Quelldatei – für Quellen, die bei jedem Abruf alles neu liefern
(Rostock rund 200 MB, Ettlingen rund 45 MB, Berlin Rad, Bonn) oder die die Pipeline nur dank einer
Ausnahme von robots.txt holt (Würzburg, Rhein-Kreis Neuss, Neuss, Dortmund, Rostock, Bochum;
pipeline/config/robots.yaml). Beschluss der Projektleitung vom 08.12.2026: so wenig Last wie
möglich bei den Quellen; die Karte bleibt wöchentlich frisch für alle anderen.

Fällig ist eine solche Quelle, wenn ihr letzter gelungener Abruf mindestens `TAKT` zurückliegt
(25 Tage: beim Wochenlauf jeder vierte, auch wenn die Läufe Stunden zu spät kommen), wenn es
keinen gibt (erster Lauf, Cache weg) oder wenn sich ihre Quelldatei seitdem geändert hat (neue
URL wirkt sofort). Scheitert ein Abruf, bleibt die Marke alt – der nächste Wochenlauf versucht es
wieder. Dazwischen baut der Lauf mit dem Stand aus dem Actions-Cache; darum muss der ganze Ordner
der Quelle im Cache liegen (tests/test_konfiguration.py). Nie für Quellen mit Gedächtnis: Sie
halten ihre Stunden nur kurz vor (Leipzig 31 Tage).

Die Marke `.letzter_abruf.json` liegt im Ordner der Quelle (pipeline/data/raw/<code>/) und
wandert mit ihm durch den Cache und die Sicherung vor dem Abruf (letzter_stand)."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

TAKT = {"monatlich": timedelta(days=25)}
MARKE = ".letzter_abruf.json"


def fingerabdruck(q: dict) -> str:
    """Prüfsumme der Quelldatei (wie geladen) – ändert sie sich, ist die Quelle sofort fällig."""
    text = json.dumps(q, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def letzter(ordner: Path) -> dict | None:
    """Die Marke des letzten gelungenen Abrufs (None: keine oder unlesbar)."""
    try:
        d = json.loads((ordner / MARKE).read_text(encoding="utf-8"))
        return {**d, "abgerufen": datetime.fromisoformat(d["abgerufen"])}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def faellig(q: dict, ordner: Path, jetzt: datetime | None = None) -> tuple[bool, str | None]:
    """-> (holen?, Berichtszeile, wenn nicht). Ohne `abruftakt` holt jeder Lauf die Quelle."""
    takt = q.get("abruftakt")
    if takt is None:
        return True, None
    if takt not in TAKT:
        raise ValueError(f"{q['code']}: abruftakt „{takt}“ unbekannt (erlaubt: {', '.join(TAKT)})")
    zuletzt = letzter(ordner)
    if zuletzt is None or zuletzt.get("konfiguration") != fingerabdruck(q):
        return True, None
    jetzt = jetzt or datetime.now(UTC)
    wieder = zuletzt["abgerufen"] + TAKT[takt]
    if jetzt >= wieder:
        return True, None
    return False, (f"{q['code']}: {takt} – zuletzt geholt am {zuletzt['abgerufen']:%d.%m.%Y}, "
                   f"wieder ab {wieder:%d.%m.%Y}; bis dahin der Stand aus dem Cache")


def merke(q: dict, ordner: Path, jetzt: datetime | None = None) -> None:
    """Nach einem gelungenen Abruf: Zeitpunkt und Fingerabdruck der Quelldatei festhalten."""
    if q.get("abruftakt") is None:
        return
    jetzt = (jetzt or datetime.now(UTC)).replace(microsecond=0)
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / MARKE).write_text(json.dumps(
        {"abgerufen": jetzt.isoformat(), "konfiguration": fingerabdruck(q)}, indent=1) + "\n",
        encoding="utf-8")
