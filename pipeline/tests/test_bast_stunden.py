"""BASt-Stundenwerte (Dauerzählstellen an Autobahnen und Bundesstraßen) mit synthetischen Dateien
im Format der Jahresarchive: Prüfkennzeichen, Schwerverkehr aus den Fahrzeugarten, zwei Klassen,
Zeitumstellung, Lage aus der Kartenseite, Fahrtrichtung aus der Tabelle der Jahresauswertung,
keine Zählstelle doppelt."""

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


# Tabelle der Jahresauswertung (CSV-Export), gekürzt auf die Spalten am Anfang und die Lage – wie
# geliefert mit `;` am Zeilenende
TABELLE_KOPF = ("TK_Nr;DZ_Nr;DZ_Name;Land_Nr;Land_Code;Str_Kl;Str_Nr;Str_Zus;Erf_Art;"
                "Fernziel_Ri1;Nahziel_Ri1;Hi_Ri1;Fernziel_Ri2;Nahziel_Ri2;Hi_Ri2;Anz_Fs_Q;"
                "Koor_UTM32_E;Koor_UTM32_N;")


def tabelle(*zeilen: str, kodierung: str = "latin-1") -> bytes:
    return "\r\n".join([TABELLE_KOPF, *zeilen, ""]).encode(kodierung)


def test_tabelle_lesen():
    daten = [
        "2427;2218;AD HH-Südost (O);2;HH;A;1;;7;Lübeck;AS Hamburg-Südost;N;Hamburg;"
        "AD Dreieck Hamburg-Südost (A25);S;6;572.102;5.929.284;",
        "6507;0353;AS Eppelborn;10;SL;A;1;;7;Köln;AS Tholey; n ;Saarbrücken;AS  Eppelborn;S;4;"
        "353.633;5.475.577;",
        "2422;3302;Bockel;3;NI;A;1;;7;-;AS Bockel;N;;AS Stuckenborstel;;4;518.757;5.893.524;",
        ";;;;;;;;;;;;;;;;;;",
    ]
    t = bast.lies_tabelle(tabelle(*daten))
    assert t["2218"] == [(("Lübeck", "AS Hamburg-Südost", "N"),
                          ("Hamburg", "AD Dreieck Hamburg-Südost (A25)", "S"))]
    # Nummer mit vier Ziffern, Leerraum zusammengezogen, Kürzel groß
    assert t["0353"] == [(("Köln", "AS Tholey", "N"), ("Saarbrücken", "AS Eppelborn", "S"))]
    # „-“ ist kein Fernziel; leere Felder bleiben leer
    assert t["3302"] == [(("", "AS Bockel", "N"), ("", "AS Stuckenborstel", ""))]
    assert len(t) == 3
    # dasselbe als UTF-8 mit BOM
    assert bast.lies_tabelle(tabelle(*daten, kodierung="utf-8-sig")) == t
    with pytest.raises(ValueError, match="Hi_Ri2"):
        bast.lies_tabelle(TABELLE_KOPF.replace("Hi_Ri2", "Hi2").encode())


def test_text_der_richtung():
    assert bast.richtung_text("Lübeck", "N") == "Richtung Lübeck (Norden)"
    assert bast.richtung_text("AD Neukölln (A113)", "O") == "Richtung AD Neukölln (A113) (Osten)"
    assert bast.richtung_text("", "SW") == "Richtung Südwesten"
    assert bast.richtung_text("Köln", "X") == "Richtung Köln"  # unbekanntes Kürzel: nur das Ziel
    assert bast.richtung_text("", "") is None
    lb = (("Lübeck", "AS Hamburg-Südost", "N"), ("Hamburg", "AS Barsbüttel", "S"))
    # jüngste Zeile zuerst; das Ziel aus der jüngsten, die eines nennt, sonst das Nahziel
    assert bast.richtungen([(2025, lb), (2023, (("Luebeck", "", "N"), ("", "", "")))]) == (
        [("Lübeck", "N"), ("Hamburg", "S")], "")
    assert bast.richtungen([(2025, (("", "", "N"), ("", "AS Barsbüttel", "S"))),
                            (2023, (("Lübeck", "", ""), ("", "", "")))]) == (
        [("Lübeck", "N"), ("AS Barsbüttel", "S")], "")
    assert bast.richtungen([]) == ([("", ""), ("", "")], "")
    # die Jahre widersprechen sich (vertauscht) oder beide Richtungen fahren gleich: offen
    gedreht = (("Hamburg", "", "S"), ("Lübeck", "", "N"))
    assert bast.richtungen([(2025, lb), (2023, gedreht)]) == (None, "Ri1: N,S / Ri2: N,S")
    assert bast.richtungen([(2025, (("A", "", "N"), ("B", "", "N")))]) == (None, "Ri1: N / Ri2: N")


