"""Verkehrsmengen (zaehlkarte.mengen): Projektion zurück, Shapefile mit Linien, GML, die Regeln
des Modells, die Adapter mit synthetischen Dateien und die Kartendaten (index.json, Kacheln mit
manby). Referenzwerte der Projektion aus pyproj (nur zum Erstellen der Tests, keine
Abhängigkeit)."""

from __future__ import annotations

import io
import json
import struct
import zipfile
from pathlib import Path

import numpy as np
import pytest

from zaehlkarte import shapefile
from zaehlkarte.config import Pfade
from zaehlkarte.mengen import formate, koeln, kommunal_wfs, modell, site, st, tabelle, wfs
from zaehlkarte.mengen.quelle import Bericht
from zaehlkarte.projektion import aus_epsg, aus_prj

UTM32 = ('PROJCS["ETRS_1989_UTM_Zone_32N",GEOGCS["GCS_ETRS_1989",DATUM["D_ETRS_1989",'
         'SPHEROID["GRS_1980",6378137.0,298.257222101]],PRIMEM["Greenwich",0.0],'
         'UNIT["Degree",0.0174532925199433]],PROJECTION["Transverse_Mercator"],'
         'PARAMETER["False_Easting",500000.0],PARAMETER["False_Northing",0.0],'
         'PARAMETER["Central_Meridian",9.0],PARAMETER["Scale_Factor",0.9996],'
         'PARAMETER["Latitude_Of_Origin",0.0],UNIT["Meter",1.0]]')
GK2 = ('PROJCS["DHDN_3_Degree_Gauss_Kruger_zone_2",GEOGCS["GCS_Deutsches_Hauptdreiecksnetz",'
       'DATUM["D_Deutsches_Hauptdreiecksnetz",SPHEROID["Bessel_1841",6377397.155,299.1528128],'
       'TOWGS84[598.1,73.7,418.2,0.202,0.045,-2.455,6.7]],PRIMEM["Greenwich",0.0],'
       'UNIT["Degree",0.0174532925199433]],PROJECTION["Transverse_Mercator"],'
       'PARAMETER["False_Easting",2500000.0],PARAMETER["False_Northing",0.0],'
       'PARAMETER["Central_Meridian",6.0],PARAMETER["Scale_Factor",1.0],'
       'PARAMETER["Latitude_Of_Origin",0.0],UNIT["Meter",1.0]]')


# --- Projektion ---------------------------------------------------------------------------------


def test_utm_zurueck():
    """Brandenburger Tor (pyproj, EPSG:25832): Hin und zurück auf unter einen Millimeter."""
    lon, lat = aus_epsg(25832).zurueck(796987.274, 5827473.090)
    assert abs(lon - 13.377704) < 1e-6 and abs(lat - 52.516275) < 1e-6  # Referenz: 6 Stellen
    p = aus_prj(UTM32)
    x, y = p(13.377704, 52.516275)
    lon2, lat2 = p.zurueck(x, y)
    assert abs(lon2 - 13.377704) < 1e-7 and abs(lat2 - 52.516275) < 1e-7  # rund 1 mm


def test_gauss_krueger_mit_towgs84():
    """Köln in Zone 2 (DHDN): wie PROJ mit „DHDN to WGS 84 (2)“ (EPSG:1777) – aus der .prj
    (TOWGS84) und über den EPSG-Code (bundesweite Parameter) gleich."""
    soll = (6.93796833629083, 50.91850521437147)  # pyproj EPSG:31466 -> EPSG:4326
    for p in (aus_prj(GK2), aus_epsg(31466)):
        lon, lat = p.zurueck(2566000.0, 5643000.0)
        assert abs(lon - soll[0]) < 1e-7 and abs(lat - soll[1]) < 1e-7


def test_prj_nur_etrs89_lehnt_bessel_ab():
    with pytest.raises(ValueError, match="nicht unterstützt"):
        aus_prj(GK2, nur_etrs89=True)
    assert aus_prj('GEOGCS["WGS 84"]') is None


# --- Shapefile mit Linien ----------------------------------------------------------------------


