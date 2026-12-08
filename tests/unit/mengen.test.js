// Browserlos: Familie Verkehrsmengen – Index, Stil-Ausdrücke, Legende, Werte und Namen.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  MENGEN_FARBEN, MENGEN_GRAU, MENGEN_STUFEN, MENGEN_VERSION, abweichendeKennzahlen, anzahlObjekte, breite, entpackeMengen,
  farbe, istModell, jahrText, kennzahlMitJahr, kennzahlZeile, legendenZeilen, mengenIn, mengenThemenIn, modellQuellen,
  punkteAlsGeojson, reihenfolge, svName, themaIn, titel, werteZeilen, zoomAlle,
} from "../../js/data/mengen.js";
import { setzeSprache } from "../../js/sprache/texte.js";

const INDEX = {
  version: MENGEN_VERSION,
  erzeugt: "2026-12-07",
  datei: "mengen.pmtiles",
  minzoom: 5,
  maxzoom: 14,
  hinweise: { eine_richtung: "…" },
  anzahl: { linien: 3, punkte: 1, ohne_wert: 1 },
  leiter: [[10000, 5], [2000, 6], [1000, 7], [0, 8]],
  punkte: {
    felder: ["q", "lon", "lat", "z", "kfz", "sv", "svp", "j", "zr", "kl", "s", "n", "id", "h"],
    werte: [[0, 11.5, 48.1, 5, 61000, null, null, 2021, null, "A", "A 9", null, "9001", null]],
  },
  quellen: [
    { code: "vm_by", name: "Bayern (SVZ 2021)", ebene: "land", kennzahl: "DTV", lizenzen: [] },
    { code: "vm_be", name: "Berlin (Verkehrsmengen 2023)", ebene: "land", kennzahl: "DTVw", sv_name: "Lkw", lizenzen: [] },
    { code: "vm_frankfurt", name: "Frankfurt am Main", ebene: "kommune", kennzahl: "24h", lizenzen: [] },
    { code: "vm_koeln", name: "Köln", ebene: "kommune", kennzahl: "DTVw", lizenzen: [] },
  ],
};

test("Index entpacken: Quellen mit ihrer Nummer in den Kacheln, Version geprüft", () => {
  setzeSprache("de");
  const m = entpackeMengen(INDEX);
  assert.equal(m.quellen[1].index, 1);
  assert.equal(m.jeCode.get("vm_koeln").kennzahl, "DTVw");
  assert.equal(anzahlObjekte(m), 4);
  assert.throws(() => entpackeMengen({ ...INDEX, version: MENGEN_VERSION + 1 }), /Version/);
});

test("Stil: Stufen der Farbe je Thema, ohne Wert grau; Reihenfolge hohe Werte oben", () => {
  assert.deepEqual(farbe("kfz"), ["case", ["has", "kfz"],
    ["step", ["get", "kfz"], MENGEN_FARBEN[0], 2000, MENGEN_FARBEN[1], 4000, MENGEN_FARBEN[2], 8000, MENGEN_FARBEN[3],
      15000, MENGEN_FARBEN[4]], MENGEN_GRAU]);
  assert.equal(farbe("sv")[1][1], "sv");
  assert.equal(farbe("rad")[1][1], "kfz"); // unbekannt: Kfz
  assert.equal(MENGEN_STUFEN.kfz.length + 1, MENGEN_FARBEN.length);
  assert.deepEqual(reihenfolge("sv"), ["coalesce", ["get", "sv"], -1]);
  const b = breite("kfz");
  assert.equal(b[0], "interpolate");
  assert.deepEqual(b[2], ["zoom"]);
  assert.equal(themaIn("sv"), "sv");
  assert.equal(themaIn("fuss"), "kfz");
});

test("Legende: fünf Stufen, hohe oben, dazu „keine Angabe“", () => {
  setzeSprache("de");
  const z = legendenZeilen("kfz");
  assert.deepEqual(z.map((x) => x.name), ["ab 15.000", "8.000 bis unter 15.000", "4.000 bis unter 8.000",
    "2.000 bis unter 4.000", "unter 2.000", "keine Angabe"]);
  assert.equal(z[0].farbe, MENGEN_FARBEN[4]);
  assert.ok(z.at(-1).ohne);
});

test("Werte: Kennzahl und Jahr immer dabei, Schwerverkehr wie die Quelle ihn nennt, nie 0", () => {
  setzeSprache("de");
  const m = entpackeMengen(INDEX);
  assert.deepEqual(werteZeilen({ q: 0, k: "DTV", kfz: 25000, sv: 2000, j: 2021 }, m.quellen[0]),
    [["Kfz", "25.000 je Tag"], ["Schwerverkehr", "2.000 je Tag"]]);
  assert.deepEqual(werteZeilen({ q: 1, k: "DTVw", kfz: 30000, sv: 1500 }, m.quellen[1])[1], ["Lkw", "1.500 je Tag"]);
  assert.deepEqual(werteZeilen({ q: 0, k: "DTV", svp: 6.5 }, m.quellen[0]),
    [["Kfz", "keine Angabe"], ["Schwerverkehrsanteil", "6,5 %"]]);
  assert.equal(kennzahlMitJahr({ k: "DTV", j: 2021 }), "DTV 2021");
  assert.equal(kennzahlMitJahr({ k: "24h", j: 2022, zr: "2019–2023" }), "24-h-Mittel 2019–2023");
  assert.equal(jahrText({}), "");
  assert.equal(svName(m.quellen[1]), "Lkw");
  assert.equal(svName(m.quellen[0]), "Schwerverkehr");
  setzeSprache("en");
  assert.equal(kennzahlMitJahr({ k: "DTV", j: 2021 }), "AADT 2021");
  setzeSprache("de");
});

