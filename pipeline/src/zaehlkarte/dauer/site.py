"""Kartendaten der Dauerzählstellen schreiben: public/data/dauer/ (gitignored, gebaut vom
Workflow „Dauerzählstellen bauen“ und mit der Seite ausgeliefert).

Vertrag mit dem Frontend (js/data/dauer.js, tests/web/vertrag.spec.js) – wer ihn ändert, zieht
beide im selben Schritt mit:
- dauer/index.json: Stellen spaltenweise (`stellen.felder`; `g` = Bitmaske der Gruppen in der
  Reihenfolge von `gruppen`), Quellen mit Lizenzen (eine Quelle ohne Lizenz mit
  `lizenzen[].ohne_lizenz` = {herausgegeben, geprueft}: in der Karte „ohne Lizenz“, nicht im
  CSV-Export), ihren Gruppen, dem Zeitraum je Gruppe
  (`zeitraeume`: erster und letzter vollständig gezählter Tag) und ihrem eigenen Standardtag,
  Zeitraum (`von`, `bis`), Kalender je Land (ein Zeichen je Tag ab `von`: s Schultag, f Ferien,
  h Feiertag, w Wochenende, u unbekannt), die Namen der übrigen Dateien (`dateien`) und
  `juengster`: je Gruppe und Stelle (Reihenfolge der Stellen) [Datum, Tagessumme] des jüngsten
  vollständig gezählten Schultags im Land der Stelle, sonst null – damit die Karte alle Quellen
  zugleich zeigen kann, auch wenn ihre Zeiträume sich nicht überschneiden.
- Land je Stelle (Vertrag 6): `land` in `stellen.felder` – das Land, dessen Kalender (Schultag,
  Ferien, Feiertag) für die Stelle gilt. Eine Quelle des Bundes (`ebene: bund`, BASt) hat Stellen
  in allen Ländern und selbst kein `land` (null in `quellen`); `kalender` enthält jedes Land,
  das eine Stelle oder eine Quelle nennt.
- Gemeinde je Stelle (Vertrag 5): `ags` in `stellen.felder` = amtlicher Gemeindeschlüssel der
  Gemeinde, in der die Stelle liegt (VG250 des BKG, `zaehlkarte.gemeinden`), null ohne Gemeinde
  oder ohne Grenzen beim Bau; `gemeinden` = Angaben zu den Grenzen für „Quellen & Lizenzen“ (wie
  ein Eintrag in `lizenzen`, dazu `quellenvermerk` und `stand`), null ohne Grenzen.
- Tageswerte der Quelle (Quellen, die für eine Stelle nur Tageswerte liefern, `modell.py`):
  `tageswerte_bis` je Gruppe und Stelle (Reihenfolge der Stellen) der letzte Tag, dessen Wert der
  Tageswert der Quelle ist, sonst null – nur Gruppen, in denen es solche Tage gibt. Sie liegen
  immer vor der ersten gezählten Stunde der Stelle: Ein Wert bis zu diesem Tag ist der Tageswert
  der Quelle (Vollständigkeit nicht prüfbar), ein späterer die Summe aller Stunden. Je Quelle
  `tageswerte`: erster und letzter Tag mit Tageswerten je Gruppe.
- `version` (VERSION) zählt den Vertrag; wer ihn ändert, erhöht sie und DAUER_VERSION in
  js/data/dauer.js. Ein älteres Release-Asset überspringt der Vertragstest dann im PR, auf main
  hält er die Auslieferung an, bis „Dauerzählstellen bauen“ das Asset neu gebaut hat.
- dauer/tage/JJJJ_GRUPPE.json (Vertrag 6: je Jahr und Gruppe eine Datei, `dateien.tage` mit
  `{jahr}` und `{gruppe}`; welche es gibt, sagt `tage_gruppen` je Jahr): die Tagessummen aller
  Stellen eines Jahres für eine Gruppe (`werte`), in der Reihenfolge der Stellen; null = an dem
  Tag nicht vollständig gezählt (nie 0), null statt Liste = im Jahr kein vollständiger Tag. Das
  braucht die Karte für den gewählten Tag – getrennt nach Gruppe, damit sie nur die Gruppen des
  gezeigten Themas lädt (Kfz bzw. Lkw und Schwerverkehr …); der CSV-Export holt alle.
- dauer/NN.json: je Stelle die ganze Reihe der Tagessummen ab `von`, die gezählten Stunden je
  Gruppe und Tag (`n`), Tage mit doppelter Stunde 2–3 Uhr (`doppelt`, Rückstellung der Uhr) und
  die Stundenwerte der jüngsten 12 Monate der Quelle ab `stunden_von` – geladen erst beim Klick;
  `tageswerte_bis` je Gruppe wie im Index (nur Gruppen mit Tageswerten der Quelle).
"""

