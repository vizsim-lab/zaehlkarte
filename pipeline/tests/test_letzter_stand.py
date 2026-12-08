"""Der letzte Stand der Dauerzählstellen (dauer/letzter_stand.py): Scheitert der Abruf einer
Quelle, gilt ihr Stand von vorher – das Gedächtnis bleibt, wie der Abruf es hinterlassen hat;
fehlt im Bau eine Quelle, die veröffentlicht ist, schreibt er nichts (nur `ohne` lässt sie weg)."""

from __future__ import annotations

import json
import shutil
from datetime import date
from types import SimpleNamespace

import numpy as np
import pytest
from typer.testing import CliRunner

from zaehlkarte import abruf, cli
from zaehlkarte.config import PIPELINE, Pfade
from zaehlkarte.dauer import bau, letzter_stand, site
from zaehlkarte.dauer.letzter_stand import GANZ, SICHERUNG, Verlust
from zaehlkarte.dauer.modell import Dauerstelle, Messreihe, setze_lokal
from zaehlkarte.kalender import FERIEN


@pytest.fixture
def pfade(tmp_path) -> Pfade:
    return Pfade(pipeline=tmp_path / "pipeline", repo=tmp_path)


def _lege(ordner, dateien: dict[str, str]) -> None:
    for name, text in dateien.items():
        p = ordner / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)


def _inhalt(ordner) -> dict[str, str]:
    return {p.relative_to(ordner).as_posix(): p.read_text()
            for p in sorted(ordner.rglob("*")) if p.is_file()}


ALT = {"jahr_2025.csv": "alt 2025", "repo/01/a.csv": "alt a", "abruf.json": "{}",
       "gedaechtnis/stunden_2026-11.csv.gz": "g alt"}


def _hole_mit(monkeypatch, pfade, holen, codes=("a",)):
    """bau.hole mit einem Test-Adapter (`holen(ordner)`), ohne Netz und ohne Gemeinden."""
    monkeypatch.setattr(abruf, "ausnahmen_setzen", lambda *a, **k: None)
    monkeypatch.setattr(bau.gemeinden_, "hole", lambda pfade: [])
    monkeypatch.setattr(bau, "dauerquellen",
                        lambda p=None: {c: {"code": c, "adapter": "test"} for c in codes})

    def hole(q, p):
        holen(p.roh / q["code"])
        return [f"{q['code']}: geholt"]

    monkeypatch.setitem(bau.ADAPTER, "test", SimpleNamespace(hole=hole))
    log, fehler, _ = bau.hole(pfade)
    return log, fehler


def test_abruf_scheitert_der_alte_stand_gilt(monkeypatch, pfade):
    """Der Adapter löscht, ersetzt und legt neu an, dann scheitert er: Alles ist wie vorher – nur
    das Gedächtnis behält, was der Abruf hineingeschrieben hat."""
    ordner = pfade.roh / "a"
    _lege(ordner, ALT)

    def holen(o):
        shutil.rmtree(o / "repo")  # wie Münster vor dem Entpacken
        (o / "jahr_2025.csv").write_text("halb")
        (o / "jahr_2026.csv").write_text("neu")
        (o / "gedaechtnis" / "stunden_2026-12.csv.gz").write_text("g neu")
        raise ConnectionError("Portal antwortet nicht")

    log, fehler = _hole_mit(monkeypatch, pfade, holen)
    assert fehler == ["a"]
    assert any(z.startswith("FEHLER a: ConnectionError") and "Stand vor dem Abruf" in z
               for z in log)
    assert _inhalt(ordner) == {**ALT, "gedaechtnis/stunden_2026-12.csv.gz": "g neu"}
    assert not (pfade.roh / SICHERUNG / "a").exists()


def test_abruf_gelingt_der_neue_stand_gilt(monkeypatch, pfade):
    ordner = pfade.roh / "a"
    _lege(ordner, ALT)

    def holen(o):
        (o / "jahr_2025.csv").write_text("neu 2025")
        (o / "repo" / "01" / "a.csv").unlink()

    log, fehler = _hole_mit(monkeypatch, pfade, holen)
    assert (fehler, log) == ([], ["a: geholt"])
    erwartet = {k: v for k, v in ALT.items() if k != "repo/01/a.csv"}
    assert _inhalt(ordner) == {**erwartet, "jahr_2025.csv": "neu 2025"}
    assert not (pfade.roh / SICHERUNG / "a").exists()


