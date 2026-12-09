"""Bund: automatische Dauerzählstellen an Autobahnen und Bundesstraßen, wie die BASt sie
veröffentlicht – Stundenwerte je Fahrtrichtung für Kfz und Schwerverkehr bzw. Lkw.

Beschluss der Projektleitung vom 07.12.2026: Autobahnen und Bundesstraßen gehören dazu (der
Wunsch vom 15.11.2026, sie wegzulassen, gilt nicht mehr), zunächst die Jahre 2023–2025, und keine
Zählstelle doppelt – was eine Quelle des Landes schon in die Karte bringt, bleibt hier draußen.

Aufbau (Probe im CI des Branches `bast-dauer`, Dezember 2026):
- Je Jahr zwei ZIP (`archiv` in der Quelldatei): `JJJJ_A_S.zip` (Autobahnen) und `JJJJ_B_S.zip`
  (Bundesstraßen), 150–270 MB, darin je eine Textdatei mit 5,6–8,3 Millionen Zeilen (1,3–1,9 GB):
  eine Zeile je Zählstelle und Stunde, `;`, Zahlen rechtsbündig mit Leerzeichen, nach jedem Wert
  sein Prüfkennzeichen. Spalten: TKNR (TK25-Blatt), Zst (Nummer der Zählstelle), Land (Schlüssel
  wie im AGS, 08 = Baden-Württemberg), Strklas (A, B), Strnum, Datum (JJMMTT), Wotag, Fahrtzw,
  Stunde (01–24: Ende der Stunde in Ortszeit, 01 = 0–1 Uhr), KFZ_R1, KFZ_R2, Lkw_R1, Lkw_R2 und die
  Arten je Richtung (PLZ, Pkw, Lfw, Mot, PmA, Bus, LoA, Lzg, Sat, Son). Unterscheidet ein Gerät
  nur zwei Klassen, stehen die Arten auf -1 mit „x“.
- Dieselben Werte gibt es je Zählstelle und Jahr (`videos/JJJJ/zstNNNN.zip`) – bei 30 Sekunden
  Crawl-delay (robots.txt von bast.de) dauerten rund 7.000 Abrufe zweieinhalb Tage, die sechs
  Jahresarchive brauchen rund 20 Minuten.
- Lage: die Kartenseite der Jahresauswertung je Jahr (`karte` in der Quelldatei) – je Zählstelle
  ein Marker mit UTM-32-Koordinaten (EPSG:25832), Straße, Name und Nummer; es gilt die jüngste.
  Zählstellen ohne Marker haben keine Lage und fehlen in der Karte (Bericht).
- Fahrtrichtung: die Tabelle der Jahresauswertung je Jahr (`tabelle` in der Quelldatei, der
  CSV-Export der Seite; Probe im CI des Branches `bast-richtungen`, Dezember 2026): `;`, eine
  Kopfzeile, keine Anführungszeichen, ISO-8859-1, Zeilenende LF; je Zählstelle eine Zeile (DZ_Nr
  mit vier Ziffern) mit Fernziel_Ri1, Nahziel_Ri1, Hi_Ri1 und dasselbe für Ri2 – Hi ist die
  Himmelsrichtung, in die die Richtung fährt (2023–2025 nur N/S oder O/W; MATSims
  `CreateCountsFromBAStData` liest dieselben Spalten). In der Karte „Richtung <Fernziel>
  (<Himmelsrichtung>)“ wie bei Berlin und Baden-Württemberg (ohne Fernziel das Nahziel, ohne Ziel
  nur „Richtung Norden“), das Ziel aus der jüngsten Tabelle, in der die Zählstelle steht. Nennen
  zwei Tabellen (oder zwei Zeilen) für eine Richtung verschiedene Himmelsrichtungen oder eine
  Tabelle für beide Richtungen dieselbe, ist offen, welche Werte wohin fahren: dann wie vorher
  „Fahrtrichtung 1“ bzw. „2“ (Bericht), ebenso ohne Zeile.
- Prüfkennzeichen wie im BASt-Format der Länder (`bw_land`): gezählt sind „-“ (korrekt) und „u“
  (korrekt, aber unregelmäßig); Schätzwerte („s“, „k“), Ausfälle („a“), fehlerhafte Werte („d“)
  und die Zeitumstellung („z“) gelten als nicht gezählt.
- Datensatzbeschreibung der BASt (29.01.2015, „Datensatzbeschreibung für richtungsbezogene
  Verkehrsmengendaten“): Stunde 01 = 0–1 Uhr; „z“ = Zeitumstellung (auf MESZ bzw. auf MEZ) – an
  beiden Tagen steht 2–3 Uhr (Stunde 03) mit „z“ da, im Frühjahr für die Stunde, die es nicht
  gibt, im Herbst einmal für die doppelte (nicht gezählt, der Tag ist nicht vollständig). Die
  Spalte Lkw hängt von der Einstellung des Zählgeräts ab (Schwerverkehr oder Lkw-ähnliche) und ist
  laut BASt nicht über alle Zählstellen vergleichbar; einheitlich ergibt sich der Schwerverkehr
  (Kfz über 3,5 t zGG) aus den Fahrzeugarten: LoA (Lkw ohne Anhänger) + Lzg (Lkw mit Anhänger
  und Sattelzüge) + Bus. Arten, die ein Gerät nicht erfasst, stehen auf -1 mit „x“.
- In der Karte: je Fahrtrichtung eine Stelle (R1, R2) am Punkt der Zählstelle, Kennung
  `<Nummer>-<Richtung>` wie bei `bw_land`. Gruppen: KFZ -> kfz; Schwerverkehr -> sv = LoA + Lzg +
  Bus, wenn das Gerät die Arten erfasst (8+1 oder 5+1) und alle drei gezählt sind; erfasst es
  keine Arten (zwei Klassen), die Spalte Lkw -> lkw (die Lkw-ähnlichen, mit Pkw mit Anhänger) –
  nie ineinander umgerechnet.
- Nicht doppelt: Die Landes-Dauerzählstellen Baden-Württembergs (`bw_land_kfz`) sind dieselben
  Geräte und tragen dieselbe Nummer. `ohne_doppelte` in der Quelldatei nennt solche Quellen;
  `bau.baue` liest sie vorher und gibt ihre Kennungen als `ohne_kennungen` mit – eine Zählstelle,
  deren Nummer dort vorkommt, bleibt hier ganz draußen (Bericht).
- Rohdaten: die ZIP wie geliefert, die Kartenseiten (`karte_JJJJ.html`), die Tabellen
  (`tabelle_JJJJ.csv`) und je ZIP die Liste der Zählstellen (`<zip>.stellen.json`: Nummer, Land,
  Klasse, Straße), beim ersten Lesen erzeugt – so liest der Bau die großen Dateien nur einmal je
  Lauf.
"""