from __future__ import annotations

import calendar
import json
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from zaehlkarte.config import Pfade
from zaehlkarte.dauer.modell import GRUPPEN, Messreihe, aus_tageswerten, tagessummen
from zaehlkarte.gemeinden import Gemeinden
from zaehlkarte.kalender import ferienkalender, tagtyp
from zaehlkarte.lizenz import ohne_lizenz

VERSION = 6  # 2: `juengster`; 3: `lizenzen[].ohne_lizenz`; 4: Tageswerte der Quelle;
# 5: Gemeinde je Stelle (`ags`, `gemeinden`) – alle November 2026; 6: Land je Stelle (`land`,
# Quellen des Bundes ohne eigenes Land), Dezember 2026
CHUNK_BYTES = 900_000
STUNDEN_TAGE = 365  # Stundenwerte: die jüngsten 12 Monate je Quelle
STELLEN_FELDER = ["id", "quelle", "name", "abschnitt", "richtung", "lon", "lat", "von", "bis", "g",
                  "land", "ags", "chunk"]
GRUPPEN_NAMEN = {"kfz": "Kfz", "lkw": "Lkw (Detektor)", "sv": "Schwerverkehr (Detektor)",
                 "rad": "Rad", "fuss": "Fuß"}
TAG = {"schule": "s", "ferien": "f", "feiertag": "h", "wochenende": "w"}


def _liste(werte: np.ndarray) -> list[int | None]:
    return [None if v < 0 else int(v) for v in werte.tolist()]


def kalender(land: str, config: Path, von: date, tage: int) -> str:
    """Tagtyp je Tag ab `von` als Zeichen (s, f, h, w; u = unbekannt) – Ferien aus `config/`."""
    kal = ferienkalender(land, config)
    return "".join(TAG.get(tagtyp(von + timedelta(days=i), land, kal)[0] or "", "u")
                   for i in range(tage))


def _lizenzen(q: dict) -> list[dict]:
    return [{
        "code": q["code"],
        "titel": q.get("titel") or q["name"],
        "herausgeber": q.get("herausgeber") or q.get("traeger"),
        "lizenz": q.get("lizenz"),
        "lizenz_url": q.get("lizenz_url"),
        "herkunft_url": q.get("portal"),
        **ohne_lizenz(q),
    }]


