// Quellen im Überblick (js/data/quellen.js): Ebene, Vorrat je Zählart und Verkehrsart, Ausschnitt,
// Zeitachse, nächste Stelle – mit kleinen synthetischen Daten.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  achseVon, ebeneVon, hatIn, imAusschnitt, km, kommunenJeQuelle, liegtIn, naechste, vorratDauer, vorratKurzzeit,
} from "../../js/data/quellen.js";

const kommune = (ags, kurzzeit, dauer) => ({ properties: { ags, kurzzeit, dauer } });
const DATENLAGE = {
  features: [
    kommune("08111000", { quellen: ["stadt"] }, { quellen: ["stadt_rad", "buendel"] }),
    kommune("08119", null, { quellen: ["buendel"] }),
    kommune("08119001", { quellen: [] }, null),
  ],
};

test("Ebene: ohne Land Bund, von genau einer Kommune genannt Kommune, sonst Land", () => {
  const k = kommunenJeQuelle(DATENLAGE, "k");
  const d = kommunenJeQuelle(DATENLAGE, "d");
  assert.equal(k.get("stadt"), 1);
  assert.equal(d.get("stadt_rad"), 1);
  assert.equal(d.get("buendel"), 2);
  assert.equal(ebeneVon(null, 0), "bund");
  assert.equal(ebeneVon("BW", d.get("stadt_rad")), "kommune");
  assert.equal(ebeneVon("BW", d.get("buendel")), "land"); // Bündel mehrerer Kommunen
  assert.equal(ebeneVon("BW", 0), "land"); // Quelle des Landes
});

// Kurzzeit: Bits wie GRUPPEN in modell.js (kfz 1, sv 2, rad 4, fuss 8)
const z = (g, jahr) => ({ g, jahr });
const DATEN = {
  stellen: [
    { quelle: "stadt", lon: 9.1, lat: 48.7, zaehlungen: [z(1, 2019), z(1, 2021), z(4, 2021)] },
    { quelle: "stadt", lon: 9.2, lat: 48.8, zaehlungen: [z(1, 2021)] },
    { quelle: "stadt", lon: null, lat: null, zaehlungen: [z(1, 2020)] }, // ohne Lage: nicht in der Karte
    { quelle: "land_k", lon: 8.0, lat: 50.0, zaehlungen: [z(4, 2015)] },
  ],
};
const MANIFEST = [
  { code: "stadt", name: "Stadt", land: "BW" },
  { code: "land_k", name: "Hessen (Videozählungen)", land: "HE" },
];

test("Kurzzeit: je Quelle Stellen mit Lage und Zählungen der Verkehrsart, Jahre, Ebene", () => {
  const kfz = vorratKurzzeit(DATEN, MANIFEST, "kfz", kommunenJeQuelle(DATENLAGE, "k"));
  assert.deepEqual(kfz.map((q) => q.code), ["stadt"]); // land_k zählt nur Rad
  const [stadt] = kfz;
  assert.equal(stadt.ebene, "kommune");
  assert.equal(stadt.gesamt, 2);
  assert.deepEqual(stadt.zeit.jahre, { 2019: 1, 2021: 2 });
  assert.deepEqual([stadt.zeit.von, stadt.zeit.bis, stadt.zeit.zaehlungen], [2019, 2021, 3]);
  assert.deepEqual(stadt.umriss, [[9.1, 48.7], [9.2, 48.8]]);
  const alle = vorratKurzzeit(DATEN, MANIFEST, null, kommunenJeQuelle(DATENLAGE, "k"));
  // Land vor Kommune; Name ohne Zusatz in Klammern, der Zusatz extra
  assert.deepEqual(alle.map((q) => [q.code, q.ebene, q.ort, q.zusatz]), [["land_k", "land", "Hessen", "Videozählungen"], ["stadt", "kommune", "Stadt", ""]]);
});

const D = {
  gruppen: ["kfz", "lkw", "sv", "rad", "fuss"],
  stellen: [
    { quelle: "bund", lon: 10.0, lat: 51.0, gruppen: ["kfz", "sv"] },
    { quelle: "bund", lon: 13.0, lat: 52.5, gruppen: ["kfz", "lkw"] },
    { quelle: "stadt_rad", lon: 9.15, lat: 48.75, gruppen: ["rad"] },
    { quelle: "buendel", lon: 9.3, lat: 48.9, gruppen: ["rad"] },
  ],
  quellenMeta: [
    { code: "stadt_rad", name: "Stadt (Rad-Zählstellen)", land: "BW", von: "2020-01-01", bis: "2026-11-30",
      zeitraeume: { rad: ["2020-01-01", "2026-11-30"] }, tageswerte: { rad: ["2020-01-01", "2023-12-31"] }, standardtag: "2026-11-26" },
    { code: "buendel", name: "Baden-Württemberg (Rad, MobiData BW)", land: "BW", von: "2013-01-01", bis: "2026-12-01",
      zeitraeume: { rad: ["2013-01-01", "2026-12-01"] }, tageswerte: {}, standardtag: "2026-12-01" },
    { code: "bund", name: "Bundesfernstraßen (Kfz, BASt)", land: null, von: "2023-01-01", bis: "2025-12-31",
      zeitraeume: { kfz: ["2023-01-01", "2025-12-31"], lkw: ["2023-01-01", "2025-06-30"], sv: ["2023-03-01", "2025-12-31"] },
      tageswerte: {}, standardtag: "2025-12-19" },
  ],
};