from __future__ import annotations

import csv
import html
import io
import json
import re
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import numpy as np

from zaehlkarte.config import Pfade
from zaehlkarte.datenlage import LAND  # Schlüssel des Landes (wie im AGS) -> Kürzel
from zaehlkarte.dauer.modell import LEER, Dauerstelle, Messreihe, kuerze, setze_lokal

GUT = ("-", "u")  # Prüfkennzeichen gezählter Werte
ARCHIV = re.compile(r"^(\d{4})_([AB])_S\.zip$")
MARKER = re.compile(r'addBKGPoempel\(results, "([0-9.]+),([0-9.]+),\w+,([^,"]*?): (.*?) \((\d+)\),')
ARTEN_SV = ("LoA", "Lzg", "Bus")  # Schwerverkehr laut BASt (Lzg enthält die Sattelzüge)
SPALTEN = ["Zst", "Datum", "Stunde"] + [f"{p}{a}_R{r}" for r in (1, 2)
                                        for a in ("KFZ", "Lkw", *ARTEN_SV) for p in ("", "K_")]
BLOCK = 128  # Stellen je Aufruf von setze_lokal (Speicher für die Zellen)
SEITENDATEI = 2  # Fassung von <zip>.stellen.json (2: Nummern mit vier Ziffern)
ZEILEN_JE_TEIL = 1_000_000
# Hi_Ri1, Hi_Ri2 der Tabelle: die Himmelsrichtung, in die die Richtung fährt (gesehen N, O, S, W)
HIMMEL = {"N": "Norden", "NO": "Nordosten", "O": "Osten", "SO": "Südosten", "S": "Süden",
          "SW": "Südwesten", "W": "Westen", "NW": "Nordwesten"}
