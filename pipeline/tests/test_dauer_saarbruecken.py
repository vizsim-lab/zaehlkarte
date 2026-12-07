"""Saarbrücken, Passantenfrequenz Bahnhofstraße (dauer/saarbruecken_fuss.py) mit einer
synthetischen Datei im Aufbau der Quelle: je Kalenderwoche eine Zeile mit den sieben Tagen, die
Zeilen nicht in zeitlicher Folge, Tippfehler im Datum, eine kopierte Woche."""

import json
from datetime import date
from pathlib import Path

import pytest

import zaehlkarte.abruf
from zaehlkarte.config import Pfade
from zaehlkarte.dauer import saarbruecken_fuss as sb
from zaehlkarte.dauer.modell import aus_tageswerten, tagessummen

Q = {"code": "saarbruecken_fuss", "land": "SL", "api": "https://portal.example",
     "datensatz": "6f65e931", "stelle": {
         "kennung": "bahnhofstrasse", "name": "Bahnhofstraße", "abschnitt": "Fußgängerzone",
         "lon": 6.994, "lat": 49.237, "hinweise": ["Lage ungefähr"]}}
KOPF = ("Datum;KW;Montag;Dienstag;Mittwoch;Donnerstag;Freitag;Samstag;Sonntag;Summe;"
        "Veränderung Datum zu Bezugswert")


@pytest.fixture
def pfade(tmp_path: Path) -> Pfade:
    p = Pfade(pipeline=tmp_path / "pipeline", repo=tmp_path)
    (p.roh / "saarbruecken_fuss").mkdir(parents=True)
    return p


def _schreibe(pfade: Pfade, zeilen: list[str], kopf: str = KOPF, stand: str | None = None,
              kodierung: str = "utf-8") -> None:
    ordner = pfade.roh / "saarbruecken_fuss"
    (ordner / sb.DATEI).write_bytes(("\n".join([kopf, *zeilen]) + "\n").encode(kodierung))
    if stand:
        (ordner / "abruf.json").write_text(json.dumps({"ressource": {"last_modified": stand}}),
                                           encoding="utf-8")


def _woche(spanne: str, kw: str, werte: list[str], summe: str | None = None) -> str:
    if summe is None:
        summe = str(sum(int(w.replace(".", "")) for w in werte if w))
    return ";".join([spanne, kw, *werte, summe, "0,9"])