def test_erster_abruf_scheitert_was_da_ist_bleibt(monkeypatch, pfade):
    """Ohne alten Stand (erster Abruf, kein Cache) gibt es nichts zurückzulegen: Was der Abruf
    geholt hat, bleibt – auch neben einem Gedächtnis aus dem Release."""
    ordner = pfade.roh / "a"
    _lege(ordner, {"gedaechtnis/stammdaten.json": "{}"})

    def holen(o):
        (o / "monate").mkdir()
        (o / "monate" / "2026-01.csv").write_text("eins")
        raise TimeoutError

    log, fehler = _hole_mit(monkeypatch, pfade, holen)
    assert fehler == ["a"] and "Stand vor dem Abruf" not in log[0]
    assert _inhalt(ordner) == {"gedaechtnis/stammdaten.json": "{}", "monate/2026-01.csv": "eins"}


def test_eine_quelle_scheitert_die_andere_nicht(monkeypatch, pfade):
    for c in ("a", "b"):
        _lege(pfade.roh / c, {"daten.csv": f"alt {c}"})

    def holen(o):
        (o / "daten.csv").write_text(f"neu {o.name}")
        if o.name == "a":
            raise ValueError("kaputt")

    _, fehler = _hole_mit(monkeypatch, pfade, holen, codes=("a", "b"))
    assert fehler == ["a"]
    assert _inhalt(pfade.roh / "a") == {"daten.csv": "alt a"}
    assert _inhalt(pfade.roh / "b") == {"daten.csv": "neu b"}


def test_abbruch_von_hand_legt_zurueck(pfade):
    """Auch ein Abbruch (Strg+C) legt den alten Stand zurück, bevor er weiterläuft."""
    ordner, sicherung = pfade.roh / "a", pfade.roh / SICHERUNG / "a"
    _lege(ordner, ALT)
    with pytest.raises(KeyboardInterrupt), letzter_stand.gesichert(ordner, sicherung):
        (ordner / "jahr_2025.csv").unlink()
        raise KeyboardInterrupt
    assert _inhalt(ordner) == ALT and not sicherung.exists()


def test_reste_eines_abgebrochenen_laufs(monkeypatch, pfade):
    """Endete ein Lauf mitten im Abruf (Prozess beendet), liegt die Sicherung noch da: Sie ist der
    letzte vollständige Stand und kommt zurück, bevor der Abruf beginnt. Ohne Marke (Abbruch beim
    Zurücklegen) bleibt alles liegen – die Quelle scheitert mit Hinweis."""
    ordner, sicherung = pfade.roh / "a", pfade.roh / SICHERUNG / "a"
    _lege(ordner, ALT)
    assert letzter_stand.sichere(ordner, sicherung)
    (ordner / "jahr_2025.csv").write_text("halb")  # dann endete der Prozess
    gesehen = {}
    log, fehler = _hole_mit(monkeypatch, pfade,
                            lambda o: gesehen.update(_inhalt(o)))
    assert fehler == [] and gesehen["jahr_2025.csv"] == "alt 2025"
    assert "a: Stand vor einem abgebrochenen Abruf zurückgelegt" in log
    # unvollständige Sicherung: nichts anfassen
    assert letzter_stand.sichere(ordner, sicherung)
    (sicherung / GANZ).unlink()
    log, fehler = _hole_mit(monkeypatch, pfade, lambda o: pytest.fail("darf nicht holen"))
    assert fehler == ["a"] and "unvollständige Sicherung" in log[0]
    assert sicherung.is_dir()


def _index(stellen: dict[str, int], ags: bool = True, erzeugt: str = "2026-12-01") -> dict:
    werte = [[f"{c}:{i}", c, "11000000" if ags else None]
             for c, n in stellen.items() for i in range(n)]
    return {"version": 6, "erzeugt": erzeugt,
            "quellen": [{"code": c, "stellen": n} for c, n in stellen.items()],
            "stellen": {"felder": ["id", "quelle", "ags"], "werte": werte}}


def test_vergleiche():
    vorher = _index({"berlin": 10, "hamburg": 8, "alt": 3, "leer": 0, "weniger": 10})
    aktiv = ["berlin", "hamburg", "leer", "weniger", "neu"]
    neu = _index({"berlin": 11, "leer": 0, "weniger": 7, "neu": 4})
    zeilen, verloren = letzter_stand.vergleiche(vorher, neu, aktiv, [])
    assert verloren == ["hamburg: im veröffentlichten Stand mit 8 Stellen, jetzt nicht gebaut"]
    assert zeilen[0].startswith("Vergleich mit dem veröffentlichten Stand (erzeugt 2026-12-01): "
                                "4 Quellen, 31 Stellen -> 3 Quellen, 22 Stellen")
    assert "  berlin: 10 -> 11 Stellen" in zeilen
    assert "  alt: nicht mehr live in der Konfiguration – entfernt (3 Stellen)" in zeilen
    assert any(z.startswith("WARNUNG weniger: 10 -> 7 Stellen") for z in zeilen)
    assert "  neu: neu (4 Stellen)" in zeilen
    assert not any("leer" in z for z in zeilen)  # war ohne Stellen, ist ohne Stellen
    # von Hand weggelassen: kein Verlust
    zeilen, verloren = letzter_stand.vergleiche(vorher, neu, aktiv, ["hamburg"])
    assert verloren == []
    assert "  hamburg: weggelassen (von Hand), veröffentlicht mit 8 Stellen" in zeilen
    # gebaut, aber ohne Stellen
    _, verloren = letzter_stand.vergleiche(vorher, _index({"berlin": 10, "hamburg": 0,
                                                           "weniger": 10}), aktiv, [])
    assert verloren == ["hamburg: im veröffentlichten Stand mit 8 Stellen, jetzt ohne Stellen"]


