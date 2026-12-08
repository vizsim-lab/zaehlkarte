"""Abruftakt (dauer/takt.py): Quellen mit `abruftakt: monatlich` holt der Wochenlauf nur, wenn ihr
letzter gelungener Abruf 25 Tage zurückliegt, es keinen gibt oder sich ihre Quelldatei geändert
hat; scheitert der Abruf, bleibt die Marke alt, und der nächste Lauf versucht es wieder."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from zaehlkarte import abruf
from zaehlkarte.config import Pfade
from zaehlkarte.dauer import bau, takt

JETZT = datetime(2026, 12, 8, 16, 0, tzinfo=UTC)
MONATLICH = {"code": "rostock_rad", "adapter": "test", "abruftakt": "monatlich", "daten": "https://x/a"}
WOECHENTLICH = {"code": "berlin_viz", "adapter": "test"}


@pytest.fixture
def pfade(tmp_path) -> Pfade:
    return Pfade(pipeline=tmp_path / "pipeline", repo=tmp_path)


def test_ohne_takt_immer_faellig(tmp_path):
    assert takt.faellig(WOECHENTLICH, tmp_path, JETZT) == (True, None)
    takt.merke(WOECHENTLICH, tmp_path, JETZT)
    assert not (tmp_path / takt.MARKE).exists()


def test_monatlich(tmp_path):
    assert takt.faellig(MONATLICH, tmp_path, JETZT)[0]  # noch nie geholt
    takt.merke(MONATLICH, tmp_path, JETZT)
    holen, warum = takt.faellig(MONATLICH, tmp_path, JETZT + timedelta(days=7))
    assert not holen
    assert warum == ("rostock_rad: monatlich – zuletzt geholt am 08.12.2026, wieder ab "
                     "02.01.2027; bis dahin der Stand aus dem Cache")
    # jeder vierte Wochenlauf, auch wenn er Stunden zu spät kommt – nicht erst der fünfte
    assert not takt.faellig(MONATLICH, tmp_path, JETZT + timedelta(days=21, hours=10))[0]
    assert takt.faellig(MONATLICH, tmp_path, JETZT + timedelta(days=28, hours=-3))[0]
    assert takt.faellig(MONATLICH, tmp_path, JETZT + timedelta(days=25))[0]


def test_geaenderte_quelldatei_ist_sofort_faellig(tmp_path):
    takt.merke(MONATLICH, tmp_path, JETZT)
    neu = {**MONATLICH, "daten": "https://x/b"}
    assert takt.faellig(neu, tmp_path, JETZT + timedelta(days=1)) == (True, None)


def test_kaputte_marke_heisst_holen(tmp_path):
    (tmp_path / takt.MARKE).write_text("{nicht json")
    assert takt.faellig(MONATLICH, tmp_path, JETZT)[0]
    (tmp_path / takt.MARKE).write_text(json.dumps({"konfiguration": "x"}))
    assert takt.faellig(MONATLICH, tmp_path, JETZT)[0]


def test_unbekannter_takt():
    with pytest.raises(ValueError, match="abruftakt „täglich“ unbekannt"):
        takt.faellig({**MONATLICH, "abruftakt": "täglich"}, None, JETZT)


def _hole(monkeypatch, pfade, quellen, holen=None, nur=None):
    """bau.hole mit Test-Adapter (zählt die Abrufe), ohne Netz und Gemeinden."""
    geholt = []
    monkeypatch.setattr(abruf, "ausnahmen_setzen", lambda *a, **k: None)
    monkeypatch.setattr(bau.gemeinden_, "hole", lambda pfade: [])
    monkeypatch.setattr(bau, "dauerquellen", lambda p=None: {q["code"]: q for q in quellen})

    def hole(q, p):
        geholt.append(q["code"])
        ordner = p.roh / q["code"]
        ordner.mkdir(parents=True, exist_ok=True)
        (ordner / "daten.csv").write_text(f"neu {len(geholt)}")
        if holen:
            holen(q)
        return [f"{q['code']}: geholt"]

    monkeypatch.setitem(bau.ADAPTER, "test", SimpleNamespace(hole=hole))
    log, fehler, versucht = bau.hole(pfade, nur=nur)
    return geholt, log, fehler, versucht


def test_hole_nur_was_faellig_ist(monkeypatch, pfade):
    quellen = [WOECHENTLICH, MONATLICH]
    geholt, _, _, versucht = _hole(monkeypatch, pfade, quellen)
    assert geholt == versucht == ["berlin_viz", "rostock_rad"]  # erster Lauf: beide
    marke = takt.letzter(pfade.roh / "rostock_rad")
    assert marke and abs(marke["abgerufen"] - datetime.now(UTC)) < timedelta(minutes=1)
    assert not (pfade.roh / "berlin_viz" / takt.MARKE).exists()
    # eine Woche später (hier: gleich danach): Rostock nicht fällig, Berlin schon
    geholt, log, fehler, versucht = _hole(monkeypatch, pfade, quellen)
    assert geholt == versucht == ["berlin_viz"] and fehler == []
    assert any(z.startswith("rostock_rad: monatlich – zuletzt geholt am") for z in log)
    assert (pfade.roh / "rostock_rad" / "daten.csv").read_text() == "neu 2"  # Stand bleibt
    # ausdrücklich genannt (--quelle): geholt, auch wenn nicht fällig
    geholt, *_ = _hole(monkeypatch, pfade, quellen, nur=["rostock_rad"])
    assert geholt == ["rostock_rad"]


def test_gescheiterter_abruf_bleibt_faellig(monkeypatch, pfade):
    """Scheitert der Abruf, bleibt die alte Marke (Sicherung vor dem Abruf) – der nächste
    Wochenlauf versucht es wieder, nicht erst in einem Monat."""
    ordner = pfade.roh / "rostock_rad"
    alt = datetime.now(UTC) - timedelta(days=30)
    takt.merke(MONATLICH, ordner, alt)
    (ordner / "daten.csv").write_text("alt")

    def scheitern(q):
        raise ConnectionError("Server antwortet nicht")

    geholt, _, fehler, versucht = _hole(monkeypatch, pfade, [MONATLICH], holen=scheitern)
    assert geholt == versucht == fehler == ["rostock_rad"]
    assert (ordner / "daten.csv").read_text() == "alt"
    assert takt.letzter(ordner)["abgerufen"] == alt.replace(microsecond=0)
    assert takt.faellig(MONATLICH, ordner)[0]