test("Titel: Name mit Straße, sonst Straße, sonst die Klasse", () => {
  setzeSprache("de");
  assert.equal(titel({ n: "Aachener Straße", s: "B 264" }), "Aachener Straße (B 264)");
  assert.equal(titel({ n: "Autobahn A46", s: "A 46" }), "Autobahn A46 (A 46)");
  assert.equal(titel({ n: "B 1 Unter den Linden", s: "B 1" }), "B 1 Unter den Linden");
  assert.equal(titel({ s: "B 2" }), "B 2");
  assert.equal(titel({ kl: "K" }), "Kreisstraße");
});

test("Legende nennt Quellen mit anderer Kennzahl als dem DTV", () => {
  const m = entpackeMengen(INDEX);
  assert.deepEqual(abweichendeKennzahlen(m), [
    { kennzahl: "DTVw", quellen: ["Berlin (Verkehrsmengen 2023)", "Köln"] },
    { kennzahl: "24h", quellen: ["Frankfurt am Main"] },
  ]);
});

test("Zählstellen: Tabelle -> GeoJSON, Kennzahl aus der Quelle, fehlende Werte fehlen", () => {
  const m = entpackeMengen(INDEX);
  assert.equal(m.punkte.features.length, 1);
  const f = m.punkte.features[0];
  assert.deepEqual(f.geometry, { type: "Point", coordinates: [11.5, 48.1] });
  assert.deepEqual(f.properties, { k: "DTV", q: 0, z: 5, kfz: 61000, j: 2021, kl: "A", s: "A 9", id: "9001" });
  assert.deepEqual(punkteAlsGeojson(undefined, m.quellen), { type: "FeatureCollection", features: [] });
});

test("Zoom, ab dem alles zu sehen ist: oberste Stufe der Leiter", () => {
  assert.equal(zoomAlle(entpackeMengen(INDEX)), 8);
  assert.equal(zoomAlle(null), 0);
});

test("Modellwerte: an jedem Wert „Modellwert“, die Legende nennt die Quellen; Anteil mit Bezug", () => {
  setzeSprache("de");
  const modell = { name: "Hamburg (Verkehrsmengen 2019)", kennzahl: "DTV", svp_kennzahl: "DTVw",
    modell: "Modellwerte aus dem Verkehrsmodell der Stadt Hamburg …" };
  const gezaehlt = { name: "Bayern (SVZ 2021)", kennzahl: "DTV", modell: null, svp_kennzahl: null };
  assert.equal(istModell(modell), true);
  assert.equal(istModell(gezaehlt), false);
  assert.equal(istModell(undefined), false);
  assert.equal(kennzahlZeile({ k: "DTV", j: 2019 }, modell), "DTV 2019 · Modellwert");
  assert.equal(kennzahlZeile({ k: "DTV", j: 2021 }, gezaehlt), "DTV 2021");
  assert.deepEqual(modellQuellen({ quellen: [gezaehlt, modell] }), ["Hamburg (Verkehrsmengen 2019)"]);
  assert.deepEqual(modellQuellen(null), []);
  assert.deepEqual(werteZeilen({ kfz: 30000, svp: 7.5 }, modell)[1], ["Schwerverkehrsanteil (DTVw)", "7,5 %"]);
  assert.deepEqual(werteZeilen({ kfz: 30000, svp: 7.5 }, gezaehlt)[1], ["Schwerverkehrsanteil", "7,5 %"]);
  setzeSprache("en");
  assert.equal(kennzahlZeile({ k: "DTV", j: 2019 }, modell), "AADT 2019 · model value");
  setzeSprache("de");
});

test("Im Ausschnitt: Abschnitte grob über den Umriss der Quelle, Zählstellen genau, Verkehrsarten aus den Objekten", () => {
  const punkt = (lon, lat, p) => ({ type: "Feature", geometry: { type: "Point", coordinates: [lon, lat] }, properties: p });
  const m = {
    quellen: [{ linien: 10, bbox: [13.3, 52.4, 13.5, 52.6] }, { linien: 0, bbox: [5.9, 47.3, 15.0, 54.9] }],
    punkte: { features: [punkt(10.0, 53.55, { kfz: 61000, sv: 9000 })] },
  };
  assert.equal(mengenIn(m, [[13.35, 52.45], [13.45, 52.55]]), true); // Umriss einer Quelle mit Linien
  assert.equal(mengenIn(m, [[9.9, 53.5], [10.1, 53.6]]), true); // Zählstelle
  assert.equal(mengenIn(m, [[7.0, 50.0], [7.1, 50.1]]), false); // nur im Umriss einer Quelle ohne Linien
  assert.equal(mengenIn(null, [[7.0, 50.0], [7.1, 50.1]]), false);
  const linie = (p, coords) => ({ type: "Feature", geometry: { type: "LineString", coordinates: coords }, properties: p });
  const a = [[13.39, 52.50], [13.42, 52.53]];
  assert.deepEqual(mengenThemenIn([linie({ kfz: 25000 }, [[13.40, 52.52], [13.41, 52.52]])], a), { kfz: true, sv: false });
  assert.deepEqual(mengenThemenIn([linie({ kfz: 25000, sv: 2000 }, [[13.40, 52.52], [13.41, 52.52]])], a), { kfz: true, sv: true });
  assert.deepEqual(mengenThemenIn([linie({ kfz: 25000, sv: 2000 }, [[10.0, 53.5], [10.1, 53.5]])], a), { kfz: false, sv: false });
  assert.deepEqual(mengenThemenIn([punkt(13.40, 52.51, { svp: 7.5 })], a), { kfz: false, sv: false }); // nur ein Anteil
});