def test_vergleiche_gemeinden():
    vorher = _index({"berlin": 2})
    _, verloren = letzter_stand.vergleiche(vorher, _index({"berlin": 2}, ags=False), ["berlin"],
                                           [])
    assert len(verloren) == 1 and verloren[0].startswith("Gemeinden (VG250): im veröffentlichten "
                                                         "Stand bei 2 Stellen, jetzt bei keiner")
    # hatte schon der veröffentlichte Stand keine, ist das kein Verlust
    assert letzter_stand.vergleiche(_index({"berlin": 2}, ags=False),
                                    _index({"berlin": 2}, ags=False), ["berlin"], [])[1] == []


def test_geschuetzt():
    vorher = _index({"berlin": 3, "hamburg": 0, "alt": 2})
    aktiv = ["berlin", "hamburg", "neu"]
    assert letzter_stand.geschuetzt(vorher, aktiv, []) == {"berlin"}
    assert letzter_stand.geschuetzt(vorher, aktiv, ["berlin"]) == set()
    # ohne veröffentlichten Stand oder bei unbekanntem Aufbau: jede Quelle muss gebaut werden
    assert letzter_stand.geschuetzt(None, aktiv, ["neu"]) == {"berlin", "hamburg"}
    assert letzter_stand.geschuetzt({"version": 99}, aktiv, []) == set(aktiv)
    zeilen, verloren = letzter_stand.vergleiche({"version": 99}, vorher, aktiv, [])
    assert verloren == [] and "ohne lesbare Quellenliste" in zeilen[0]


def _site_mit(monkeypatch, fehler: dict[str, str], gebaut: dict[str, int]):
    """bau.site mit erfundenen Quellen: `fehler` lassen sich nicht lesen, `gebaut` hat so viele
    Stellen (index.json aus `_index`, geprüft wie vor dem Schreiben)."""
    codes = [*fehler, *gebaut]
    monkeypatch.setattr(bau, "dauerquellen", lambda p=None: {c: {"code": c} for c in codes})
    monkeypatch.setattr(bau, "baue", lambda pfade, nur=None: (
        [({"code": c}, None) for c in gebaut if not nur or c in nur], {},
        {c: e for c, e in fehler.items() if not nur or c in nur}))
    monkeypatch.setattr(bau.gemeinden_, "lese", lambda pfade: (None, []))
    monkeypatch.setattr(bau.site_, "statistik", lambda g: [])
    geschrieben = []

    def schreibe(gelesen, pfade, erzeugt, gemeinden, pruefe=None):
        index = _index({q["code"]: gebaut[q["code"]] for q, _ in gelesen})
        if pruefe:
            pruefe(index)
        geschrieben.append(index)
        return [], ["geschrieben"]

    monkeypatch.setattr(bau.site_, "schreibe", schreibe)
    return geschrieben


def test_site_ohne_vorher_muss_jede_quelle_bauen(monkeypatch):
    geschrieben = _site_mit(monkeypatch, {"hamburg": "FileNotFoundError('stellen.json')"},
                            {"berlin": 3})
    with pytest.raises(Verlust, match="hamburg: nicht gebaut"):
        bau.site()
    assert geschrieben == []
    _, zeilen = bau.site(ohne=["hamburg"])
    assert geschrieben and zeilen[0] == "WEGGELASSEN (von Hand): hamburg"