TABELLE_SPALTEN = ("DZ_Nr",) + tuple(f"{s}_Ri{r}" for r in (1, 2)
                                     for s in ("Fernziel", "Nahziel", "Hi"))
# je Fahrtrichtung (Fernziel, Nahziel, Himmelsrichtung) wie geliefert
Angabe = tuple[tuple[str, str, str], tuple[str, str, str]]


@dataclass
class Bericht:
    archive: list[str] = field(default_factory=list)
    stundenzeilen: int = 0  # Zeilen in den Archiven (je Zählstelle und Stunde)
    zaehlstellen: int = 0  # Nummern in den Archiven
    ohne_lage: list[str] = field(default_factory=list)
    doppelt: list[str] = field(default_factory=list)  # schon über eine Quelle des Landes da
    richtungen: int = 0  # Stellen in der Karte (je Fahrtrichtung)
    kennungen: Counter = field(default_factory=Counter)  # (Spalte, Kennzeichen) -> Stunden
    stunden: Counter = field(default_factory=Counter)  # Gruppe -> gezählte Stunden
    sommerzeit: int = 0  # Einträge um 2 Uhr am Tag der Sommerzeit (verworfen)
    lage_jahre: Counter = field(default_factory=Counter)  # Jahr der Kartenseite -> Zählstellen
    unbekannt: list[str] = field(default_factory=list)  # Land ohne Schlüssel
    abgleich: str = ""  # mit welchen Quellen abgeglichen (ohne_doppelte)
    tabellen: dict = field(default_factory=dict)  # Jahr der Tabelle -> Zählstellen darin
    tabellen_fehler: list[str] = field(default_factory=list)  # Tabellen, nicht lesbar
    richtung_jahre: Counter = field(default_factory=Counter)  # jüngste Tabelle -> Zählstellen
    richtung_art: Counter = field(default_factory=Counter)  # Richtungen in der Karte nach Text
    richtung_offen: list[str] = field(default_factory=list)  # Tabellen widersprechen sich
    ohne_richtung: list[str] = field(default_factory=list)  # in keiner Tabelle, ohne Angabe
    himmel_unbekannt: Counter = field(default_factory=Counter)  # Hi, die HIMMEL nicht kennt

    def zeilen(self) -> list[str]:
        alle: Counter = Counter()
        for (_, k), n in self.kennungen.items():
            alle[k or "leer"] += n
        nicht = {k: n for k, n in alle.items() if k not in GUT}
        z = [f"{len(self.archive)} Archive ({', '.join(self.archive)}), {self.stundenzeilen} "
             f"Stundenzeilen, {self.zaehlstellen} Zählstellen; in der Karte {self.richtungen} "
             "Stellen je Richtung; Lage aus der Kartenseite "
             + (", ".join(f"{j}: {n}" for j, n in sorted(self.lage_jahre.items())) or "–"),
             "Richtungs-Stunden nach Prüfkennzeichen: "
             + ", ".join(f"{k} {n}" for k, n in alle.most_common()),
             "davon nicht gezählt (alles außer „-“ und „u“): "
             + (", ".join(f"{k} {n}" for k, n in sorted(nicht.items())) or "–"),
             "Stunden in der Karte: " + ", ".join(f"{g} {n}" for g, n in self.stunden.items())
             + f"; Einträge um 2 Uhr am Tag der Sommerzeit verworfen: {self.sommerzeit}"]
        if self.abgleich:
            z.append(self.abgleich)
        if self.doppelt:
            z.append(f"schon über eine Quelle des Landes in der Karte ({len(self.doppelt)}, nicht "
                     f"übernommen): {', '.join(self.doppelt)}")
        if self.ohne_lage:
            z.append(f"ohne Lage (nicht in der Karte, {len(self.ohne_lage)}): "
                     + ", ".join(self.ohne_lage))
        if self.unbekannt:
            z.append(f"Land unbekannt: {', '.join(self.unbekannt)}")
        z.append("Fahrtrichtung aus der Tabelle der Jahresauswertung ("
                 + (", ".join(f"{j}: {n} Zählstellen" for j, n in sorted(self.tabellen.items()))
                    or "keine Tabelle")
                 + "): " + ", ".join(f"{k} {n}" for k, n in self.richtung_art.most_common())
                 + "; je Zählstelle aus der jüngsten Tabelle "
                 + (", ".join(f"{j}: {n}" for j, n in sorted(self.richtung_jahre.items())) or "–"))
        if self.tabellen_fehler:
            z.append(f"Tabelle nicht lesbar: {'; '.join(self.tabellen_fehler)}")
        if self.richtung_offen:
            z.append(f"Fahrtrichtung offen – die Tabellen widersprechen sich, „Fahrtrichtung 1/2“ "
                     f"({len(self.richtung_offen)}): {', '.join(self.richtung_offen)}")
        if self.ohne_richtung and self.tabellen:
            z.append(f"ohne Fahrtrichtung in den Tabellen, „Fahrtrichtung 1/2“ "
                     f"({len(self.ohne_richtung)}): {', '.join(self.ohne_richtung)}")
        if self.himmel_unbekannt:
            z.append("Himmelsrichtung unbekannt (nur das Ziel): " + ", ".join(
                f"„{k}“ {n}" for k, n in self.himmel_unbekannt.most_common()))
        return z


