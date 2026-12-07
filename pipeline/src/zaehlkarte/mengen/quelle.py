"""Gemeinsames der Adapter: Felder der Quelle auf einen Abschnitt abbilden, Lage prüfen, Bericht.

Die Quelldatei nennt unter `felder`, welche Spalte der Quelle welches Feld ist (`kfz`, `sv`,
`svp`, `jahr`, `klasse`, `strasse`, `name`, `kennung`), unter `klassen` die Abbildung ihrer
Straßenklassen auf A/B/L/K/G und unter `klasse_standard` die Klasse, wenn keine erkennbar ist.
Fehlt `jahr`, gilt das `jahr` der Quelldatei für alle Abschnitte.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import numpy as np

from zaehlkarte.mengen.modell import (
    Abschnitt,
    anzahl,
    bereinige,
    kennung,
    klasse,
    menge,
    strasse,
    text,
    zahl,
)
from zaehlkarte.shapefile import FLAECHE, PUNKT, Form

# Deutschland mit Rand: was außerhalb liegt, ist falsch umgerechnet oder falsch geliefert
LAENGE, BREITE = (5.5, 15.6), (47.0, 55.2)


@dataclass
class Bericht:
    objekte: int = 0
    abschnitte: int = 0
    ohne_form: int = 0
    ohne_wert: int = 0
    ausserhalb: int = 0
    zaehler: Counter = field(default_factory=Counter)
    notizen: list[str] = field(default_factory=list)

    def zeilen(self, code: str) -> list[str]:
        z = [f"{code}: {self.abschnitte} Abschnitte bzw. Zählstellen aus {self.objekte} Objekten"
             + (f", davon {self.ohne_wert} ohne Kfz-Wert" if self.ohne_wert else "")]
        if self.ohne_form:
            z.append(f"{code}: {self.ohne_form} Objekte ohne Form – nicht in der Karte")
        if self.ausserhalb:
            z.append(f"{code}: {self.ausserhalb} Objekte außerhalb Deutschlands – nicht in der "
                     "Karte (Bezugssystem prüfen)")
        z += [f"{code}: {k} – {n}" for k, n in sorted(self.zaehler.items())]
        z += [f"{code}: {n}" for n in self.notizen]
        return z


def in_deutschland(form: Form) -> bool:
    alle = np.vstack(form.teile)
    mitte = np.median(alle, axis=0)
    return LAENGE[0] <= mitte[0] <= LAENGE[1] and BREITE[0] <= mitte[1] <= BREITE[1]


def abschnitt(props: dict, form: Form | None, q: dict, bericht: Bericht, *,
              felder: dict | None = None, extra: dict | None = None) -> Abschnitt | None:
    """Ein Abschnitt aus den Eigenschaften eines Objekts (Spalten laut `felder` der Quelldatei)
    und seiner Form in Länge/Breite; None ohne Form oder außerhalb Deutschlands. `extra`:
    Werte, die der Adapter selbst bestimmt hat (sie gehen den Spalten vor)."""
    bericht.objekte += 1
    if form is None or not form.teile or form.art == FLAECHE:
        bericht.ohne_form += 1
        return None
    if not in_deutschland(form):
        bericht.ausserhalb += 1
        return None
    f = felder if felder is not None else q.get("felder", {})
    werte = {k: props.get(spalte) for k, spalte in f.items()}
    werte.update(extra or {})
    roh_klasse = werte.get("klasse")
    if roh_klasse is None and werte.get("strasse") is not None:
        roh_klasse = werte["strasse"]
    a = Abschnitt(
        teile=form.teile, punkt=form.art == PUNKT,
        kfz=menge(werte.get("kfz")), sv=anzahl(werte.get("sv")), svp=zahl(werte.get("svp")),
        jahr=int(zahl(werte["jahr"])) if zahl(werte.get("jahr")) else q.get("jahr"),
        klasse=klasse(roh_klasse, q.get("klassen"), q.get("klasse_standard", "G")),
        strasse=strasse(werte.get("strasse")), name=text(werte.get("name")),
        kennung=kennung(werte.get("kennung")))
    if a.svp is not None and not 0 <= a.svp <= 100:
        a.svp = None
    if a.sv is not None:
        a.svp = None  # der Anteil nur, wo die Quelle keinen absoluten Wert nennt
    if a.kfz is None:
        bericht.ohne_wert += 1
    bericht.abschnitte += 1
    return bereinige(a)