def test_site_mit_vorher(monkeypatch):
    fehler = {"hamburg": "FileNotFoundError('stellen.json')"}
    geschrieben = _site_mit(monkeypatch, fehler, {"berlin": 3})
    # veröffentlicht: nichts schreiben
    with pytest.raises(Verlust) as v:
        bau.site(vorher=_index({"berlin": 3, "hamburg": 8}))
    assert v.value.verloren == ["hamburg: nicht gebaut (FileNotFoundError('stellen.json'))"]
    assert geschrieben == []
    # noch nie in der Karte (neue Quelle): fehlt weiter, der Bericht nennt sie
    _, zeilen = bau.site(vorher=_index({"berlin": 3}))
    assert len(geschrieben) == 1
    assert ("FEHLER hamburg: nicht gebaut (FileNotFoundError('stellen.json')) – war nicht in der "
            "Karte, fehlt weiter") in zeilen
    # gebaut, aber ohne Stellen: erst der Vergleich vor dem Schreiben merkt es
    geschrieben = _site_mit(monkeypatch, {}, {"berlin": 3, "hamburg": 0})
    with pytest.raises(Verlust, match="hamburg: im veröffentlichten Stand mit 8 Stellen"):
        bau.site(vorher=_index({"berlin": 3, "hamburg": 8}))
    assert geschrieben == []


Q = {"code": "test_ls", "name": "Test (Rad)", "land": "BY", "lizenz": "CC BY 4.0",
     "lizenz_url": "https://creativecommons.org/licenses/by/4.0/", "titel": "Test"}


def test_schreibe_prueft_vor_dem_schreiben(pfade):
    """Wirft `pruefe`, bleibt der alte Stand in public/data/dauer/ unverändert."""
    (pfade.config / FERIEN).mkdir(parents=True)
    shutil.copy(PIPELINE / "config" / FERIEN / "BY.csv", pfade.config / FERIEN)
    r = Messreihe.leer("test_ls", date(2025, 6, 2), date(2025, 6, 2),
                       [Dauerstelle("test_ls", "a", "Stelle a", None, None, 10.9, 48.37, "BY")],
                       ("rad",))
    setze_lokal(r, "rad", np.zeros(24, dtype=int),
                np.array(["2025-06-02"] * 24, dtype="datetime64[D]"), np.arange(24),
                np.full(24, 1))
    ziel = pfade.karte / "dauer"
    _lege(ziel, {"index.json": '{"alt": true}', "0.json": "alt"})

    def pruefe(index):
        assert index["quellen"][0]["stellen"] == 1
        raise Verlust(["test"])

    with pytest.raises(Verlust):
        site.schreibe([(Q, r)], pfade, erzeugt=date(2026, 12, 8), pruefe=pruefe)
    assert _inhalt(ziel) == {"index.json": '{"alt": true}', "0.json": "alt"}
    site.schreibe([(Q, r)], pfade, erzeugt=date(2026, 12, 8), pruefe=lambda index: None)
    assert json.loads((ziel / "index.json").read_text())["quellen"][0]["code"] == "test_ls"


def test_cli_dauer_site_verlust(monkeypatch, tmp_path):
    vorher = tmp_path / "index.json"
    vorher.write_text(json.dumps(_index({"berlin": 3, "hamburg": 8})))
    gesehen = {}

    def site_(erzeugt=None, ohne=None, vorher=None):
        gesehen["vorher"] = vorher
        if not ohne:
            raise Verlust(["hamburg: nicht gebaut (FileNotFoundError())"])
        return [], ["gebaut"]

    monkeypatch.setattr(bau, "site", site_)
    r = CliRunner().invoke(cli.app, ["dauer", "site", "--vorher", str(vorher)])
    assert r.exit_code == 1
    assert "VERLUST hamburg: nicht gebaut (FileNotFoundError())" in r.output
    assert "Nichts geschrieben" in r.output and "--ohne" in r.output
    assert gesehen["vorher"]["quellen"][1] == {"code": "hamburg", "stellen": 8}
    r = CliRunner().invoke(cli.app, ["dauer", "site", "--vorher", str(vorher), "--ohne",
                                     "hamburg"])
    assert (r.exit_code, r.output) == (0, "gebaut\n")


def test_baue_nennt_den_fehler_der_quelle(monkeypatch, pfade):
    """Eine Quelle, die sich nicht lesen lässt, hält die anderen nicht auf; der Fehler nennt die
    Stelle im Adapter (für den Bericht und VERLUST)."""
    class Bericht:
        def zeilen(self):
            return ["gelesen"]

    def lese(q, p, bericht):
        if q["code"] == "a":
            raise FileNotFoundError("stellen.json")
        return SimpleNamespace(stellen=[])

    monkeypatch.setattr(bau, "dauerquellen",
                        lambda p=None: {c: {"code": c, "adapter": "test"} for c in ("a", "b")})
    monkeypatch.setitem(bau.ADAPTER, "test", SimpleNamespace(lese=lese, Bericht=Bericht))
    gelesen, berichte, fehler = bau.baue(pfade)
    assert [q["code"] for q, _ in gelesen] == ["b"] and berichte == {"b": ["gelesen"]}
    assert fehler["a"].startswith("FileNotFoundError('stellen.json') in test_letzter_stand.py:")