def test_lese(pfade):
    _schreibe(pfade, [
        _woche("05.01. bis 11.01.", "KW 2 (2026)", ["10", "11", "12", "13", "14", "15", "16"]),
        # über den Jahreswechsel: KW 1/2026 beginnt am 29.12.2025
        _woche("29.12. bis 04.01.", "KW 1 (2026) ", ["1", "2", "3", "4", "5", "6", "7"]),
        # Tippfehler am Ende: übernommen
        _woche("25.08. bis 31.09.", "KW 35 (2025)", ["20", "21", "22", "23", "24", "25", "26"]),
        # weder Anfang noch Ende passen: nicht übernommen
        _woche("01.09. bis 07.09.", "KW 34 (2025)", ["9", "9", "9", "9", "9", "9", "9"]),
        # dieselben sieben Werte in zwei Wochen: beide nicht übernommen
        _woche("06.10. bis 12.10.", "KW 41 (2025)", ["30", "31", "32", "33", "34", "35", "36"]),
        _woche("13.10. bis 19.10.", "KW 42 (2025)", ["30", "31", "32", "33", "34", "35", "36"]),
        # Summe passt nicht: nicht übernommen
        _woche("20.10. bis 26.10.", "KW 43 (2025)", ["1", "1", "1", "1", "1", "1", "1"], "8"),
        # leerer Tag, unlesbarer Tag, Tausenderpunkt; Summe nur bei lesbaren Werten geprüft
        _woche("27.10. bis 02.11.", "KW 44 (2025)", ["15.976", "", "x", "0", "5", "6", "7"], "1"),
        # dieselbe Woche zweimal: gleiche Werte zählen einmal, verschiedene gar nicht
        _woche("03.11. bis 09.11.", "KW 45 (2025)", ["2", "2", "2", "2", "2", "2", "3"]),
        _woche("03.11. bis 09.11.", "KW 45 (2025)", ["2", "2", "2", "2", "2", "2", "3"]),
        _woche("10.11. bis 16.11.", "KW 46 (2025)", ["4", "4", "4", "4", "4", "4", "5"]),
        _woche("10.11. bis 16.11.", "KW 46 (2025)", ["4", "4", "4", "4", "4", "4", "6"]),
        "kein Datum;irgendwas;1;2;3;4;5;6;7;28;1",
    ])
    bericht = sb.Bericht()
    reihe = sb.lese(Q, pfade, bericht)
    s = reihe.stellen[0]
    assert (s.id, s.name, s.abschnitt, s.land, s.hinweise) == (
        "saarbruecken_fuss:bahnhofstrasse", "Bahnhofstraße", "Fußgängerzone", "SL",
        ["Lage ungefähr"])
    assert (reihe.von, reihe.tag(reihe.tage - 1)) == (date(2025, 8, 25), date(2026, 1, 11))
    summen, n = tagessummen(reihe, "fuss")
    assert n.max() == 0  # keine Stunden: alles Tageswerte der Quelle

    def tag(t: date) -> int:
        return int(summen[0, reihe.index(t)])

    assert [tag(date(2025, 8, 25 + i)) for i in range(7)] == [20, 21, 22, 23, 24, 25, 26]
    assert tag(date(2025, 9, 1)) == -1  # KW 34 passt nicht zum Datum
    assert tag(date(2025, 10, 6)) == -1 and tag(date(2025, 10, 13)) == -1  # Kopien
    assert tag(date(2025, 10, 20)) == -1  # Summe falsch
    assert [tag(date(2025, 10, 27)), tag(date(2025, 10, 28)), tag(date(2025, 10, 29)),
            tag(date(2025, 10, 30))] == [15976, -1, -1, 0]
    assert tag(date(2025, 11, 3)) == 2 and tag(date(2025, 11, 9)) == 3
    assert tag(date(2025, 11, 10)) == -1  # KW 46 zweimal mit verschiedenen Werten
    assert tag(date(2025, 12, 29)) == 1 and tag(date(2026, 1, 4)) == 7
    assert tag(date(2026, 1, 5)) == 10 and tag(date(2026, 1, 11)) == 16
    assert int(aus_tageswerten(reihe, "fuss").sum()) == bericht.tage == 7 + 5 + 7 + 7 + 7
    assert bericht.wochen == 12 and bericht.unlesbare_werte == 1 and bericht.nullen == 1
    assert bericht.tippfehler == ["KW 35 (2025) [25.08. bis 31.09.]"]
    assert bericht.datum_falsch == ["KW 34 (2025) [01.09. bis 07.09.]"]
    assert bericht.kopien == ["KW 41 (2025)", "KW 42 (2025)"]
    assert bericht.summe_falsch == ["KW 43 (2025) [20.10. bis 26.10.] (Summe 8, Tage 7)"]
    assert bericht.doppelt == ["KW 46 (2025)"]
    assert bericht.unlesbar == ["irgendwas [kein Datum]"]
    assert dict(bericht.wochen_je_jahr) == {2025: 3, 2026: 2}
    assert bericht.bis == "2026-01-11"
    assert reihe.verfahren[0][:2] == (date(2025, 8, 25), date(2026, 1, 11))


def test_ab_stand_der_datei_nicht_und_cp1252(pfade):
    """Tage ab dem Hochladen der Datei können nur zum Teil gezählt sein; die Datei darf auch in
    cp1252 kommen, mit einer Titelzeile vor dem Kopf."""
    _schreibe(pfade, [_woche("06.04. bis 12.04.", "KW 15 (2026)",
                             ["15976", "57275", "55042", "49444", "42972", "65775", "11255"])],
              kopf="Passantenfrequenz Bahnhofstraße\n" + KOPF, stand="2026-04-10T10:45:04",
              kodierung="cp1252")
    bericht = sb.Bericht()
    reihe = sb.lese(Q, pfade, bericht)
    summen, _ = tagessummen(reihe, "fuss")
    assert summen[0].tolist() == [15976, 57275, 55042, 49444]
    assert bericht.ab_stand == 3 and bericht.bis == "2026-04-09"