# ---------------------------------------------------------------- Abruf


def hole(q: dict, pfade: Pfade) -> list[str]:
    """Die Jahresarchive, die Kartenseiten und die Tabellen der Jahre in `jahre` – nur, was fehlt
    (ein Jahr ändert sich nicht mehr, wenn die BASt es veröffentlicht hat). Eine Tabelle, die sich
    nicht holen lässt, hält den Abruf nicht auf (Zeile „FEHLER“, der nächste Lauf versucht es
    wieder): Ohne sie fehlen nur die Namen der Richtungen – scheiterte der ganze Abruf, gälte der
    Stand davor, auch ohne die Tabellen der anderen Jahre."""
    from zaehlkarte import abruf

    ordner = pfade.roh / q["code"]
    ordner.mkdir(parents=True, exist_ok=True)
    log = []
    for jahr in q["jahre"]:
        ziele = {f"karte_{jahr}.html": q["karte"].format(jahr=jahr)}
        if q.get("tabelle"):
            ziele[f"tabelle_{jahr}.csv"] = q["tabelle"].format(jahr=jahr)
        for art in "AB":
            ziele[f"{jahr}_{art}_S.zip"] = q["archiv"].format(jahr=jahr, art=art)
        for name, url in ziele.items():
            if not (ordner / name).exists():
                try:
                    abruf.lade(url, ordner / name)
                except Exception as e:  # noqa: BLE001 – nur die Tabelle darf fehlen
                    if not name.startswith("tabelle_"):
                        raise
                    log.append(f"FEHLER {q['code']}: {name} nicht geholt ({e!r}) – die "
                               "Fahrtrichtung kommt aus den Tabellen der anderen Jahre, sonst "
                               "„Fahrtrichtung 1/2“")
                    continue
                log.append(f"{q['code']}: {name} ({(ordner / name).stat().st_size / 1e6:.1f} MB)")
            if name.endswith(".zip"):  # die Liste der Zählstellen gleich mit (landet im Cache)
                stellen_im_archiv(ordner / name)
    return log or [f"{q['code']}: alles schon da"]