test("Dauer: Zeitraum der Quelle in den Gruppen der Verkehrsart, Tageswerte davor, Bund zuerst", () => {
  const n = kommunenJeQuelle(DATENLAGE, "d");
  const kfz = vorratDauer(D, "kfz", n);
  assert.deepEqual(kfz.map((q) => [q.code, q.ebene, q.gesamt]), [["bund", "bund", 2]]);
  assert.deepEqual(kfz[0].zeit, { von: "2023-01-01", bis: "2025-12-31", twBis: null, standardtag: "2025-12-19" });
  // Lkw/Schwerverkehr: beide Gruppen zusammen (je Stelle ihre Klasse)
  const sv = vorratDauer(D, "sv", n);
  assert.deepEqual([sv[0].zeit.von, sv[0].zeit.bis], ["2023-01-01", "2025-12-31"]);
  const rad = vorratDauer(D, "rad", n);
  assert.deepEqual(rad.map((q) => [q.code, q.ebene, q.ort]), [["buendel", "land", "Baden-Württemberg"], ["stadt_rad", "kommune", "Stadt"]]);
  assert.equal(rad[1].zeit.twBis, "2023-12-31");
  assert.equal(rad[1].zusatz, "Rad-Zählstellen");
});

test("Ausschnitt: Stellen je Quelle darin, Quellen außerhalb getrennt, Achse über die Zeilen darin", () => {
  const vorrat = vorratDauer(D, null, kommunenJeQuelle(DATENLAGE, "d"));
  const stuttgart = [[9.0, 48.6], [9.25, 48.85]];
  assert.equal(liegtIn({ lon: 9.15, lat: 48.75 }, stuttgart), true);
  assert.equal(liegtIn({ lon: 9.3, lat: 48.9 }, stuttgart), false);
  const a = imAusschnitt(vorrat, stuttgart);
  assert.deepEqual(a.drin.map((q) => [q.code, q.n]), [["stadt_rad", 1]]);
  assert.deepEqual(a.ausserhalb.map((q) => q.code), ["bund", "buendel"]);
  assert.equal(a.stellen, 1);
  assert.deepEqual(a.achse, [2020, 2026]);
  // ohne Ausschnitt: alle Quellen mit allen Stellen
  const alle = imAusschnitt(vorrat, null);
  assert.equal(alle.drin.length, 3);
  assert.equal(alle.stellen, 4);
  assert.deepEqual(alle.achse, [2013, 2026]);
  // nichts im Ausschnitt: Achse über alle
  const leer = imAusschnitt(vorrat, [[0, 0], [1, 1]]);
  assert.equal(leer.drin.length, 0);
  assert.deepEqual(leer.achse, [2013, 2026]);
});

test("Zeitachse mindestens drei Jahre breit, Jahre oder Tage", () => {
  assert.deepEqual(achseVon([{ zeit: { von: 2020, bis: 2020 } }]), [2019, 2021]);
  assert.deepEqual(achseVon([{ zeit: { von: "2026-08-01", bis: "2026-12-01" } }]), [2025, 2027]);
  assert.equal(achseVon([]), null);
});

test("Nächste Stelle zur Kartenmitte über alle Quellen, Entfernung in km", () => {
  assert.ok(Math.abs(km([13.405, 52.52], [11.576, 48.137]) - 504) < 3); // Berlin–München
  const vorrat = vorratDauer(D, null, kommunenJeQuelle(DATENLAGE, "d"));
  const n = naechste(vorrat, [9.0, 48.7]);
  assert.equal(n.code, "stadt_rad");
  assert.equal(n.ort, "Stadt");
  assert.ok(n.km > 10 && n.km < 13);
  assert.equal(naechste([], [9, 48]), null);
});

test("hatIn: eine Stelle im Ausschnitt genügt, ohne Vorrat nichts", () => {
  const vorrat = [{ stellen: [{ lon: 13.4, lat: 52.5 }] }, { stellen: [{ lon: 10.0, lat: 53.55 }] }];
  assert.equal(hatIn(vorrat, [[9.9, 53.5], [10.1, 53.6]]), true);
  assert.equal(hatIn(vorrat, [[5, 54], [6, 55]]), false);
  assert.equal(hatIn(null, [[5, 54], [6, 55]]), false);
});