def _shp_linien(linien: list[list[tuple[float, float]]]) -> bytes:
    saetze = []
    for nr, punkte in enumerate(linien, start=1):
        xs, ys = [p[0] for p in punkte], [p[1] for p in punkte]
        inhalt = struct.pack("<i4d2i", 3, min(xs), min(ys), max(xs), max(ys), 1, len(punkte))
        inhalt += struct.pack("<i", 0) + b"".join(struct.pack("<2d", *p) for p in punkte)
        saetze.append(struct.pack(">2i", nr, len(inhalt) // 2) + inhalt)
    koerper = b"".join(saetze)
    kopf = struct.pack(">7i", 9994, 0, 0, 0, 0, 0, (100 + len(koerper)) // 2)
    kopf += struct.pack("<2i4d4d", 1000, 3, 0, 0, 0, 0, 0, 0, 0, 0)
    return kopf + koerper


def _dbf(felder: list[str], saetze: list[dict], breite: int = 20) -> bytes:
    kopf_laenge = 32 + 32 * len(felder) + 1
    satz_laenge = 1 + breite * len(felder)
    kopf = struct.pack("<4BIHH20x", 3, 126, 12, 7, len(saetze), kopf_laenge, satz_laenge)
    for f in felder:
        kopf += f.encode("ascii").ljust(11, b"\0") + b"C" + b"\0" * 4 + bytes([breite]) + b"\0" * 15
    kopf += b"\x0d"
    daten = b"".join(b" " + b"".join(str(s.get(f, "")).encode("latin-1").ljust(breite)[:breite]
                                     for f in felder) for s in saetze)
    return kopf + daten + b"\x1a"


def _zip_shape(pfad: Path, stamm: str, linien, felder, saetze, prj: str) -> Path:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(pfad, "w") as z:
        z.writestr(f"{stamm}.shp", _shp_linien(linien))
        z.writestr(f"{stamm}.dbf", _dbf(felder, saetze))
        z.writestr(f"{stamm}.prj", prj)
    return pfad


def test_shapefile_linien(tmp_path):
    p = _zip_shape(tmp_path / "x.zip", "netz", [[(0, 0), (1, 1), (2, 1)], [(5, 5), (6, 6)]],
                   ["A", "B"], [{"A": "1", "B": "x"}, {"A": "2", "B": "y"}], UTM32)
    s = shapefile.lese_zip(p)
    assert [f.art for f in s.formen] == ["linie", "linie"]
    assert s.formen[0].teile[0].tolist() == [[0, 0], [1, 1], [2, 1]]
    assert s.saetze[1] == {"A": "2", "B": "y"} and "UTM_Zone_32N" in s.prj


# --- GML ----------------------------------------------------------------------------------------

GML_2 = """<?xml version="1.0" encoding="UTF-8"?>
<wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs/2.0"
 xmlns:gml="http://www.opengis.net/gml/3.2" xmlns:app="http://example">
 <wfs:member><app:abschnitt gml:id="a1">
  <app:KFZ>12345.0</app:KFZ><app:DTV_SV>800</app:DTV_SV><app:klasse>B</app:klasse>
  <app:strasse>B 1</app:strasse><app:zaehlstellennummer>36441234</app:zaehlstellennummer>
  <app:geom><gml:MultiCurve srsName="urn:ogc:def:crs:EPSG::25833" srsDimension="2">
   <gml:curveMember><gml:LineString>
    <gml:posList>380000 5800000 380100 5800050</gml:posList></gml:LineString></gml:curveMember>
   <gml:curveMember><gml:LineString>
    <gml:posList>380100 5800050 380200 5800080</gml:posList></gml:LineString></gml:curveMember>
  </gml:MultiCurve></app:geom>
 </app:abschnitt></wfs:member>
 <wfs:member><app:abschnitt gml:id="a2">
  <app:KFZ>0</app:KFZ><app:DTV_SV>0</app:DTV_SV><app:klasse>K</app:klasse>
  <app:geom><gml:LineString srsName="urn:ogc:def:crs:EPSG::25833">
   <gml:posList srsDimension="3">380000 5801000 0 380050 5801010 0</gml:posList>
  </gml:LineString></app:geom>
 </app:abschnitt></wfs:member>
</wfs:FeatureCollection>"""


def test_gml_wfs2(tmp_path):
    p = tmp_path / "ebene.gml"
    p.write_text(GML_2, encoding="utf-8")
    objekte, srs = formate.gml(p)
    assert srs == "urn:ogc:def:crs:EPSG::25833" and len(objekte) == 2
    props, form = objekte[0]
    assert props["KFZ"] == "12345.0" and props["strasse"] == "B 1"
    assert form.art == "linie" and len(form.teile) == 2
    _, form2 = objekte[1]
    assert form2.teile[0].tolist() == [[380000, 5801000], [380050, 5801010]]  # Z weg


def _pfade(tmp_path) -> Pfade:
    return Pfade(pipeline=tmp_path / "pipeline", repo=tmp_path)


def test_wfs_gml_mit_umrechnung(tmp_path):
    """Brandenburg: GML in UTM 33; 0 heißt „nicht gezählt“ – ohne Kfz-Wert auch kein SV von 0."""
    pfade = _pfade(tmp_path)
    q = {"code": "vm_bb", "ebenen": ["app:verkehrsstaerke_2021"], "srs": "EPSG:25833",
         "jahr": 2021, "felder": {"kfz": "KFZ", "sv": "DTV_SV", "strasse": "strasse",
                                  "kennung": "zaehlstellennummer", "klasse": "klasse"},
         "klasse_standard": "L"}
    ordner = pfade.roh / "vm_bb"
    ordner.mkdir(parents=True)
    (ordner / formate.dateiname("app:verkehrsstaerke_2021", ".gml")).write_text(GML_2, "utf-8")
    b = Bericht()
    a1, a2 = wfs.lese(q, pfade, b)
    assert (a1.kfz, a1.sv, a1.klasse, a1.strasse, a1.kennung, a1.jahr) == (
        12345, 800, "B", "B 1", "36441234", 2021)
    lon, lat = a1.teile[0][0]
    assert 13.2 < lon < 13.3 and 52.3 < lat < 52.4  # UTM 33 bei Berlin
    assert a2.kfz is None and a2.sv is None and b.ohne_wert == 1


def test_wfs_json_mit_werte_ebene(tmp_path):
    """Berlin: Kfz aus einer Ebene, Lkw aus einer zweiten über `link_id`."""
    pfade = _pfade(tmp_path)
    ordner = pfade.roh / "vm_be"
    ordner.mkdir(parents=True)
    kfz = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"link_id": 7, "dtvw_kfz": 30000, "str_bez": "B1",
                                           "strklasse": "B"},
         "geometry": {"type": "LineString", "coordinates": [[13.40, 52.52], [13.41, 52.52]]}},
        {"type": "Feature", "properties": {"link_id": 8, "dtvw_kfz": 900, "str_bez": "",
                                           "strklasse": "G"},
         "geometry": {"type": "LineString", "coordinates": [[13.42, 52.52], [13.43, 52.52]]}}]}
    lkw = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"link_id": 7, "dtvw_lkw": 1500}, "geometry": None}]}
    (ordner / "dtvw2023kfz.json").write_text(json.dumps(kfz), "utf-8")
    (ordner / "dtvw2023lkw.json").write_text(json.dumps(lkw), "utf-8")
    q = {"code": "vm_be", "ebenen": ["verkehrsmengen_2023:dtvw2023kfz"], "jahr": 2023,
         "felder": {"kfz": "dtvw_kfz", "strasse": "str_bez", "kennung": "link_id",
                    "klasse": "strklasse"},
         "werte": {"ebene": "verkehrsmengen_2023:dtvw2023lkw", "schluessel": ["link_id"],
                   "felder": {"sv": "dtvw_lkw"}}}
    b = Bericht()
    a, c = wfs.lese(q, pfade, b)
    assert (a.kfz, a.sv, a.strasse, a.klasse) == (30000, 1500, "B 1", "B")
    assert (c.kfz, c.sv, c.strasse, c.klasse) == (900, None, None, "G")
    assert b.zaehler["ohne Satz in der Werte-Ebene"] == 1