# ---------------------------------------------------------------- Lesen


def nummer(nr: str | int) -> str:
    """Nummer der Zählstelle mit vier Ziffern („101“ und „0101“ -> „0101“, Saarland)."""
    return f"{int(nr):04d}"


def lies_karte(text: str) -> dict[str, tuple[float, float, str, str]]:
    """Marker der Kartenseite: Nummer -> (Ostwert, Nordwert, Straße, Name)."""
    aus = {}
    for m in MARKER.finditer(text):
        x, y, strasse, name, nr = m.groups()
        aus[nummer(nr)] = (float(x), float(y), " ".join(strasse.split()),
                           " ".join(html.unescape(name).split()))
    return aus


def lies_tabelle(daten: bytes) -> dict[str, list[Angabe]]:
    """Tabelle der Jahresauswertung (CSV-Export) -> Nummer -> Angaben (je Zeile eine, meist eine
    Zeile je Zählstelle). UTF-8 (auch mit BOM), sonst Windows-1252 bzw. ISO-8859-1 (so liest MATSim
    die Tabelle). Leerraum zusammengezogen; ein Feld ohne Buchstaben und Ziffern („-“) gilt als
    leer. Fehlt eine der Spalten, ValueError – dann bleibt es bei „Fahrtrichtung 1/2“."""
    for kodierung in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = daten.decode(kodierung)
            break
        except UnicodeDecodeError:
            continue
    zeilen = csv.reader(io.StringIO(text, newline=""), delimiter=";")
    ix: dict[str, int] = {}
    for i, k in enumerate(next(zeilen, [])):
        ix.setdefault(k.strip(), i)
    if fehlt := [s for s in TABELLE_SPALTEN if s not in ix]:
        raise ValueError(f"Spalten fehlen: {', '.join(fehlt)}")

    def feld(z: list[str], spalte: str) -> str:
        w = " ".join(z[ix[spalte]].split()) if ix[spalte] < len(z) else ""
        return w if re.search(r"\w", w) else ""

    aus: dict[str, list[Angabe]] = {}
    for z in zeilen:
        nr = feld(z, "DZ_Nr")
        if not nr.isdigit():
            continue
        aus.setdefault(nummer(nr), []).append(tuple(
            (feld(z, f"Fernziel_Ri{r}"), feld(z, f"Nahziel_Ri{r}"), feld(z, f"Hi_Ri{r}").upper())
            for r in (1, 2)))
    return aus


def richtungen(angaben: list[tuple[int, Angabe]]) -> tuple[list[tuple[str, str]] | None, str]:
    """Die Zeilen einer Zählstelle aus den Tabellen (Jahr, Angabe; jüngste zuerst) -> (je Richtung
    Ziel und Himmelsrichtung, Widerspruch). Die Himmelsrichtung einer Richtung gilt, wenn alle
    Zeilen, die eine nennen, dieselbe nennen und die andere Richtung eine andere; das Ziel kommt aus
    der jüngsten Zeile, die eines nennt (Fernziel, sonst Nahziel). Widersprechen sich die Zeilen,
    ist offen, welche Werte wohin fahren: None und der Widerspruch („Ri1: N,S / Ri2: S“)."""
    himmel = [{a[r][2] for _, a in angaben if a[r][2]} for r in (0, 1)]
    if len(himmel[0]) > 1 or len(himmel[1]) > 1 or himmel[0] & himmel[1]:
        return None, " / ".join(f"Ri{r + 1}: {','.join(sorted(h)) or '–'}"
                                for r, h in enumerate(himmel))
    return [(next((a[r][0] or a[r][1] for _, a in angaben if a[r][0] or a[r][1]), ""),
             next(iter(himmel[r]), "")) for r in (0, 1)], ""