def test_kopf_muss_passen(pfade):
    _schreibe(pfade, ["06.04. bis 12.04.;KW 15 (2026);1;2;3;4;5;6;7;28"],
              kopf="Datum;KW;Montag;Dienstag;Mittwoch;Donnerstag;Freitag;Samstag;Sonntag")
    with pytest.raises(ValueError, match="Summe"):
        sb.lese(Q, pfade, sb.Bericht())
    _schreibe(pfade, ["a;b;c"], kopf="x;y;z")
    with pytest.raises(ValueError, match="kein Kopf"):
        sb.lese(Q, pfade, sb.Bericht())


def test_woche_und_wert():
    assert sb.woche("KW 15 (2026)", "06.04. bis 12.04.") == (date(2026, 4, 6), "ok")
    assert sb.woche("KW 12 (2026) ", "16.03. bis 22.03.") == (date(2026, 3, 16), "ok")
    assert sb.woche("KW 1 (2026)", "29.12. bis 04.01.") == (date(2025, 12, 29), "ok")
    assert sb.woche("KW 35 (2025)", "25.08. bis 31.09.") == (date(2025, 8, 25), "tippfehler")
    assert sb.woche("KW 35 (2025)", "01.01. bis 07.01.") == (date(2025, 8, 25), "falsch")
    assert sb.woche("KW 53 (2025)", "29.12. bis 04.01.") == (None, "unlesbar")  # 2025 hat 52
    assert sb.woche("Woche 3", "") == (None, "unlesbar")
    assert sb.wert(" 15976 ") == 15976 and sb.wert("15.976") == 15976 and sb.wert("") is None
    for falsch in ("-3", "12,5", "1.2"):
        with pytest.raises(ValueError):
            sb.wert(falsch)


def test_hole(pfade, monkeypatch):
    class Antwort:
        def json(self):
            return {"result": {
                "name": "passantenfrequenz-bahnhofstraße-2019-2026", "title": "Passantenfrequenz",
                "license_id": "datenliz-de", "metadata_modified": "2026-06-23T10:45:04",
                "resources": [
                    {"id": "r1", "name": "Passantenfrequenz", "format": "CSV",
                     "url": "http://portal.example/dataset/d/resource/r1/download/p.csv",
                     "created": "2026-06-23T10:38:16", "last_modified": "2026-06-23T10:45:04",
                     "size": 20807},
                    {"id": "r2", "name": "Beschreibung", "format": "PDF",
                     "url": "https://portal.example/x.pdf"}]}}

    aufrufe = []

    def hole(url, params=None, **k):
        aufrufe.append((url, params))
        return Antwort()

    def lade(url, ziel, **k):
        aufrufe.append((url, None))
        ziel.write_bytes(b"Datum;KW\n")
        return ziel

    monkeypatch.setattr(zaehlkarte.abruf, "hole", hole)
    monkeypatch.setattr(zaehlkarte.abruf, "lade", lade)
    log = sb.hole(Q, pfade)
    assert aufrufe == [("https://portal.example/api/3/action/package_show", {"id": "6f65e931"}),
                       ("https://portal.example/dataset/d/resource/r1/download/p.csv", None)]
    assert "Lizenz laut Portal „datenliz-de“" in log[0] and "2026-06-23T10:45:04" in log[0]
    abruf = json.loads((pfade.roh / "saarbruecken_fuss" / "abruf.json").read_text("utf-8"))
    assert abruf["lizenz"] == "datenliz-de" and abruf["ressource"]["id"] == "r1"
    assert sb.stand(pfade, "saarbruecken_fuss") == date(2026, 6, 23)