# --- Modell -------------------------------------------------------------------------------------


def test_zahlen_und_klassen():
    assert modell.menge("1281.0") == 1281 and modell.menge(0) is None and modell.menge("") is None
    assert modell.anzahl("0") == 0 and modell.zahl("12,5") == 12.5 and modell.zahl("-") is None
    assert modell.klasse("St 2294") == "L" and modell.klasse("B285") == "B"
    assert modell.klasse("HVS", {"HVS": "G"}) == "G" and modell.klasse(None) == "G"
    assert modell.strasse("B285") == "B 285" and modell.strasse("St 2294") == "St 2294"
    assert modell.kennung("4711.0") == "4711" and modell.kennung("  ") is None


def test_dtv_leiter():
    assert [modell.minzoom(k, "land") for k in (25_000, 10_000, 5_000, 1_500, 999, None)] == [
        5, 5, 6, 7, 8, 8]
    assert modell.minzoom(50_000, "kommune") == 8


def test_geometrie_rundet_und_faellt_weg():
    a = modell.Abschnitt([np.array([[7.1234567891, 51.1], [7.1234567891, 51.1],
                                    [7.2, 51.2]])], False, 100)
    assert a.geometrie() == {"type": "LineString",
                             "coordinates": [[7.123457, 51.1], [7.2, 51.2]]}
    assert modell.Abschnitt([np.array([[7.0, 51.0]])], False, 1).geometrie() is None


# --- Adapter Tabelle (BASt) und Köln -------------------------------------------------------------