def richtung_text(ziel: str, himmel: str) -> str | None:
    """„Richtung Lübeck (Norden)“ wie bei Berlin und Baden-Württemberg; ohne Ziel „Richtung
    Norden“, ohne (bekannte) Himmelsrichtung „Richtung Lübeck“, ohne beides None. `himmel`: das
    Kürzel der Tabelle."""
    wort = HIMMEL.get(himmel, "")
    if ziel:
        return f"Richtung {ziel}" + (f" ({wort})" if wort else "")
    return f"Richtung {wort}" if wort else None


def strassenname(strasse: str) -> str:
    """„A5“ -> „A 5“, „B104“ -> „B 104“, „B 3a“ -> „B 3a“."""
    m = re.fullmatch(r"\s*([AB])\s*0*(\d+)\s*([a-zA-Z]?)\s*", strasse)
    return f"{m.group(1)} {m.group(2)}{m.group(3).lower()}" if m else strasse


def _lese_teile(pfad: Path, spalten: list[str]):
    """Die Textdatei im ZIP in Teilen als DataFrame (nur `spalten`, Kennzeichen als Text)."""
    import pandas as pd

    texte = {s for s in spalten if s.startswith("K_") or s in ("Land", "Strklas", "Strnum")}
    with zipfile.ZipFile(pfad) as z:
        innen = [i for i in z.infolist() if not i.is_dir()]
        if len(innen) != 1:
            raise ValueError(f"{pfad.name}: {len(innen)} Dateien statt einer")
        with z.open(innen[0]) as f:
            yield from pd.read_csv(f, sep=";", usecols=spalten, skipinitialspace=True,
                                   dtype={s: str if s in texte else np.int64 for s in spalten},
                                   na_filter=False, chunksize=ZEILEN_JE_TEIL,
                                   encoding="latin-1")


def stellen_im_archiv(pfad: Path) -> dict[str, dict]:
    """Nummer -> Land, Klasse, Straßennummer und Zeilen – aus der Seitendatei, sonst einmal aus dem
    Archiv gelesen und dort abgelegt."""
    neben = pfad.with_name(pfad.name + ".stellen.json")
    groesse = pfad.stat().st_size
    if neben.exists():
        d = json.loads(neben.read_text("utf-8"))
        if d.get("groesse") == groesse and d.get("version") == SEITENDATEI:
            return d["stellen"]
    stellen: dict[str, dict] = {}
    for teil in _lese_teile(pfad, ["Zst", "Land", "Strklas", "Strnum"]):
        for (zst, land, klasse, strnum), n in teil.value_counts(sort=False).items():
            s = stellen.setdefault(nummer(zst), {"land": land.strip(), "klasse": klasse.strip(),
                                                 "nummer": strnum.strip(), "zeilen": 0})
            s["zeilen"] += int(n)
    neben.write_text(json.dumps({"version": SEITENDATEI, "groesse": groesse, "stellen": stellen}),
                     encoding="utf-8")
    return stellen