def schreibe(gelesen: list[tuple[dict, Messreihe]], pfade: Pfade | None = None,
             erzeugt: date | None = None, gemeinden: Gemeinden | None = None,
             pruefe: Callable[[dict], None] | None = None) -> tuple[list[Path], list[str]]:
    """-> (geschriebene Dateien, Berichtszeilen). `gemeinden`: Grenzen für `ags` (None: leer).
    `pruefe(index)` vor dem Schreiben: Wirft sie, bleibt alles, wie es war (letzter_stand)."""
    pfade = pfade or Pfade()
    ziel = pfade.karte / "dauer"
    (ziel / "tage").mkdir(parents=True, exist_ok=True)
    bericht: list[str] = []
    von = min(r.von for _, r in gelesen)
    bis = max(r.tag(r.tage - 1) for _, r in gelesen)
    tage_gesamt = (bis - von).days + 1
    gruppen = [g for g in GRUPPEN if any(g in r.werte for _, r in gelesen)]

    # je Quelle: Tagessummen, Stellen mit mindestens einem vollständigen Tag
    stellen_werte, details, quellen_meta = [], [], []
    juengster: dict[str, list] = {g: [] for g in gruppen}
    tageswerte_bis: dict[str, list] = {g: [] for g in gruppen}
    jahreswerte: dict[int, dict[str, list]] = {
        j: {g: [] for g in gruppen} for j in range(von.year, bis.year + 1)}
    laender = sorted({st.land for _, r in gelesen for st in r.stellen}
                     | {q["land"] for q, _ in gelesen if q.get("land")})
    kal = {land: kalender(land, pfade.config, von, tage_gesamt) for land in laender}
    for q, r in gelesen:
        tagesweise = {g: tagessummen(r, g) for g in gruppen if g in r.werte}
        summen = {g: s for g, (s, _) in tagesweise.items()}
        aus_tw = {g: aus_tageswerten(r, g) for g in r.tageswerte}
        stunden_ab = max(0, r.tage - STUNDEN_TAGE)
        ab = (r.von - von).days
        # Schultage im Land jeder Stelle (eine Quelle des Bundes hat Stellen in allen Ländern)
        schultage = {land: np.array([c == "s" for c in kal[land][ab:ab + r.tage]], dtype=bool)
                     for land in {st.land for st in r.stellen}}
        anzahl, ohne = 0, 0
        for i, st in enumerate(r.stellen):
            schultag = schultage[st.land]
            voll = np.zeros(r.tage, dtype=bool)
            for s in summen.values():
                voll |= s[i] >= 0
            if not voll.any():
                ohne += 1
                continue
            a, b = int(np.argmax(voll)), int(r.tage - 1 - np.argmax(voll[::-1]))
            maske = sum(1 << k for k, g in enumerate(gruppen)
                        if g in summen and (summen[g][i] >= 0).any())
            stellen_werte.append([st.id, q["code"], st.name, st.abschnitt, st.richtung, st.lon,
                                  st.lat, r.tag(a).isoformat(), r.tag(b).isoformat(), maske,
                                  st.land])
            for g in gruppen:  # jüngster vollständig gezählter Schultag je Gruppe
                tage_s = (np.flatnonzero((summen[g][i] >= 0) & schultag) if g in summen
                          else np.array([], dtype=int))
                juengster[g].append([r.tag(int(tage_s[-1])).isoformat(),
                                     int(summen[g][i, tage_s[-1]])] if tage_s.size else None)
                tw_tage = np.flatnonzero(aus_tw[g][i]) if g in aus_tw else np.array([], dtype=int)
                tageswerte_bis[g].append(r.tag(int(tw_tage[-1])).isoformat() if tw_tage.size
                                         else None)
            stunden = {}
            for g, w in r.werte.items():
                feld = w[i, stunden_ab:]
                stunden[g] = [None if (zeile < 0).all() else _liste(zeile) for zeile in feld]
            details.append({
                "kennung": st.kennung,
                "fahrstreifen": st.fahrstreifen,
                "hinweise": st.hinweise,
                "von": r.tag(a).isoformat(),
                "tage": {g: _liste(s[i, a:b + 1]) for g, s in summen.items()},
                "n": {g: n[i, a:b + 1].tolist() for g, (_, n) in tagesweise.items()},
                "doppelt": [r.tag(int(t)).isoformat() for t in np.flatnonzero(r.doppelt[i])
                            if a <= t <= b],
                "stunden_von": r.tag(stunden_ab).isoformat(),
                "stunden": stunden,
                "tageswerte_bis": {g: tageswerte_bis[g][-1] for g in aus_tw
                                   if tageswerte_bis[g][-1]},
            })
            # Jahresdateien: Tage des Jahres im Bereich der Quelle
            for j in jahreswerte:
                t0 = max((date(j, 1, 1) - r.von).days, 0)
                t1 = min((date(j, 12, 31) - r.von).days, r.tage - 1)
                for g in gruppen:
                    if g not in summen or t1 < t0 or not (summen[g][i, t0:t1 + 1] >= 0).any():
                        jahreswerte[j][g].append(None)
                        continue
                    vorne = (r.von + timedelta(days=t0) - date(j, 1, 1)).days
                    hinten = (date(j, 12, 31) - (r.von + timedelta(days=t1))).days
                    jahreswerte[j][g].append([None] * vorne + _liste(summen[g][i, t0:t1 + 1])
                                             + [None] * hinten)
            anzahl += 1
        bericht.append(f"{q['code']}: {anzahl} Stellen mit vollständigen Tagen, {ohne} ohne")
        zeitraeume = {}
        for g, s in summen.items():
            tage_mit = np.flatnonzero((s >= 0).any(axis=0))
            if tage_mit.size:
                zeitraeume[g] = [r.tag(int(tage_mit[0])).isoformat(),
                                 r.tag(int(tage_mit[-1])).isoformat()]
        tageswerte = {}
        for g, m in aus_tw.items():
            tage_mit = np.flatnonzero(m.any(axis=0))
            if tage_mit.size:
                tageswerte[g] = [r.tag(int(tage_mit[0])).isoformat(),
                                 r.tag(int(tage_mit[-1])).isoformat()]
        quellen_meta.append({
            "code": q["code"], "name": q["name"], "land": q.get("land"),
            "traeger": q.get("traeger"),
            "art": q.get("art"), "weg": q.get("weg"), "portal": q.get("portal"),
            "archiv": q.get("archiv_seite") or q.get("archiv"),
            "quellenvermerk": q.get("quellenvermerk"), "lizenzen": _lizenzen(q),
            "hinweise": [" ".join(h.split()) for h in q.get("hinweise", [])],
            "stellen": anzahl, "von": r.von.isoformat(), "bis": r.tag(r.tage - 1).isoformat(),
            "gruppen": [g for g in gruppen if g in r.werte],
            "zeitraeume": zeitraeume,
            "tageswerte": tageswerte,
            "standardtag": standardtag([(q, r)], kal, von).isoformat(),
            "stunden_von": r.tag(stunden_ab).isoformat(),
            "verfahren": [{"von": a.isoformat(), "bis": b.isoformat(), "text": t}
                          for a, b, t in r.verfahren],
        })

    # Gemeinde je Stelle (vor der Nummer der Detail-Datei, der letzten Spalte)
    bericht += _gemeinden(stellen_werte, gemeinden)

    # Chunks der Details: der Reihe nach, bis eine Datei etwa CHUNK_BYTES erreicht
    chunks: list[dict] = [{}]
    groesse = 0
    for zeile, d in zip(stellen_werte, details, strict=True):
        n = len(json.dumps(d, separators=(",", ":")))
        if groesse and groesse + n > CHUNK_BYTES:
            chunks.append({})
            groesse = 0
        chunks[-1][zeile[0]] = d
        groesse += n
        zeile.append(len(chunks) - 1)

    index = {
        "version": VERSION,
        "erzeugt": (erzeugt or date.today()).isoformat(),
        "gruppen": gruppen,
        "gruppen_namen": {g: GRUPPEN_NAMEN[g] for g in gruppen},
        "dateien": {"tage": "dauer/tage/{jahr}_{gruppe}.json", "details": "dauer/{n}.json"},
        "details_anzahl": len(chunks),
        "von": von.isoformat(),
        "bis": bis.isoformat(),
        "jahre": list(jahreswerte),
        "tage_gruppen": {str(j): [g for g, liste in werte.items()
                                  if any(x is not None for x in liste)]
                         for j, werte in jahreswerte.items()},
        "kalender": kal,
        "standardtag": standardtag(gelesen, kal, von).isoformat(),
        "quellen": quellen_meta,
        "stellen": {"felder": STELLEN_FELDER, "werte": stellen_werte},
        "juengster": juengster,
        "tageswerte_bis": {g: werte for g, werte in tageswerte_bis.items() if any(werte)},
        "gemeinden": gemeinden.meta if gemeinden else None,
    }
    if pruefe:
        pruefe(index)
    dateien: dict[Path, dict] = {ziel / "index.json": index}
    for j, werte in jahreswerte.items():
        tage_jahr = 366 if calendar.isleap(j) else 365
        for g in index["tage_gruppen"][str(j)]:
            dateien[ziel / "tage" / f"{j}_{g}.json"] = {"jahr": j, "tage": tage_jahr, "gruppe": g,
                                                         "werte": werte[g]}
    for n, inhalt in enumerate(chunks):
        dateien[ziel / f"{n}.json"] = {"stellen": inhalt}
    for alt in [*ziel.glob("*.json"), *(ziel / "tage").glob("*.json")]:
        if alt not in dateien:
            alt.unlink()
    for pfad, inhalt in dateien.items():
        pfad.write_text(json.dumps(inhalt, ensure_ascii=False, separators=(",", ":")) + "\n",
                        encoding="utf-8")
    groesse_mb = sum(p.stat().st_size for p in dateien) / 1e6
    bericht.append(f"{len(dateien)} Dateien, {groesse_mb:.1f} MB, {len(chunks)} Detail-Dateien")
    return list(dateien), bericht