def test_tabelle_excel_utm_mit_zonenkennziffer(tmp_path):
    import openpyxl

    pfade = _pfade(tmp_path)
    ordner = pfade.roh / "vm_bund"
    ordner.mkdir(parents=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Zeilenformat"
    ws.append(["Str", "TKZST", "DTV", "DTVSV", "X_Koordinate", "Y_Koordinate"])
    ws.append(["A 2", "37350001", 61234, 9876, 32_650_000.0, 5_800_000.0])  # mit Zone 32
    ws.append(["B 1", "37350002", 8000, 400, 650_000.0, 5_800_000.0])
    ws.append(["B 2", "37350003", 8000, 400, None, None])
    wb.save(ordner / "daten_1.xlsx")
    q = {"code": "vm_bund", "blatt": "Zeilenformat", "x": "X_Koordinate", "y": "Y_Koordinate",
         "epsg": 25832, "jahr": 2021, "klasse_standard": "B",
         "felder": {"kfz": "DTV", "sv": "DTVSV", "strasse": "Str", "kennung": "TKZST"}}
    b = Bericht()
    a, c = tabelle.lese(q, pfade, b)
    assert a.punkt and (a.kfz, a.sv, a.klasse, a.strasse) == (61234, 9876, "A", "A 2")
    assert np.allclose(a.teile[0], c.teile[0])  # mit und ohne Zonenkennziffer gleich
    assert b.ohne_form == 1


def test_st_netz_und_werte_ueber_netzknoten(tmp_path):
    """Sachsen-Anhalt: die Form aus dem Netz (WFS, UTM 32), die Werte aus dem Excel, verbunden über
    die beiden Netzknoten. Gibt es die Knoten im Netz zweimal, gilt der erste Abschnitt; ohne
    passenden Netzabschnitt fehlt der Zählabschnitt (die Lage wird nie erfunden); eine zweite
    Zeile mit denselben Knoten zählt nicht doppelt."""
    import openpyxl

    pfade = _pfade(tmp_path)
    ordner = pfade.roh / "vm_st"
    ordner.mkdir(parents=True)

    def linie(vnk, nnk, x0):
        return {"type": "Feature", "properties": {"vnk": vnk, "nnk": nnk},
                "geometry": {"type": "LineString",
                             "coordinates": [[x0, 5_778_000.0], [x0 + 500, 5_778_100.0]]}}

    b_netz = {"type": "FeatureCollection", "features": [
        linie("4538020", "4538043", 680_000.0), linie("1", "2", 681_000.0),
        linie("1", "2", 690_000.0)]}
    k_netz = {"type": "FeatureCollection", "features": [linie("5", "6", 682_000.0)]}
    (ordner / formate.dateiname("lyr:lsa_lbbau_b_feature", ".json")).write_text(
        json.dumps(b_netz), "utf-8")
    (ordner / formate.dateiname("lyr:lsa_lbbau_k_feature", ".json")).write_text(
        json.dumps(k_netz), "utf-8")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Zeilenformat"
    ws.append(["VonNK", "NachNK", "Str", "TKZST", "DTV", "DTVSV"])
    ws.append([4538020, 4538043, "B 6", "38281234", 12000, 900])
    ws.append([1, 2, "L 70", "38285678", 3000, 100])
    ws.append([7, 8, "K 1201", "38289999", 800, 20])  # kein Netzabschnitt
    ws.append([4538020, 4538043, "B 6", "38281234", 12000, 900])  # dieselben Knoten noch einmal
    wb.save(ordner / "werte.xlsx")
    q = {"code": "vm_st", "ebenen": ["lyr:lsa_lbbau_b_feature", "lyr:lsa_lbbau_k_feature"],
         "srs": "EPSG:25832", "blatt": "Zeilenformat", "jahr": 2021, "klasse_standard": "L",
         "felder": {"kfz": "DTV", "sv": "DTVSV", "strasse": "Str", "kennung": "TKZST"}}
    b = Bericht()
    a1, a2 = st.lese(q, pfade, b)
    assert (a1.kfz, a1.sv, a1.strasse, a1.klasse, a1.kennung, a1.jahr) == (
        12000, 900, "B 6", "B", "38281234", 2021)
    lon, lat = a1.teile[0][0]
    assert 11.5 < lon < 11.8 and 52.0 < lat < 52.3  # UTM 32 bei Magdeburg
    assert (a2.kfz, a2.strasse, a2.klasse) == (3000, "L 70", "L")
    assert a2.teile[0][0][0] < 11.7  # der erste der beiden Netzabschnitte mit Knoten 1–2
    assert b.zaehler["Zählabschnitt ohne Netzabschnitt mit denselben Netzknoten"] == 1
    assert b.zaehler["Netzknoten mehrfach im Netz (erster Abschnitt genommen)"] == 1


def test_koeln_jahr_und_richtungen():
    beide = {"K_2018_24H": "5000", "R_K_2018~2": "4000", "K_2019_24H": "6000", "R_K_2019~3": ""}
    assert koeln.waehle(beide) == (9000, 2018, False)  # 2019 nur eine Richtung
    eine = {"K_2017_24H": "", "R_K_2017~1": "3000"}
    assert koeln.waehle(eine) == (3000, 2017, True)
    assert koeln.waehle({"K_2019_24H": "0", "R_K_2019~1": ""}) == (None, None, False)


def test_koeln_shapefile_gauss_krueger(tmp_path):
    pfade = _pfade(tmp_path)
    _zip_shape(pfade.roh / "vm_koeln" / "daten.zip", "Zaehldaten_2016_2019_link",
               [[(2566000, 5643000), (2566100, 5643050)],
                [(2567000, 5644000), (2567050, 5644100)]],
               ["NO", "STR_NAME", "K_2019_24H", "R_K_2019~1"],
               [{"NO": "11", "STR_NAME": "Aachener Straße", "K_2019_24H": "7000",
                 "R_K_2019~1": "6500"}, {"NO": "12", "STR_NAME": "Netz"}], GK2)
    q = {"code": "vm_koeln", "shapefile": "Zaehldaten_2016_2019_link", "klasse_standard": "G",
         "felder": {"name": "STR_NAME", "kennung": "NO"}}
    b = Bericht()
    (a,) = koeln.lese(q, pfade, b)
    assert (a.kfz, a.jahr, a.name, a.kennung, a.klasse) == (13500, 2019, "Aachener Straße", "11",
                                                            "G")
    assert abs(a.teile[0][0][0] - 6.93796833629083) < 1e-7
    assert b.zaehler["Kanten ohne Wert (reines Netz)"] == 1


# --- Kommunen mit einer Ebene je Fahrzeugart ---------------------------------------------------


def _fc(features):
    return json.dumps({"type": "FeatureCollection", "features": features})


def _linie(x0, props):
    return {"type": "Feature", "properties": props,
            "geometry": {"type": "LineString", "coordinates": [[x0, 51.22], [x0 + 0.01, 51.22]]}}


def test_duesseldorf_fuenf_sonst_zehn_jahre_und_form(tmp_path):
    pfade = _pfade(tmp_path)
    ordner = pfade.roh / "vm_duesseldorf"
    ordner.mkdir(parents=True)
    w = {"belastung_gesamt_5j": None, "zeitraum_5j": None, "belastung_gesamt_10j": None,
         "zeitraum_10j": None}
    kfz = [_linie(6.77, {**w, "belastung_gesamt_5j": 20000, "zeitraum_5j": "2020 - 2024",
                         "strasse": "Kölner Straße"}),
           _linie(6.80, {**w, "belastung_gesamt_10j": 15000, "zeitraum_10j": "2015 - 2024",
                         "strasse": "Autobahn A46"})]
    (ordner / "dtva_kfz_alle_tage.json").write_text(_fc(kfz), "utf-8")
    (ordner / "dtva_lkw_oa.json").write_text(_fc([_linie(6.77, {**w, "belastung_gesamt_5j": 300,
                                                                "zeitraum_5j": "2020 - 2024"})]),
                                             "utf-8")
    (ordner / "dtva_lkw_ma.json").write_text(_fc([_linie(6.77, {**w, "belastung_gesamt_5j": 200,
                                                                "zeitraum_5j": "2020 - 2024"})]),
                                             "utf-8")
    (ordner / "dtva_bus.json").write_text(_fc([]), "utf-8")
    q = {"code": "vm_duesseldorf", "kfz_ebene": "verkehrszaehlung:dtva_kfz_alle_tage",
         "sv_ebenen": ["verkehrszaehlung:dtva_lkw_oa", "verkehrszaehlung:dtva_lkw_ma",
                       "verkehrszaehlung:dtva_bus"], "verbinde": "form",
         "wert": {"spalten": [["belastung_gesamt_5j", "zeitraum_5j"],
                              ["belastung_gesamt_10j", "zeitraum_10j"]]},
         "felder": {"name": "strasse"}, "klasse_standard": "G"}
    b = Bericht()
    a, c = kommunal_wfs.lese(q, pfade, b)
    assert (a.kfz, a.sv, a.jahr, a.zeitraum, a.klasse, a.name) == (
        20000, 500, 2024, "2020–2024", "G", "Kölner Straße")
    assert (c.kfz, c.sv, c.jahr, c.zeitraum, c.klasse, c.strasse) == (
        15000, None, 2024, "2015–2024", "A", "A 46")


def test_frankfurt_spalte_datum_und_nummer(tmp_path):
    pfade = _pfade(tmp_path)
    ordner = pfade.roh / "vm_frankfurt"
    ordner.mkdir(parents=True)
    kfz = [_linie(8.68, {"str_nr": 101, "mittl_bel": 12000.5, "zaehldatum": "2022-05-10Z",
                         "str_name": "Mainzer Landstraße"}),
           _linie(8.70, {"str_nr": 102, "mittl_bel": 0, "zaehldatum": "2021-05-11",
                         "str_name": "B 40a"})]
    (ordner / "zs_kfz24.json").write_text(_fc(kfz), "utf-8")
    # dieselbe Nummer, Digitalisierrichtung gedreht – der Wert kommt trotzdem dazu
    lkw = [{"type": "Feature", "properties": {"str_nr": 101, "mittl_bel": 400},
            "geometry": {"type": "LineString", "coordinates": [[8.69, 51.22], [8.68, 51.22]]}}]
    (ordner / "zs_lkw24.json").write_text(_fc(lkw), "utf-8")
    (ordner / "zs_lkw_ohneanhaenger24.json").write_text(_fc([]), "utf-8")
    q = {"code": "vm_frankfurt", "kfz_ebene": "opendata_zaehlstellen:zs_kfz24",
         "sv_ebenen": ["opendata_zaehlstellen:zs_lkw24",
                       "opendata_zaehlstellen:zs_lkw_ohneanhaenger24"],
         "verbinde": "str_nr", "wert": {"spalte": "mittl_bel", "jahr_aus_datum": "zaehldatum"},
         "zeitraum": "2019–2023", "felder": {"name": "str_name", "kennung": "str_nr"}}
    b = Bericht()
    (a,) = kommunal_wfs.lese(q, pfade, b)
    assert (a.kfz, a.sv, a.jahr, a.zeitraum, a.kennung) == (12000, 400, 2022, "2019–2023",
                                                           "101")
    assert b.zaehler["Abschnitte ohne Kfz-Wert (nicht in der Karte)"] == 1


# --- Kartendaten --------------------------------------------------------------------------------


def _gelesen():
    q1 = {"code": "vm_by", "name": "Bayern (SVZ 2021)", "ebene": "land", "land": "BY",
          "kennzahl": "DTV", "lizenz": "CC BY 4.0",
          "lizenz_url": "https://creativecommons.org/licenses/by/4.0/",
          "portal": "https://www.baysis.bayern.de", "hinweise": ["DTV  2021 …"]}
    q2 = {"code": "vm_bund", "name": "Bund", "ebene": "bund", "kennzahl": "DTV",
          "portal": "https://www.bast.de",
          "ohne_lizenz": {"herausgegeben": "als Excel", "geprueft": "2026-12-07"}}
    a = modell.Abschnitt([np.array([[11.5, 48.1], [11.6, 48.15]])], False, 25000, sv=2000,
                         jahr=2021, klasse="B", strasse="B 2", kennung="77")
    b = modell.Abschnitt([np.array([[11.0, 48.0], [11.01, 48.0]])], False, None, jahr=2021)
    c = modell.Abschnitt([np.array([[10.0, 50.0]])], True, 61000, sv=9000, jahr=2021,
                         klasse="A", strasse="A 3", kennung="5")
    return [(q1, [a, b]), (q2, [c])]


def test_site_index_und_zeilen(tmp_path):
    pfade = _pfade(tmp_path)
    from datetime import date

    dateien, bericht = site.schreibe(_gelesen(), pfade, date(2026, 12, 7), kacheln=False)
    index = json.loads((pfade.karte / "mengen" / "index.json").read_text("utf-8"))
    assert index["version"] == site.VERSION and index["erzeugt"] == "2026-12-07"
    assert index["anzahl"] == {"linien": 2, "punkte": 1, "ohne_wert": 1}
    q1, q2 = index["quellen"]
    assert (q1["code"], q1["linien"], q1["ohne_wert"], q1["jahre"]) == ("vm_by", 2, 1, [2021, 2021])
    assert q1["lizenzen"][0]["lizenz"] == "CC BY 4.0" and q1["hinweise"] == ["DTV 2021 …"]
    assert q2["lizenzen"][0]["ohne_lizenz"] == {"herausgegeben": "als Excel",
                                                "geprueft": "2026-12-07"}
    zeilen = [json.loads(z) for z in (pfade.interim / "mengen" / "linien.geojsonl").open()]
    assert zeilen[0]["properties"] == {"q": 0, "k": "DTV", "kfz": 25000, "sv": 2000, "j": 2021,
                                       "kl": "B", "s": "B 2", "id": "77"}
    assert zeilen[0]["tippecanoe"] == {"minzoom": 5}
    assert zeilen[1]["properties"] == {"q": 0, "k": "DTV", "j": 2021, "kl": "G"}  # nie 0
    assert zeilen[1]["tippecanoe"] == {"minzoom": 8}
    # Zählstellen nicht in den Kacheln, sondern als Tabelle im Index (null, wo nichts steht)
    assert not (pfade.interim / "mengen" / "punkte.geojsonl").exists()
    assert index["ebenen"] == ["linien"]
    punkte = index["punkte"]
    assert punkte["felder"] == site.FELDER_PUNKTE
    zeile = dict(zip(punkte["felder"], punkte["werte"][0], strict=True))
    assert zeile == {"q": 1, "lon": 10.0, "lat": 50.0, "z": 5, "kfz": 61000, "sv": 9000,
                     "svp": None, "j": 2021, "zr": None, "kl": "A", "s": "A 3", "n": None,
                     "id": "5", "h": None}
    assert any("Quintile" in z for z in bericht)
    assert any("1 Zählstellen" in z for z in bericht)


def test_site_index_ohne_punkte(tmp_path):
    """Ohne Zählstellen bleibt die Tabelle leer (gültiges JSON)."""
    pfade = _pfade(tmp_path)
    site.schreibe(_gelesen()[:1], pfade, kacheln=False)
    index = json.loads((pfade.karte / "mengen" / "index.json").read_text("utf-8"))
    assert index["punkte"] == {"felder": site.FELDER_PUNKTE, "werte": []}


def test_site_kacheln_mit_manby(tmp_path):
    """Die Kacheln baut manby (Optionen wie tippecanoe): eine PMTiles-Datei, Version 3."""
    pfade = _pfade(tmp_path)
    site.schreibe(_gelesen(), pfade)
    roh = (pfade.karte / "mengen" / "mengen.pmtiles").read_bytes()
    assert roh[:7] == b"PMTiles" and roh[7] == 3
    # Kopf: min_zoom und max_zoom an Byte 100 und 101 (PMTiles v3)
    assert (roh[100], roh[101]) == (site.MINZOOM, site.MAXZOOM)
    assert io.BytesIO(roh).getbuffer().nbytes > 127
    # Metadaten (gzip-JSON, Lage im Kopf): nur die Ebene der Abschnitte
    import gzip
    import struct

    ab, laenge = struct.unpack_from("<QQ", roh, 24)
    meta = roh[ab:ab + laenge]
    meta = json.loads(gzip.decompress(meta) if meta[:2] == b"\x1f\x8b" else meta)
    assert [e["id"] for e in meta["vector_layers"]] == ["linien"]


def test_tabelle_behaelt_alten_stand_wenn_abruf_scheitert(tmp_path, monkeypatch):
    """Scheitert der Abruf (CKAN-API 502), bleiben die Dateien des letzten Laufs liegen."""
    from zaehlkarte.mengen import tabelle

    pfade = _pfade(tmp_path)
    ordner = pfade.roh / "vm_bw"
    ordner.mkdir(parents=True)
    (ordner / "daten_1.csv").write_text("alt", encoding="utf-8")

    def scheitert(q):
        raise RuntimeError("502 Server Error")

    monkeypatch.setattr(tabelle, "_urls", scheitert)
    with pytest.raises(RuntimeError):
        tabelle.hole({"code": "vm_bw"}, pfade)
    assert (ordner / "daten_1.csv").read_text("utf-8") == "alt"

    def lade(url, ziel):
        ziel.write_text("neu", encoding="utf-8")
        return ziel

    monkeypatch.setattr(tabelle, "_urls", lambda q: ["https://example.org/a.csv"])
    monkeypatch.setattr(tabelle.abruf, "lade", lade)
    tabelle.hole({"code": "vm_bw"}, pfade)
    assert (ordner / "daten_1.csv").read_text("utf-8") == "neu"
    assert not list(ordner.glob("neu_*"))


def _bau_mit(monkeypatch, tmp_path, gelesen):
    """bau.site mit erfundenen Quellen (vm_by, vm_bund) und ohne manby."""
    from zaehlkarte.mengen import bau

    quellen = {q["code"]: q for q, _ in _gelesen()}
    monkeypatch.setattr(bau, "mengenquellen", lambda pfade=None: quellen)
    monkeypatch.setattr(bau, "lese", lambda pfade, nur=None: (
        [(q, a) for q, a in gelesen if nur is None or q["code"] in nur], ["gelesen"], []))
    schreibe = site.schreibe  # dasselbe Modul wie bau.site_: vor dem Ersetzen festhalten
    monkeypatch.setattr(bau.site_, "schreibe",
                        lambda g, pfade, erzeugt: schreibe(g, pfade, erzeugt, kacheln=False))
    return bau, _pfade(tmp_path)


def test_bau_site_verliert_keine_veroeffentlichte_quelle(monkeypatch, tmp_path):
    """Letzter Stand (dauer/letzter_stand.py) auch bei den Verkehrsmengen: Fehlt eine Quelle, die
    veröffentlicht ist, schreibt der Bau nichts; `ohne` lässt sie ausdrücklich weg; eine Quelle,
    die noch nie in der Karte war, fehlt einfach (erster Bau ohne `vorher` ebenso)."""
    from zaehlkarte.dauer.letzter_stand import Verlust

    nur_by = [x for x in _gelesen() if x[0]["code"] == "vm_by"]
    bau, pfade = _bau_mit(monkeypatch, tmp_path, nur_by)
    vorher = {"erzeugt": "2026-12-01", "quellen": [{"code": "vm_by", "linien": 2, "punkte": 0},
                                                    {"code": "vm_bund", "linien": 0, "punkte": 1}]}
    with pytest.raises(Verlust, match="vm_bund: im veröffentlichten Stand, jetzt nicht gebaut"):
        bau.site(pfade, vorher=vorher)
    assert not (pfade.karte / "mengen" / "index.json").exists()
    _, bericht, _ = bau.site(pfade, ohne=["vm_bund"], vorher=vorher)
    assert bericht[0] == "WEGGELASSEN (von Hand): vm_bund"
    assert "  vm_bund: weggelassen (von Hand), veröffentlicht mit 1 Abschnitt/Zählstelle" in bericht
    assert bericht[1].endswith("2 Quellen, 3 Abschnitte/Zählstellen -> 1 Quellen, "
                               "2 Abschnitte/Zählstellen")
    bau.site(pfade, vorher={"quellen": [{"code": "vm_by", "linien": 2, "punkte": 0}]})
    bau.site(pfade)  # erster Bau: ohne Vergleich
    with pytest.raises(ValueError, match="unbekannte"):
        bau.site(pfade, ohne=["vm_xx"])


def test_bau_hole_gilt_alter_stand(monkeypatch, tmp_path):
    """Scheitert der Abruf, gilt wieder der Stand der Quelle von vorher."""
    from types import SimpleNamespace

    from zaehlkarte import abruf
    from zaehlkarte.mengen import bau

    pfade = _pfade(tmp_path)
    ordner = pfade.roh / "vm_by"
    ordner.mkdir(parents=True)
    (ordner / "daten.zip").write_bytes(b"alt")

    def hole(q, p):
        (ordner / "daten.zip").unlink()
        raise ConnectionError("Dienst antwortet nicht")

    monkeypatch.setattr(abruf, "ausnahmen_setzen", lambda *a, **k: None)
    monkeypatch.setattr(bau, "mengenquellen",
                        lambda pfade=None: {"vm_by": {"code": "vm_by", "adapter": "test"}})
    monkeypatch.setitem(bau.ADAPTER, "test", SimpleNamespace(hole=hole))
    log, fehler = bau.hole(pfade)
    assert fehler == ["vm_by"] and "es gilt der Stand vor dem Abruf" in log[0]
    assert (ordner / "daten.zip").read_bytes() == b"alt"


def test_site_modellwerte_und_bezug_des_anteils(tmp_path):
    """Modellwerte (Hamburg 2019, Beschluss vom 08.12.2026) tragen den Text `modell` in den Index;
    die Karte kennzeichnet damit jeden Wert der Quelle. `svp_kennzahl`: worauf sich der Anteil des
    Schwerverkehrs bezieht (Hamburg: Werktage)."""
    from datetime import date

    q = {"code": "vm_hh", "name": "Hamburg (Verkehrsmengen 2019)", "ebene": "land", "land": "HH",
         "kennzahl": "DTV", "svp_kennzahl": "DTVw", "lizenz": "dl-de/by-2-0",
         "lizenz_url": "https://www.govdata.de/dl-de/by-2-0",
         "modell": "Modellwerte aus dem Verkehrsmodell der Stadt,\n  dem Zählungen zugrunde "
                   "liegen."}
    a = modell.Abschnitt([np.array([[10.0, 53.55], [10.01, 53.55]])], False, 30000, svp=7.5,
                         jahr=2019, klasse="G")
    pfade = _pfade(tmp_path)
    site.schreibe([(q, [a]), *_gelesen()], pfade, date(2026, 12, 8), kacheln=False)
    index = json.loads((pfade.karte / "mengen" / "index.json").read_text("utf-8"))
    assert index["version"] == site.VERSION == 2
    hh, by, bund = index["quellen"]
    assert hh["modell"] == ("Modellwerte aus dem Verkehrsmodell der Stadt, dem Zählungen "
                            "zugrunde liegen.")
    assert hh["svp_kennzahl"] == "DTVw"
    assert by["modell"] is None and by["svp_kennzahl"] is None and bund["modell"] is None


def test_site_lizenz_des_netzes(tmp_path):
    """Kommt die Lage aus einem anderen Datensatz als die Werte (`netz`, Sachsen-Anhalt), steht
    dessen Lizenz als zweiter Eintrag unter den Lizenzen der Quelle – hier neben Werten ohne
    Lizenz."""
    from datetime import date

    netz = {"titel": "Klassifiziertes Straßennetz (WFS)", "herausgeber": "©Geofachdaten-DE / LSBB",
            "lizenz": "dl-de/by-2-0", "lizenz_url": "https://www.govdata.de/dl-de/by-2-0",
            "herkunft_url": "https://gdk.gdi-de.org/geonetwork/srv/api/records/X"}
    q = {"code": "vm_st", "name": "Sachsen-Anhalt (SVZ 2021)", "ebene": "land", "land": "ST",
         "kennzahl": "DTV", "titel": "Ergebnisse der SVZ 2021 (Excel)",
         "herausgeber": "Landesstraßenbaubehörde Sachsen-Anhalt",
         "portal": "https://lsbb.sachsen-anhalt.de/service/manuelle-strassenverkehrszaehlungen",
         "ohne_lizenz": {"herausgegeben": "als Excel, ohne Lizenzangabe",
                         "geprueft": date(2026, 12, 8)}, "netz": netz}
    a = modell.Abschnitt([np.array([[11.6, 52.1], [11.61, 52.1]])], False, 12000, sv=900,
                         jahr=2021, klasse="B")
    pfade = _pfade(tmp_path)
    site.schreibe([(q, [a]), *_gelesen()], pfade, date(2026, 12, 8), kacheln=False)
    index = json.loads((pfade.karte / "mengen" / "index.json").read_text("utf-8"))
    werte, lage = index["quellen"][0]["lizenzen"]
    assert werte["ohne_lizenz"] == {"herausgegeben": "als Excel, ohne Lizenzangabe",
                                    "geprueft": "2026-12-08"}
    assert werte["lizenz"] is None and werte["herkunft_url"] == q["portal"]
    assert lage == {"code": "netz", **netz}
    assert [len(x["lizenzen"]) for x in index["quellen"][1:]] == [1, 1]