def lese(q: dict, pfade: Pfade, bericht: Bericht) -> Messreihe:
    from zaehlkarte.projektion import aus_epsg

    ordner = pfade.roh / q["code"]
    archive = sorted(p for p in ordner.glob("*_S.zip") if ARCHIV.match(p.name)
                     and int(ARCHIV.match(p.name).group(1)) in q["jahre"])
    if not archive:
        raise ValueError(f"{q['code']}: keine Jahresarchive in {ordner} – erst "
                         "`zaehlkarte dauer fetch`")
    bericht.archive = [p.stem.removesuffix("_S") for p in archive]

    # Lage: jüngste Kartenseite zuerst
    lage: dict[str, tuple[float, float, str, str]] = {}
    lage_jahr: dict[str, int] = {}
    for jahr in sorted(q["jahre"], reverse=True):
        pfad = ordner / f"karte_{jahr}.html"
        if not pfad.exists():
            continue
        for nr, wert in lies_karte(pfad.read_text("utf-8", "replace")).items():
            if nr not in lage:
                lage[nr], lage_jahr[nr] = wert, jahr

    # Fahrtrichtung: die Zeilen der Tabellen je Zählstelle, jüngste zuerst
    angaben: dict[str, list[tuple[int, Angabe]]] = {}
    for jahr in sorted(q["jahre"], reverse=True):
        pfad = ordner / f"tabelle_{jahr}.csv"
        if not pfad.exists():
            continue
        try:
            tabelle = lies_tabelle(pfad.read_bytes())
        except ValueError as e:
            bericht.tabellen_fehler.append(f"{jahr}: {e}")
            continue
        bericht.tabellen[jahr] = len(tabelle)
        for nr, zeilen in tabelle.items():
            angaben.setdefault(nr, []).extend((jahr, a) for a in zeilen)

    # Zählstellen: jüngstes Archiv gibt Land, Klasse und Straße
    meta: dict[str, dict] = {}
    for pfad in archive:
        for nr, s in stellen_im_archiv(pfad).items():
            meta[nr] = s
            bericht.stundenzeilen += s["zeilen"]
    bericht.zaehlstellen = len(meta)
    ohne = {nummer(k.split("-")[0]) for k in q.get("ohne_kennungen", ())
            if k.split("-")[0].isdigit()}
    if q.get("ohne_doppelte"):
        mit = ", ".join(q["ohne_doppelte"])
        bericht.abgleich = (f"abgeglichen mit {mit}: {len(ohne)} Nummern" if "ohne_kennungen" in q
                            else f"NICHT abgeglichen mit {mit} (nicht gelesen)")
    utm = aus_epsg(25832)
    stellen: list[Dauerstelle] = []
    index = np.full(2 * 100_000, -1, dtype=np.int64)  # Nummer * 2 + Richtung - 1 -> Stelle
    for nr in sorted(meta, key=int):
        s = meta[nr]
        if nr in ohne:
            bericht.doppelt.append(nr)
            continue
        if nr not in lage:
            bericht.ohne_lage.append(nr)
            continue
        land = LAND.get(s["land"].zfill(2))
        if land is None:
            bericht.unbekannt.append(f"{nr} ({s['land']})")
            continue
        x, y, strasse, name = lage[nr]
        lon, lat = (float(v[0]) for v in utm.zurueck(np.array([x]), np.array([y])))
        bericht.lage_jahre[lage_jahr[nr]] += 1
        titel = " ".join(t for t in (strassenname(strasse), name) if t)
        ziele, widerspruch = richtungen(angaben.get(nr, []))
        if widerspruch:
            bericht.richtung_offen.append(f"{nr} ({widerspruch})")
        ziele = ziele or [("", ""), ("", "")]
        texte = [richtung_text(ziel, himmel) for ziel, himmel in ziele]
        if texte == [None, None]:
            if not widerspruch:
                bericht.ohne_richtung.append(nr)
        else:
            bericht.richtung_jahre[angaben[nr][0][0]] += 1
        for ziel, himmel in ziele:
            wort = HIMMEL.get(himmel)
            if himmel and not wort:
                bericht.himmel_unbekannt[himmel] += 1
            bericht.richtung_art["Ziel und Himmelsrichtung" if ziel and wort else "nur Ziel"
                                 if ziel else "nur Himmelsrichtung" if wort
                                 else "„Fahrtrichtung 1/2“"] += 1
        for r in (1, 2):
            index[int(nr) * 2 + r - 1] = len(stellen)
            stellen.append(Dauerstelle(
                quelle=q["code"], kennung=f"{nr}-{r}", name=titel or nr, abschnitt=None,
                richtung=texte[r - 1] or f"Fahrtrichtung {r}", lon=round(lon, 6),
                lat=round(lat, 6), land=land))
    bericht.richtungen = len(stellen)
    if not stellen:
        raise ValueError(f"{q['code']}: keine Zählstelle mit Lage")
    jahre = [int(ARCHIV.match(p.name).group(1)) for p in archive]
    reihe = Messreihe.leer(q["code"], date(min(jahre), 1, 1), date(max(jahre), 12, 31), stellen,
                           ("kfz", "lkw", "sv"))
    for pfad in archive:
        for teil in _lese_teile(pfad, SPALTEN):
            setze_teil(reihe, teil, index, bericht)
    kuerze(reihe)
    reihe.verfahren = [(reihe.von, reihe.tag(reihe.tage - 1),
                        "Stundenwerte je Fahrtrichtung, nur Stunden mit Prüfkennzeichen „-“ oder "
                        "„u“")]
    return reihe


