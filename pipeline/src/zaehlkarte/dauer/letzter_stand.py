"""Der letzte Stand der Dauerzählstellen: Nichts Altes geht verloren, bevor das Neue da ist.

1. Abruf (`zaehlkarte dauer fetch`, `gesichert`): Vor dem Abruf einer Quelle kopiert der Lauf
   ihren Ordner (pipeline/data/raw/<code>/) nach raw/_vor_dem_abruf/<code>/. Scheitert der Abruf,
   gilt wieder genau dieser Stand – auch wenn der Adapter schon Dateien gelöscht, ersetzt oder
   halb geschrieben hatte (Münster leert seinen Ordner vor dem Entpacken, München löscht
   überholte Dateien, Berlin ersetzt ein Archiv vor dem Vergleich der Prüfsumme). Ausgenommen ist
   das Gedächtnis (raw/<code>/gedaechtnis/): Es bleibt, wie der Abruf es hinterlassen hat – es
   wächst nur, und `werkzeuge/gedaechtnis.py ablegen` ersetzt nie mit weniger Werten. Gab es
   noch keinen Stand (erster Abruf, kein Cache), bleibt, was der Abruf geholt hat.
2. Bau (`zaehlkarte dauer site --vorher <index.json>`, `vergleiche`): Der neue Stand wird mit dem
   veröffentlichten verglichen (index.json im Release-Asset). Fehlt eine Quelle, die dort
   Stellen hatte, oder hat sie keine mehr, schreibt der Bau nichts (`Verlust`): Die Karte bleibt
   beim alten Stand, bis die Quelle wieder antwortet oder jemand sie ausdrücklich weglässt
   (`--ohne`, auf main nur auf Beschluss der Projektleitung). Ebenso, wenn der veröffentlichte
   Stand Gemeinden je Stelle hatte und der neue keine. Quellen, die nicht mehr `status: live`
   sind, dürfen fehlen – so lässt sich eine Quelle auf Bitte der Rechteinhaber sofort entfernen.
   Ohne veröffentlichten Stand (erste Vorschau eines Branches) muss jede Quelle gebaut werden.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path

SICHERUNG = "_vor_dem_abruf"  # unter pipeline/data/raw/, nicht im Actions-Cache
GEDAECHTNIS = "gedaechtnis"
GANZ = ".ganz"  # Marke: die Sicherung ist vollständig, nichts daraus ist zurückgelegt
WENIGER = 0.8  # Warnung, wenn eine Quelle mehr als ein Fünftel ihrer Stellen verliert


STELLEN = ("Stelle", "Stellen")  # Dauerzählstellen; Verkehrsmengen: Abschnitte und Zählstellen


def _anzahl(n: int, einheit: tuple[str, str] = STELLEN) -> str:
    return f"1 {einheit[0]}" if n == 1 else f"{n} {einheit[1]}"


class Zuruecklegen(RuntimeError):
    """Der Abruf scheiterte, und auch das Zurücklegen des alten Stands – die Sicherung bleibt."""


class Verlust(Exception):
    """Der neue Stand hätte weniger als der veröffentlichte – nichts schreiben, nichts ablegen."""

    def __init__(self, verloren: list[str]):
        self.verloren = verloren
        super().__init__("; ".join(verloren))

    def zeilen(self) -> list[str]:
        return [*(f"VERLUST {v}" for v in self.verloren),
                "Nichts geschrieben – die Karte bleibt beim veröffentlichten Stand. Antwortet die "
                "Quelle wieder, baut der nächste Lauf sie mit. Weglassen nur ausdrücklich: "
                "--ohne <code> (Workflow: Eingabe `ohne`; auf main nur auf Beschluss der "
                "Projektleitung)."]


# --- 1. Abruf: erst laden, dann ersetzen ---

def _entferne(pfad: Path) -> None:
    if pfad.is_dir() and not pfad.is_symlink():
        shutil.rmtree(pfad)
    else:
        pfad.unlink()


def _eintraege(ordner: Path) -> list[Path]:
    """Was zum Stand einer Quelle gehört: alles im Ordner außer dem Gedächtnis."""
    if not ordner.is_dir():
        return []
    return sorted(p for p in ordner.iterdir() if p.name != GEDAECHTNIS)


def sichere(ordner: Path, sicherung: Path) -> bool:
    """Den Stand vor dem Abruf kopieren. -> False, wenn es keinen gibt (dann bleibt nach einem
    gescheiterten Abruf, was er geholt hat)."""
    eintraege = _eintraege(ordner)
    if not eintraege:
        return False
    sicherung.mkdir(parents=True)
    for p in eintraege:
        if p.is_dir() and not p.is_symlink():
            shutil.copytree(p, sicherung / p.name, symlinks=True)
        else:
            shutil.copy2(p, sicherung / p.name, follow_symlinks=False)
    (sicherung / GANZ).touch()
    return True


def zurueck(ordner: Path, sicherung: Path) -> None:
    """Den gesicherten Stand zurücklegen: Was der Abruf neu angelegt hat, geht; jeder gesicherte
    Eintrag ersetzt seinen Gegenpart. Das Gedächtnis bleibt, wie es ist."""
    (sicherung / GANZ).unlink()  # ab hier unvollständig: ein Abbruch braucht einen Blick von Hand
    gesichert = {p.name for p in sicherung.iterdir()}
    for p in _eintraege(ordner):
        if p.name not in gesichert:
            _entferne(p)
    ordner.mkdir(parents=True, exist_ok=True)
    for name in sorted(gesichert):
        ziel = ordner / name
        if ziel.exists() or ziel.is_symlink():
            _entferne(ziel)
        (sicherung / name).rename(ziel)
    sicherung.rmdir()


def reste(ordner: Path, sicherung: Path) -> list[str]:
    """Liegt noch eine Sicherung von einem abgebrochenen Lauf (Prozess beendet mitten im Abruf),
    ist sie der letzte vollständige Stand: zurücklegen. Fehlt ihre Marke, brach der Lauf mitten
    im Zurücklegen ab – dann nichts anfassen (Fehler der Quelle, Blick von Hand)."""
    if not sicherung.exists():
        return []
    if not (sicherung / GANZ).is_file():
        raise RuntimeError(f"unvollständige Sicherung in {sicherung} (Abbruch beim Zurücklegen) "
                           "– von Hand prüfen und löschen, erst dann holt der Abruf die Quelle")
    zurueck(ordner, sicherung)
    return [f"{ordner.name}: Stand vor einem abgebrochenen Abruf zurückgelegt"]


@contextmanager
def gesichert(ordner: Path, sicherung: Path) -> Iterator[bool]:
    """Den Abruf einer Quelle einrahmen: vorher sichern, bei einem Fehler (auch einem Abbruch von
    Hand) zurücklegen und den Fehler weiterreichen, sonst die Sicherung verwerfen. -> ob es einen
    Stand gab."""
    try:
        hatte = sichere(ordner, sicherung)
    except BaseException:
        shutil.rmtree(sicherung, ignore_errors=True)  # halbe Kopie; der Ordner ist unberührt
        raise
    try:
        yield hatte
    except BaseException:
        if hatte:
            try:
                zurueck(ordner, sicherung)
            except Exception as e:
                raise Zuruecklegen(f"alter Stand nicht zurückgelegt ({e!r}) – die Sicherung "
                                   f"liegt in {sicherung}") from e
        raise
    shutil.rmtree(sicherung, ignore_errors=True)


# --- 2. Bau: keine Quelle verschwindet still ---

def stellen_je_quelle(index: dict) -> dict[str, int] | None:
    """Stellen je Quelle laut index.json (`quellen[].code` und `quellen[].stellen`, bei den
    Verkehrsmengen `linien` + `punkte`) – None, wenn der Aufbau nicht passt (dann gilt der strenge
    Fall: jede Quelle muss gebaut werden)."""
    quellen = index.get("quellen") if isinstance(index, dict) else None
    if not isinstance(quellen, list) or not all(isinstance(q, dict) and "code" in q
                                                for q in quellen):
        return None
    return {q["code"]: int(q.get("stellen") or 0) if "stellen" in q
            else int(q.get("linien") or 0) + int(q.get("punkte") or 0) for q in quellen}


def mit_gemeinde(index: dict) -> int:
    """Stellen mit Gemeinde (`ags` in der Tabelle `stellen`)."""
    st = index.get("stellen") if isinstance(index, dict) else None
    felder = st.get("felder") if isinstance(st, dict) else None
    if not isinstance(felder, list) or "ags" not in felder:
        return 0
    i = felder.index("ags")
    return sum(1 for z in st.get("werte") or [] if len(z) > i and z[i])


def geschuetzt(vorher: dict | None, aktiv: Iterable[str], ohne: Iterable[str]) -> set[str]:
    """Quellen, die der Bau nicht verlieren darf: die mit Stellen im veröffentlichten Stand (ohne
    ihn oder bei unpassendem Aufbau: alle), soweit noch live und nicht weggelassen."""
    aktiv, ohne = set(aktiv), set(ohne)
    alt = stellen_je_quelle(vorher) if vorher is not None else None
    basis = aktiv if alt is None else {c for c, n in alt.items() if n}
    return (basis & aktiv) - ohne


def vergleiche(vorher: dict, neu: dict, aktiv: Iterable[str], ohne: Iterable[str],
               einheit: tuple[str, str] = STELLEN) -> tuple[list[str], list[str]]:
    """Neuer gegen veröffentlichten Stand. -> (Berichtszeilen, Verluste). Verlust: eine Quelle
    mit Stellen im veröffentlichten Stand, noch live und nicht weggelassen, fehlt oder hat keine
    Stellen mehr; oder die Gemeinden je Stelle fehlen. Mehr als ein Fünftel weniger Stellen ist
    nur eine Warnung (Zeile „WARNUNG …“): Zählstellen werden auch abgebaut."""
    aktiv, ohne = set(aktiv), set(ohne)
    alt, jetzt = stellen_je_quelle(vorher), stellen_je_quelle(neu) or {}
    if alt is None:
        return ["Vergleich: veröffentlichter Stand ohne lesbare Quellenliste – jede Quelle "
                "musste gebaut werden"], []
    def summe(je: dict[str, int]) -> str:
        return f"{sum(1 for n in je.values() if n)} Quellen, {_anzahl(sum(je.values()), einheit)}"

    zeilen = [f"Vergleich mit dem veröffentlichten Stand (erzeugt {vorher.get('erzeugt', '?')}): "
              f"{summe(alt)} -> {summe(jetzt)}"]
    verloren: list[str] = []
    for code, n_alt in alt.items():
        n = jetzt.get(code, 0)
        if n == n_alt:
            continue
        if n_alt and not n:
            if code in ohne:
                zeilen.append(f"  {code}: weggelassen (von Hand), veröffentlicht mit "
                              f"{_anzahl(n_alt, einheit)}")
            elif code not in aktiv:
                zeilen.append(f"  {code}: nicht mehr live in der Konfiguration – entfernt "
                              f"({_anzahl(n_alt, einheit)})")
            else:
                verloren.append(f"{code}: im veröffentlichten Stand mit "
                                f"{_anzahl(n_alt, einheit)}, jetzt "
                                + (f"ohne {einheit[1]}" if code in jetzt else "nicht gebaut"))
        elif n < n_alt * WENIGER:
            zeilen.append(f"WARNUNG {code}: {n_alt} -> {_anzahl(n, einheit)} (mehr als ein "
                          "Fünftel weniger) – Abruf und Quelle prüfen")
        else:
            zeilen.append(f"  {code}: {n_alt} -> {_anzahl(n, einheit)}")
    zeilen += [f"  {code}: neu ({_anzahl(n, einheit)})" for code, n in jetzt.items()
               if code not in alt and n]
    if (g_alt := mit_gemeinde(vorher)) and not mit_gemeinde(neu):
        verloren.append(f"Gemeinden (VG250): im veröffentlichten Stand bei {_anzahl(g_alt)}, "
                        "jetzt bei keiner – fehlen die Gemeindegrenzen? (zaehlkarte dauer fetch)")
    return zeilen, verloren