def _gemeinden(stellen_werte: list[list], gemeinden: Gemeinden | None) -> list[str]:
    """`ags` an jede Zeile der Stellen hängen; Berichtszeilen (Stellen am Rand, ohne Gemeinde)."""
    if gemeinden is None:
        for zeile in stellen_werte:
            zeile.append(None)
        return ["Gemeinden: keine Grenzen – ags leer (zaehlkarte dauer fetch holt sie)"]
    ags, arten = gemeinden.zuordne([(z[5], z[6]) for z in stellen_werte])
    for zeile, a in zip(stellen_werte, ags, strict=True):
        zeile.append(a)
    rand = [f"{z[0]} ({gemeinden.name(a)})" for z, a, art in zip(stellen_werte, ags, arten,
                                                                 strict=True) if art == "rand"]
    ohne = [z[0] for z, art in zip(stellen_werte, arten, strict=True) if art == "ohne"]
    zeilen = [f"Gemeinden ({gemeinden.meta.get('stand', '?')}): "
              f"{len(ags) - len(rand) - len(ohne)} von {len(ags)} Stellen in einer Gemeinde, "
              f"{len(rand)} knapp außerhalb (der nächsten zugeordnet), {len(ohne)} ohne Gemeinde"]
    for titel, liste in (("knapp außerhalb", rand), ("ohne Gemeinde", ohne)):
        if liste:
            mehr = " …" if len(liste) > 30 else ""
            zeilen.append(f"  {titel}: " + ", ".join(liste[:30]) + mehr)
    return zeilen


