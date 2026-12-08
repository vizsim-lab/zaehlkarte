"""BASt-Stundenwerte (Dauerzählstellen an Autobahnen und Bundesstraßen) mit synthetischen Dateien
im Format der Jahresarchive: Prüfkennzeichen, Schwerverkehr aus den Fahrzeugarten, zwei Klassen,
Zeitumstellung, Lage aus der Kartenseite, keine Zählstelle doppelt."""

from __future__ import annotations

import zipfile
from datetime import date

import numpy as np
import pytest

from zaehlkarte.config import Pfade
from zaehlkarte.dauer import bast_stunden as bast
from zaehlkarte.dauer.modell import tagessummen

KOPF = ("TKNR;Zst;Land;Strklas;Strnum;Datum;Wotag;Fahrtzw;Stunde;KFZ_R1;K_KFZ_R1;KFZ_R2;K_KFZ_R2;"
        "Lkw_R1;K_Lkw_R1;Lkw_R2;K_Lkw_R2;" + ";".join(
            f"{a}_R{r};K_{a}_R{r}" for r in (1, 2)
            for a in ("PLZ", "Pkw", "Lfw", "Mot", "PmA", "Bus", "LoA", "Lzg", "Sat", "Son")))
ARTEN = ("PLZ", "Pkw", "Lfw", "Mot", "PmA", "Bus", "LoA", "Lzg", "Sat", "Son")


def zeile(zst, land, klasse, nummer, datum, stunde, kfz, lkw, arten=None, k="-", k_bus="-"):
    """Eine Zeile beider Richtungen mit denselben Werten; `arten`: dict Art -> Wert, None = zwei
    Klassen (alle Arten -1 mit „x“)."""
    felder = ["7016", f"{zst:4d}", land, klasse, f"{nummer:4d}", datum, " 3", "w", f"{stunde:02d}"]
    felder += [f"{kfz:5d}", k, f"{kfz:5d}", k, f"{lkw:5d}", k, f"{lkw:5d}", k]
    for _ in (1, 2):
        for a in ARTEN:
            if arten is None:
                felder += ["   -1", "x"]
            else:
                felder += [f"{arten.get(a, 0):5d}", k_bus if a == "Bus" else k]
    return ";".join(felder)