def test_fahrtrichtung_aus_den_tabellen(pfade):
    ordner = pfade.roh / "bast_kfz"
    (ordner / "tabelle_2025.csv").write_bytes(tabelle(
        "7016;8001;Oberreut;8;BW;A;5;;7;Basel;AS Karlsruhe-Süd;S;Frankfurt;AD Karlsruhe;N;4;;;",
        "2238;1706;Klueß;13;MV;B;104;;7;Neubrandenburg;Teterow;O;Schwerin;Güstrow;W;2;;;",
        "6707;0101;Bischmisheim;10;SL;A;6;;7;Mannheim;AS St. Ingbert-West;O;Saarbrücken;"
        "AS Fechingen;W;4;;;"))
    (ordner / "tabelle_2024.csv").write_bytes(tabelle(  # 0101 vertauscht: offen
        "7016;8001;Oberreut;8;BW;A;5;;7;Basel;;S;Frankfurt;;N;4;;;",
        "6707;0101;Bischmisheim;10;SL;A;6;;7;Saarbrücken;;W;Mannheim;;O;4;;;",
        kodierung="utf-8-sig"))
    bericht = bast.Bericht()
    r = bast.lese({**Q, "jahre": [2024, 2025], "ohne_kennungen": {"8002-1", "8002-2"}}, pfade,
                  bericht)
    richtung = {s.kennung: s.richtung for s in r.stellen}
    assert richtung == {"0101-1": "Fahrtrichtung 1", "0101-2": "Fahrtrichtung 2",
                        "1706-1": "Richtung Neubrandenburg (Osten)",
                        "1706-2": "Richtung Schwerin (Westen)",
                        "8001-1": "Richtung Basel (Süden)", "8001-2": "Richtung Frankfurt (Norden)"}
    assert bericht.tabellen == {2024: 2, 2025: 3}
    assert bericht.richtung_offen == ["0101 (Ri1: O,W / Ri2: O,W)"]
    assert bericht.richtung_jahre == {2025: 2} and not bericht.ohne_richtung
    assert bericht.richtung_art == {"Ziel und Himmelsrichtung": 4, "„Fahrtrichtung 1/2“": 2}
    zeilen = "\n".join(bericht.zeilen())
    assert "Fahrtrichtung aus der Tabelle der Jahresauswertung (2024: 2 Zählstellen" in zeilen
    assert "Fahrtrichtung offen" in zeilen and "0101 (Ri1: O,W / Ri2: O,W)" in zeilen
    # eine Tabelle, die sich nicht lesen lässt, nimmt nur die Namen: „Fahrtrichtung 1/2“
    (ordner / "tabelle_2025.csv").write_bytes(b"DZ_Nr;Fernziel_Ri1\r\n8001;Basel\r\n")
    (ordner / "tabelle_2024.csv").unlink()
    bericht = bast.Bericht()
    r = bast.lese({**Q, "jahre": [2024, 2025]}, pfade, bericht)
    assert {s.richtung for s in r.stellen} == {"Fahrtrichtung 1", "Fahrtrichtung 2"}
    assert bericht.tabellen_fehler and "Spalten fehlen" in bericht.tabellen_fehler[0]
    assert any(z.startswith("Tabelle nicht lesbar: 2025:") for z in bericht.zeilen())


def test_hole_laedt_die_tabelle(pfade, monkeypatch):
    from zaehlkarte import abruf

    ordner = pfade.roh / "bast_kfz"
    (ordner / "2025_B_S.zip").write_bytes((ordner / "2025_A_S.zip").read_bytes())
    geladen = []

    def lade(url, ziel, **_):
        geladen.append((url, ziel.name))
        ziel.write_text("x", encoding="utf-8")
        return ziel

    monkeypatch.setattr(abruf, "lade", lade)
    q = {"code": "bast_kfz", "jahre": [2025], "karte": "https://k/{jahr}.html",
         "archiv": "https://a/{jahr}_{art}_S.zip", "tabelle": "https://t/Jawe{jahr}.csv?view=x"}
    bast.hole(q, pfade)
    assert geladen == [("https://t/Jawe2025.csv?view=x", "tabelle_2025.csv")]
    assert bast.hole(q, pfade) == ["bast_kfz: alles schon da"]  # nur, was fehlt

    # Eine Tabelle, die sich nicht holen lässt, hält den Abruf nicht auf; alles andere schon
    def scheitert(url, ziel, **_):
        raise OSError(f"nicht erreichbar: {url}")

    monkeypatch.setattr(abruf, "lade", scheitert)
    (ordner / "tabelle_2025.csv").unlink()
    log = bast.hole(q, pfade)
    assert len(log) == 1 and log[0].startswith("FEHLER bast_kfz: tabelle_2025.csv nicht geholt")
    (ordner / "karte_2025.html").unlink()
    with pytest.raises(OSError, match="k/2025.html"):
        bast.hole(q, pfade)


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