def setze_teil(reihe: Messreihe, teil, index: np.ndarray, bericht: Bericht) -> None:
    """Ein Teil der Zeilen in die Reihe: je Richtung Kfz, dazu der Schwerverkehr aus den
    Fahrzeugarten (sv) oder – bei Geräten ohne Arten – die Spalte Lkw (lkw)."""
    tage, wo = np.unique(teil["Datum"].to_numpy(), return_inverse=True)
    tag = np.array([f"20{d // 10000:02d}-{d // 100 % 100:02d}-{d % 100:02d}" for d in tage],
                   dtype="datetime64[D]")[wo]
    stunde = teil["Stunde"].to_numpy() - 1  # Ende -> Beginn der Stunde
    zst = teil["Zst"].to_numpy()

    def gezaehlt(spalte: str, r: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """-> (gezählt, Wert, erfasst): „x“ = die Art erfasst das Gerät nicht."""
        k = teil[f"K_{spalte}_R{r}"].str.strip().to_numpy()
        w = teil[f"{spalte}_R{r}"].to_numpy()
        return np.isin(k, GUT) & (w >= 0), w, k != "x"

    for r in (1, 2):
        stelle = index[np.clip(zst * 2 + r - 1, 0, len(index) - 1)]
        da = (stelle >= 0) & (zst >= 0) & (stunde >= 0) & (stunde <= 23)
        if not da.any():
            continue
        for spalte in ("KFZ", "Lkw"):
            k = teil[f"K_{spalte}_R{r}"].str.strip().to_numpy()[da]
            for wert, n in zip(*np.unique(k, return_counts=True), strict=True):
                bericht.kennungen[(spalte, str(wert))] += int(n)
        gut, w, _ = gezaehlt("KFZ", r)
        _setze(reihe, "kfz", stelle[da], tag[da], stunde[da], np.where(gut, w, LEER)[da], bericht)
        # Arten erfasst (nicht „x“): Schwerverkehr = LoA + Lzg + Bus, nur wenn alle drei gezählt
        mit_arten = np.ones(len(teil), dtype=bool)
        alle_gut = np.ones(len(teil), dtype=bool)
        summe = np.zeros(len(teil), dtype=np.int64)
        for art in ARTEN_SV:
            g, w, erfasst = gezaehlt(art, r)
            mit_arten &= erfasst
            alle_gut &= g
            summe += np.maximum(w, 0)
        m = da & mit_arten
        if m.any():
            _setze(reihe, "sv", stelle[m], tag[m], stunde[m], np.where(alle_gut, summe, LEER)[m],
                   bericht)
        m = da & ~mit_arten  # zwei Klassen: die Lkw-ähnlichen wie geliefert
        if m.any():
            gut, w, _ = gezaehlt("Lkw", r)
            _setze(reihe, "lkw", stelle[m], tag[m], stunde[m], np.where(gut, w, LEER)[m],
                   bericht)


def _setze(reihe: Messreihe, gruppe: str, stelle: np.ndarray, tag: np.ndarray,
           stunde: np.ndarray, werte: np.ndarray, bericht: Bericht) -> None:
    """setze_lokal je Block von Stellen (die Zellen reichen nur über die Stellen eines Blocks)."""
    block = stelle // BLOCK
    for b in np.unique(block):
        m = block == b
        gesetzt, sommer = setze_lokal(reihe, gruppe, stelle[m], tag[m], stunde[m], werte[m],
                                      anzahl=1, rueck="einfach")
        bericht.stunden[gruppe] += gesetzt
        bericht.sommerzeit += sommer