@pytest.fixture
def pfade(tmp_path):
    p = Pfade(pipeline=tmp_path, repo=tmp_path)
    ordner = p.roh / "bast_kfz"
    ordner.mkdir(parents=True)
    zeilen = [KOPF]
    for tag in ("250329", "250330", "250331", "251026"):
        for h in range(1, 25):
            # 8001: 8+1 (Schwerverkehr = LoA + Lzg + Bus = 10 + 20 + 3); 1706: zwei Klassen
            k = "z" if (tag in ("250330", "251026") and h == 3) else "-"
            k = "s" if (tag == "250331" and h == 8) else k
            zeilen.append(zeile(8001, "08", "A", 5, tag, h, 100, 40,
                                {"LoA": 10, "Lzg": 20, "Bus": 3, "Sat": 15, "PmA": 7}, k=k))
            zeilen.append(zeile(1706, "13", "B", 104, tag, h, 50, 9, None, k=k))
            zeilen.append(zeile(8002, "08", "A", 8, tag, h, 70, 5, {"LoA": 1}, k=k))
            zeilen.append(zeile(101, "10", "A", 6, tag, h, 30, 2, None, k=k))  # Saarland: 0101
    with zipfile.ZipFile(ordner / "2025_A_S.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("2025_A_S.txt", "\r\n".join(zeilen) + "\r\n")
    (ordner / "karte_2025.html").write_text(
        'addBKGPoempel(results, "461000.0,5428000.0,red,A5: Oberreut (8001),<div>x</div>");\n'
        'addBKGPoempel(results, "717067.0,5963120.0,blue,B104: Klueß (1706),<div>x</div>");\n'
        'addBKGPoempel(results, "500000.0,5400000.0,red,A8: Doppelt (8002),<div>x</div>");\n'
        'addBKGPoempel(results, "360274.0,5454882.0,red,A6: Bischmisheim (0101),<div>x</div>");\n',
        encoding="utf-8")
    return p


Q = {"code": "bast_kfz", "jahre": [2025], "ohne_doppelte": ["bw_land_kfz"]}


def test_lese_gruppen_kennzeichen_und_zeitumstellung(pfade):
    bericht = bast.Bericht()
    r = bast.lese({**Q, "ohne_kennungen": {"8002-1", "8002-2"}}, pfade, bericht)
    assert [s.kennung for s in r.stellen] == ["0101-1", "0101-2", "1706-1", "1706-2", "8001-1",
                                               "8001-2"]
    assert [s.land for s in r.stellen] == ["SL", "SL", "MV", "MV", "BW", "BW"]
    assert r.stellen[4].name == "A 5 Oberreut" and r.stellen[2].name == "B 104 Klueß"
    assert r.stellen[4].richtung == "Fahrtrichtung 1"
    # UTM 32 -> Länge/Breite (Karlsruhe bzw. Mecklenburg)
    assert abs(r.stellen[4].lon - 8.46) < 0.01 and abs(r.stellen[4].lat - 49.0) < 0.01
    assert abs(r.stellen[2].lon - 12.29) < 0.01 and abs(r.stellen[2].lat - 53.77) < 0.01  # Klueß
    assert bericht.doppelt == ["8002"] and "abgeglichen mit bw_land_kfz" in bericht.abgleich
    i = {t: r.index(date.fromisoformat(t)) for t in ("2025-03-29", "2025-03-30", "2025-03-31",
                                                       "2025-10-26")}
    kfz, _ = tagessummen(r, "kfz")
    sv, _ = tagessummen(r, "sv")
    lkw, _ = tagessummen(r, "lkw")
    # normaler Tag: 24 Stunden
    assert kfz[4, i["2025-03-29"]] == 2400 and kfz[2, i["2025-03-29"]] == 1200
    # Schwerverkehr aus den Arten (LoA + Lzg + Bus), nicht die Spalte Lkw (40)
    assert sv[4, i["2025-03-29"]] == 33 * 24 and lkw[4, i["2025-03-29"]] < 0
    # zwei Klassen: die Spalte Lkw als Lkw-ähnliche, kein Schwerverkehr
    assert lkw[2, i["2025-03-29"]] == 9 * 24 and sv[2, i["2025-03-29"]] < 0
    # Sommerzeit: 2–3 Uhr gibt es nicht (Zeile mit „z“ verworfen) -> 23 Stunden, vollständig
    assert kfz[4, i["2025-03-30"]] == 2300
    # Schätzwert („s“) um 7–8 Uhr -> der Tag ist nicht vollständig
    assert kfz[4, i["2025-03-31"]] < 0 and r.werte["kfz"][4, i["2025-03-31"], 7] < 0
    # Herbst: 2–3 Uhr nur einmal, mit „z“ -> nicht gezählt
    assert kfz[4, i["2025-10-26"]] < 0
    # die Zeile 2–3 Uhr am Tag der Sommerzeit verwirft setze_lokal (die Stunde gibt es nicht)
    assert bericht.kennungen[("KFZ", "z")] > 0 and bericht.sommerzeit > 0
    assert any("Prüfkennzeichen" in z for z in bericht.zeilen())


def test_ohne_abgleich_steht_im_bericht(pfade):
    bericht = bast.Bericht()
    r = bast.lese(Q, pfade, bericht)
    assert len(r.stellen) == 8
    assert bericht.abgleich.startswith("NICHT abgeglichen")


def test_liste_der_zaehlstellen_wird_einmal_gelesen(pfade):
    archiv = pfade.roh / "bast_kfz" / "2025_A_S.zip"
    stellen = bast.stellen_im_archiv(archiv)
    assert stellen["8001"] == {"land": "08", "klasse": "A", "nummer": "5", "zeilen": 96}
    assert stellen["0101"]["land"] == "10"
    assert (archiv.parent / "2025_A_S.zip.stellen.json").exists()
    assert bast.stellen_im_archiv(archiv) == stellen


def test_strassenname_und_karte():
    assert bast.strassenname("A5") == "A 5" and bast.strassenname("B104") == "B 104"
    assert bast.strassenname("B 3a") == "B 3a"
    k = bast.lies_karte(
        'addBKGPoempel(results, "1.0,2.0,blue,B3: Am &quot;Bach&quot; (1234),<div>")')
    assert k == {"1234": (1.0, 2.0, "B3", 'Am "Bach"')}
    assert np.isfinite(k["1234"][0])


def test_site_ohne_quelle(monkeypatch, tmp_path):
    """`zaehlkarte dauer site --ohne`: die Quellen fallen weg, der Bericht sagt es; unbekannte
    Codes sind ein Fehler."""
    from zaehlkarte.dauer import bau

    gelesen_mit = {}

    def baue(pfade, nur=None):
        gelesen_mit["nur"] = nur
        return [], {}, {}

    monkeypatch.setattr(bau, "baue", baue)
    monkeypatch.setattr(bau.gemeinden_, "lese", lambda pfade: (None, []))
    monkeypatch.setattr(bau.site_, "schreibe", lambda *a, **k: ([], []))
    monkeypatch.setattr(bau.site_, "statistik", lambda g: [])
    _, zeilen = bau.site(ohne=["hamburg_kfz", "hamburg_rad"])
    assert "hamburg_kfz" not in gelesen_mit["nur"] and "berlin_viz" in gelesen_mit["nur"]
    assert zeilen[0] == "WEGGELASSEN (von Hand): hamburg_kfz, hamburg_rad"
    with pytest.raises(ValueError, match="unbekannte"):
        bau.site(ohne=["gibt_es_nicht"])
    bau.site()
    assert gelesen_mit["nur"] is None