def vollstaendig(r: Messreihe) -> np.ndarray:
    """bool [Stellen, Tage]: an dem Tag in mindestens einer Gruppe vollständig gezählt (oder mit
    einem Tageswert der Quelle)."""
    voll = np.zeros((len(r.stellen), r.tage), dtype=bool)
    for g in r.werte:
        voll |= tagessummen(r, g)[0] >= 0
    return voll


def standardtag(gelesen: list[tuple[dict, Messreihe]], kal: dict[str, str], von: date,
                anteil: float = 0.8) -> date:
    """Tag, den die Karte zuerst zeigt: der jüngste Schultag der letzten 12 Monate, an dem
    mindestens `anteil` so viele Stellen vollständig gezählt sind wie am besten Schultag dort
    (vollständig in mindestens einer Gruppe; mit einer Quelle: ihr eigener Standardtag)."""
    je_tag: dict[date, int] = {}
    for _, r in gelesen:
        voll = vollstaendig(r)
        laender = np.array([st.land for st in r.stellen])
        for land in np.unique(laender):  # Schultag im Land der Stelle
            n = voll[laender == land].sum(axis=0)
            k = kal.get(str(land), "")
            for t in np.flatnonzero(n):
                tag = r.tag(int(t))
                if k[(tag - von).days: (tag - von).days + 1] == "s":
                    je_tag[tag] = je_tag.get(tag, 0) + int(n[t])
    if not je_tag:
        return max(r.tag(r.tage - 1) for _, r in gelesen)
    letzter = max(je_tag)
    jahr = {t: n for t, n in je_tag.items() if (letzter - t).days < 365}
    grenze = anteil * max(jahr.values())
    return max(t for t, n in jahr.items() if n >= grenze)


def statistik(gelesen: list[tuple[dict, Messreihe]]) -> list[str]:
    """Kurzbericht: vollständige Tage je Jahr und Quelle, Quintile je Gruppe."""
    zeilen = []
    for q, r in gelesen:
        voll = vollstaendig(r)
        je_jahr: dict[int, int] = {}
        for t in range(r.tage):
            je_jahr[r.tag(t).year] = je_jahr.get(r.tag(t).year, 0) + int(voll[:, t].sum())
        teile = ", ".join(f"{j}: {n}" for j, n in sorted(je_jahr.items()))
        zeilen.append(f"{q['code']}: vollständige Tage je Jahr (Stellen × Tage) – {teile}")
        for g in r.tageswerte:
            n_tw = int(aus_tageswerten(r, g).sum())
            zeilen.append(f"{q['code']}: davon Tageswerte der Quelle ({g}): {n_tw}")
        for g in r.werte:
            werte = tagessummen(r, g)[0]
            werte = werte[werte >= 0]
            if werte.size:
                q4 = np.quantile(werte, [0.2, 0.4, 0.6, 0.8]).round(-1).astype(int).tolist()
                zeilen.append(f"{q['code']}: {g}-Tagessummen, Quintilgrenzen {q4}, "
                              f"Median {int(np.median(werte))}, Maximum {int(werte.max())}")
    return zeilen
