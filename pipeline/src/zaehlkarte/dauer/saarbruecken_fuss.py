"""Saarbrücken: Passantenfrequenz Bahnhofstraße – Fußgänger je Tag, eine CSV im Open-Data-Portal
der Stadt (CKAN, `opendata.saarbruecken.de`, öffentlich seit 26.11.2026; Datensatz des Amts für
Wirtschaftsförderung & Arbeitsmarkt). Nur Tageswerte: in der Karte als Tageswerte der Quelle
(modell.py), wie Augsburgs Radzählstationen.

Aufbau (Stand Dezember 2026, Ressource vom 23.06.2026):
- Kopf „Datum;KW;Montag;Dienstag;Mittwoch;Donnerstag;Freitag;Samstag;Sonntag;Summe;Veränderung
  Datum zu Bezugswert“, je Kalenderwoche eine Zeile („06.04. bis 12.04.;KW 15 (2026);15976;…;
  297739;1“): Personen je Wochentag, „Summe“ die der Woche; die letzte Spalte ist ein Verhältnis
  zu einem nicht erklärten Bezugswert und wird nicht übernommen.
- Das Datum eines Werts ergibt sich aus Kalenderwoche (ISO 8601, Jahr in Klammern) und Wochentag.
  „Datum“ nennt Anfang und Ende der Woche ohne Jahr. Passt die Woche zu keinem der beiden, wird
  sie nicht übernommen; Tippfehler an einem Ende stehen im Bericht (2025: KW 5 „27.01. bis
  02.03.“, KW 35 „25.08. bis 31.09.“).
- Datei: UTF-8 ohne BOM, Zeilenende CRLF, 224 Wochen (KW 1/2022 bis KW 15/2026 absteigend, dann
  KW 15/2019); alle Wochensummen stimmen, keine leeren Zellen.
- Fallen: Wochen mit denselben sieben Werten (KW 35 und KW 37 2025) – eine ist eine Kopie, welche,
  sagt die Datei nicht: beide nicht übernommen. Weicht „Summe“ von der Summe der Tage ab, ist eine
  Zelle falsch, welche, ist unklar: die Woche nicht übernommen. Dieselbe Woche zweimal mit
  verschiedenen Werten: nicht übernommen. Die Zeilen stehen nicht in zeitlicher Folge (KW 15/2019
  am Ende).
- Keine Stunden: Ob ein Tag vollständig gezählt ist, lässt sich nicht prüfen; der Tageswert gilt
  wie geliefert (auch 0), ein leerer Wert als nicht gezählt. Tage ab dem Stand der Datei (dem Tag
  ihres Hochladens) übernimmt die Zählkarte nicht – sie können nur zum Teil gezählt sein.
- Abruf über die CKAN-API (`package_show` mit der Kennung des Datensatzes, `datensatz` – sein Name
  trägt die Jahre und kann sich ändern), daraus die eine CSV-Ressource. robots.txt sperrt nur
  `/dataset?*`. Die Lizenz nennt das Portal nur als „datenliz-de“, ohne Variante (Hinweis an der
  Quelle).

Schlüssel der Quelldatei: `api` (Basis des Portals), `datensatz` (Kennung), `stelle` (kennung,
name, abschnitt, lon, lat, hinweise).
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

import numpy as np

from zaehlkarte.config import Pfade
from zaehlkarte.dauer.modell import Dauerstelle, Messreihe, kuerze, setze_tage

DATEI = "passantenfrequenz.csv"
TAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
KW = re.compile(r"KW\s*(\d{1,2})\s*\(\s*(\d{4})\s*\)")
SPANNE = re.compile(r"(\d{1,2})\.\s*(\d{1,2})\.?\s*bis\s*(\d{1,2})\.\s*(\d{1,2})\.?")
TAUSENDER = re.compile(r"\d{1,3}(\.\d{3})+")


@dataclass
class Bericht:
    wochen: int = 0  # Zeilen mit lesbarer Kalenderwoche
    unlesbar: list[str] = field(default_factory=list)  # Zeilen ohne lesbare Woche
    datum_falsch: list[str] = field(default_factory=list)  # Woche passt weder zu Anfang noch Ende
    tippfehler: list[str] = field(default_factory=list)  # nur Anfang oder Ende passt
    summe_falsch: list[str] = field(default_factory=list)
    kopien: list[str] = field(default_factory=list)  # Wochen mit denselben sieben Werten
    doppelt: list[str] = field(default_factory=list)  # dieselbe Woche mit verschiedenen Werten
    unlesbare_werte: int = 0
    ab_stand: int = 0  # Werte ab dem Stand der Datei, nicht übernommen
    tage: int = 0
    widerspruch: int = 0
    nullen: int = 0
    wochen_je_jahr: Counter = field(default_factory=Counter)
    bis: str | None = None

    def zeilen(self) -> list[str]:
        z = [f"{self.wochen} Wochen gelesen, {self.tage} Tageswerte in der Karte "
             f"(widersprüchlich: {self.widerspruch}, unlesbare Werte: {self.unlesbare_werte}, "
             f"ab dem Stand der Datei: {self.ab_stand}, davon 0: {self.nullen}); "
             f"jüngster Tag {self.bis}",
             "Wochen je Jahr: " + ", ".join(f"{j} {n}" for j, n in sorted(
                 self.wochen_je_jahr.items()))]
        for titel, liste in (("nicht übernommen, Woche passt nicht zum Datum", self.datum_falsch),
                             ("nicht übernommen, Summe passt nicht", self.summe_falsch),
                             ("nicht übernommen, gleiche Werte wie eine andere Woche",
                              self.kopien),
                             ("nicht übernommen, dieselbe Woche mit verschiedenen Werten",
                              self.doppelt),
                             ("unlesbare Zeilen", self.unlesbar),
                             ("übernommen, Tippfehler im Datum", self.tippfehler)):
            if liste:
                z.append(f"{titel}: {', '.join(liste)}")
        return z


def hole(q: dict, pfade: Pfade) -> list[str]:
    """Metadaten des Datensatzes über die CKAN-API, dann die eine CSV-Ressource."""
    from zaehlkarte import abruf

    ordner = pfade.roh / q["code"]
    ordner.mkdir(parents=True, exist_ok=True)
    paket = abruf.hole(f"{q['api']}/api/3/action/package_show",
                       params={"id": q["datensatz"]}).json()["result"]
    csvs = [r for r in paket.get("resources") or []
            if (r.get("format") or "").strip().upper() == "CSV"]
    if len(csvs) != 1:
        raise ValueError(f"{q['code']}: {len(csvs)} CSV-Ressourcen im Datensatz "
                         f"{paket.get('name')} – erwartet genau eine")
    res = csvs[0]
    url = re.sub(r"^http://", "https://", res["url"])
    abruf.lade(url, ordner / DATEI)
    roh = (ordner / DATEI).read_bytes()
    (ordner / "abruf.json").write_text(json.dumps({
        "abgerufen": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "datensatz": paket.get("name"), "titel": paket.get("title"),
        "lizenz": paket.get("license_id"), "metadaten_geaendert": paket.get("metadata_modified"),
        "ressource": {k: res.get(k) for k in ("id", "name", "created", "last_modified", "size")},
        "url": url, "bytes": len(roh), "sha256": hashlib.sha256(roh).hexdigest(),
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return [f"{q['code']}: Datei geholt ({len(roh) / 1e3:.0f} kB, Stand "
            f"{res.get('last_modified') or res.get('created')}, Lizenz laut Portal "
            f"„{paket.get('license_id')}“)"]


def wert(text: str) -> int | None:
    """„15976“ oder „15.976“ -> 15976; leer -> None (nicht gezählt); sonst ValueError."""
    text = text.strip().replace(" ", "").replace(" ", "")
    if not text:
        return None
    if TAUSENDER.fullmatch(text):
        text = text.replace(".", "")
    if not text.isdigit():
        raise ValueError(text)
    return int(text)


def woche(kw: str, spanne: str) -> tuple[date | None, str]:
    """(Montag der Woche, Befund) aus „KW 15 (2026)“ und „06.04. bis 12.04.“. Befund: „ok“,
    „tippfehler“ (nur Anfang oder Ende passt), „falsch“ (keins passt) oder „unlesbar“."""
    m = KW.search(kw)
    if not m:
        return None, "unlesbar"
    try:
        montag = date.fromisocalendar(int(m[2]), int(m[1]), 1)
    except ValueError:
        return None, "unlesbar"
    s = SPANNE.search(spanne)
    if not s:
        return montag, "falsch"
    sonntag = montag + timedelta(days=6)
    anfang = (int(s[1]), int(s[2])) == (montag.day, montag.month)
    ende = (int(s[3]), int(s[4])) == (sonntag.day, sonntag.month)
    return montag, "ok" if anfang and ende else "tippfehler" if anfang or ende else "falsch"


def stand(pfade: Pfade, code: str) -> date | None:
    """Tag, an dem die Ressource zuletzt hochgeladen wurde (aus abruf.json), sonst None."""
    pfad = pfade.roh / code / "abruf.json"
    if not pfad.exists():
        return None
    res = json.loads(pfad.read_text(encoding="utf-8")).get("ressource") or {}
    t = res.get("last_modified") or res.get("created")
    return date.fromisoformat(t[:10]) if t else None


def lese(q: dict, pfade: Pfade, bericht: Bericht) -> Messreihe:
    pfad = pfade.roh / q["code"] / DATEI
    if not pfad.exists():
        raise ValueError(f"{q['code']}: keine Datei {pfad} – erst `zaehlkarte dauer fetch`")
    roh = pfad.read_bytes()
    try:
        text = roh.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = roh.decode("cp1252")
    zeilen = [r for r in csv.reader(io.StringIO(text), delimiter=";") if any(x.strip() for x in r)]
    k = next((i for i, r in enumerate(zeilen) if {"KW", "Montag"} <= {x.strip() for x in r}), None)
    if k is None:
        raise ValueError(f"{q['code']}: kein Kopf mit „KW“ und „Montag“ in {pfad}: {zeilen[:2]}")
    kopf = {name.strip(): i for i, name in enumerate(zeilen[k])}
    fehlt = [n for n in ("Datum", "KW", *TAGE, "Summe") if n not in kopf]
    if fehlt:
        raise ValueError(f"{q['code']}: Spalten fehlen im Kopf der Datei: {fehlt} "
                         f"({';'.join(zeilen[k])})")
    zeilen = zeilen[k:]

    def zelle(r: list[str], name: str) -> str:
        i = kopf[name]
        return r[i] if i < len(r) else ""

    # je Woche die sieben Werte (None: leer oder unlesbar); dieselbe Woche zweimal: gleich -> eine
    wochen: dict[date, list[tuple[int | None, ...]]] = defaultdict(list)
    namen: dict[date, str] = {}
    for r in zeilen[1:]:
        kw, spanne = zelle(r, "KW").strip(), zelle(r, "Datum").strip()
        montag, befund = woche(kw, spanne)
        name = f"{kw} [{spanne}]"
        if montag is None:
            bericht.unlesbar.append(name if kw else ";".join(r)[:40])
            continue
        bericht.wochen += 1
        if befund == "falsch":
            bericht.datum_falsch.append(name)
            continue
        if befund == "tippfehler":
            bericht.tippfehler.append(name)
        werte: list[int | None] = []
        unlesbar = False
        for t in TAGE:
            try:
                werte.append(wert(zelle(r, t)))
            except ValueError:
                bericht.unlesbare_werte += 1
                werte.append(None)
                unlesbar = True
        try:
            summe = wert(zelle(r, "Summe"))
        except ValueError:
            summe = None
        tage = sum(w or 0 for w in werte)
        if not unlesbar and summe is not None and summe != tage:
            bericht.summe_falsch.append(f"{name} (Summe {summe}, Tage {tage})")
            continue
        wochen[montag].append(tuple(werte))
        namen[montag] = kw
    behalten: dict[date, tuple[int | None, ...]] = {}
    for montag, liste in wochen.items():
        if len(set(liste)) > 1:
            bericht.doppelt.append(namen[montag])
        else:
            behalten[montag] = liste[0]
    # Kopien: dieselben sieben Werte (alle gezählt, nicht alle 0) in verschiedenen Wochen
    je_werte: dict[tuple, list[date]] = defaultdict(list)
    for montag, werte in behalten.items():
        if None not in werte and any(werte):
            je_werte[werte].append(montag)
    for montage in je_werte.values():
        if len(montage) > 1:
            for montag in sorted(montage):
                bericht.kopien.append(namen[montag])
                del behalten[montag]
    letzter = stand(pfade, q["code"])
    eintraege: list[tuple[date, int]] = []
    for montag, werte in behalten.items():
        bericht.wochen_je_jahr[montag.isocalendar().year] += 1
        for i, w in enumerate(werte):
            tag = montag + timedelta(days=i)
            if w is None:
                continue
            if letzter is not None and tag >= letzter:
                bericht.ab_stand += 1
                continue
            eintraege.append((tag, w))
    if not eintraege:
        raise ValueError(f"{q['code']}: keine Werte in {pfad}")
    s = q["stelle"]
    stellen = [Dauerstelle(
        quelle=q["code"], kennung=s["kennung"], name=s["name"], abschnitt=s.get("abschnitt"),
        richtung=None, lon=float(s["lon"]), lat=float(s["lat"]), land=q["land"],
        hinweise=list(s.get("hinweise") or []))]
    von = min(t for t, _ in eintraege)
    bis = max(t for t, _ in eintraege)
    reihe = Messreihe.leer(q["code"], von, bis, stellen, ("fuss",), tagesgruppen=("fuss",))
    bericht.tage, bericht.widerspruch = setze_tage(
        reihe, "fuss", np.zeros(len(eintraege), dtype=np.int64),
        np.array([t for t, _ in eintraege], dtype="datetime64[D]"),
        np.array([w for _, w in eintraege], dtype=np.int64))
    bericht.nullen = sum(1 for _, w in eintraege if w == 0)
    kuerze(reihe)
    bericht.bis = reihe.tag(reihe.tage - 1).isoformat()
    reihe.verfahren = [(reihe.von, reihe.tag(reihe.tage - 1),
                        "Tageswerte laut Datei der Stadt (je Kalenderwoche eine Zeile, keine "
                        "Stunden)")]
    return reihe
