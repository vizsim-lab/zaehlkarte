// mengen.js — Familie Verkehrsmengen: der Kennwert der Quelle je Abschnitt oder Zählstelle –
// DTV (Mittel aller Tage), DTVw (Mittel der Werktage) oder das Mittel einzelner 24-Stunden-Zählungen,
// meist aus wenigen gezählten Tagen hochgerechnet. Daten: mengen/index.json (Quellen, Lizenzen und
// die Zählstellen als Tabelle) und die Vektorkacheln der Abschnitte mengen/mengen.pmtiles
// (pipeline/src/zaehlkarte/mengen/site.py).
//
// REIN halten (kein DOM, kein window): tests/unit/mengen.test.js prüft es browserlos. Der Stil
// der Ebenen (Farbe, Breite, Reihenfolge) entsteht hier als MapLibre-Ausdruck und wird in
// js/map/ebenen.js nur eingesetzt.
//
// Regeln (docs/KARTE.md, „Verkehrsmengen“): Die Zählkarte rechnet nichts davon selbst; die
// Kennzahl und das Jahr stehen bei jedem Wert; eine eigene Farbskala (Violett statt des Blaus der
// Zählungen), damit kein Kennwert neben einer gezählten Tagessumme auf derselben Skala steht.
// Fehlt ein Wert, steht „keine Angabe“ (grau) – nie 0. Modellwerte (Umlegungen eines
// Verkehrsmodells, `modell` an der Quelle; Hamburg 2019, Beschluss vom 08.12.2026) nur deutlich
// gekennzeichnet: in der Legende, an der Quelle, im Kärtchen und in der Seitenleiste jedes Werts.
import { t, zahl } from "../sprache/texte.js";
import { formatiere, stufenText } from "./modell.js";

/** Vertrag mit mengen/index.json (`version`, VERSION in pipeline/src/zaehlkarte/mengen/site.py). */
export const MENGEN_VERSION = 2;

// Farbstufen: eine Farbe (Violett, OKLCH-Farbton 310) von hell nach dunkel, als geordnete Rampe
// geprüft (Skill „dataviz“, validate_palette.js --ordinal gegen den Hintergrund rgb(242,243,240):
// Helligkeit monoton, sichtbare Abstände, die hellste Stufe mit 2,53:1 vom Hintergrund abgesetzt).
// Nicht Orange: Das Orange der Datenlage („Anfrage aussichtsreich“, #eb6834) läge mit ΔE 3 auf
// einer Stufe; Violett hält zu allen vier Farben der Datenlage ΔE ≥ 12 (OKLab ×100).
export const MENGEN_FARBEN = ["#b786db", "#9f5dcb", "#873ab5", "#692590", "#491966"];
export const MENGEN_GRAU = "#9ca3af";

// Klassengrenzen (4 Grenzen -> 5 Stufen) an den Quintilen der Abschnitte aller Quellen
// ausgerichtet (Bau vom 07.12.2026, 46.106 Abschnitte mit Kfz-Wert) und gerundet: Kfz
// 2.000 / 4.300 / 7.600 / 13.300, Schwerverkehr 80 / 170 / 310 / 590. Die Breite der Linie wächst
// zusätzlich mit dem Wert, damit sich die Autobahnen (Kfz bis über 150.000, Schwerverkehr bis über
// 20.000) in der obersten Stufe noch abheben.
export const MENGEN_STUFEN = {
  kfz: [2000, 4000, 8000, 15000],
  sv: [100, 200, 400, 800],
};

/** Ab welchem Zoom alle Abschnitte und Zählstellen zu sehen sind (oberste Stufe der Leiter). */
export const zoomAlle = (m) => Math.max(0, ...(m?.leiter ?? []).map(([, z]) => z));

// Themen der Karte (Chips): Kfz und Schwerverkehr – beim Schwerverkehr nennt jede Quelle, was sie
// zählt (`sv_name`, etwa „Lkw“); zusammengezählt oder umgerechnet wird nichts.
export const MENGEN_THEMEN = {
  kfz: { feld: "kfz", get name() { return t("gruppe.kfz"); } },
  sv: { feld: "sv", get name() { return t("gruppe.sv"); } },
};
export const KENNZAHLEN = ["DTV", "DTVw", "24h"];

const imAusschnitt = ([lon, lat], a) => lon >= a[0][0] && lon <= a[1][0] && lat >= a[0][1] && lat <= a[1][1];

/** Gibt es im Ausschnitt [[West, Süd], [Ost, Nord]] Verkehrsmengen? Ohne die Kacheln zu laden:
 *  Abschnitte grob über den Umriss ihrer Quelle (`bbox`), Zählstellen genau. Für die Legende. */
export function mengenIn(m, a) {
  if (!m) return false;
  const schneidet = (b) => b[0] <= a[1][0] && b[2] >= a[0][0] && b[1] <= a[1][1] && b[3] >= a[0][1];
  return m.quellen.some((q) => q.linien > 0 && q.bbox && schneidet(q.bbox))
    || m.punkte.features.some((f) => imAusschnitt(f.geometry.coordinates, a));
}

/** Welche Verkehrsarten (MENGEN_THEMEN) haben im Ausschnitt einen Wert? `objekte`: Abschnitte aus
 *  den geladenen Kacheln und Zählstellen (GeoJSON, Eigenschaften wie in den Kacheln) – ein
 *  Abschnitt zählt, wenn eine seiner Ecken im Ausschnitt liegt. */
export function mengenThemenIn(objekte, a) {
  const da = Object.fromEntries(Object.keys(MENGEN_THEMEN).map((th) => [th, false]));
  const ecken = (g) => (g.type === "Point" ? [g.coordinates] : g.type === "LineString" ? g.coordinates
    : g.type === "MultiLineString" ? g.coordinates.flat() : []);
  for (const f of objekte) {
    const offen = Object.entries(MENGEN_THEMEN).filter(([th, x]) => !da[th] && f.properties?.[x.feld] != null);
    if (!offen.length || !f.geometry || !ecken(f.geometry).some((p) => imAusschnitt(p, a))) continue;
    for (const [th] of offen) da[th] = true;
    if (Object.values(da).every(Boolean)) break;
  }
  return da;
}

/** mengen/index.json -> Quellen mit ihrer Nummer in den Daten (`q`), Code -> Quelle, und die
 *  Zählstellen als GeoJSON (Eigenschaften wie in den Kacheln, dazu `z`: ab welchem Zoom). */
export function entpackeMengen(index) {
  if (index.version !== MENGEN_VERSION) {
    throw new Error(`mengen/index.json: Version ${index.version}, erwartet ${MENGEN_VERSION}`);
  }
  const quellen = index.quellen.map((q, i) => ({ ...q, index: i }));
  return {
    punkte: punkteAlsGeojson(index.punkte, quellen),
    erzeugt: index.erzeugt,
    datei: index.datei,
    minzoom: index.minzoom,
    maxzoom: index.maxzoom,
    hinweise: index.hinweise ?? {},
    anzahl: index.anzahl,
    leiter: index.leiter ?? [],
    bbox: index.bbox,
    quellen,
    jeCode: new Map(quellen.map((q) => [q.code, q])),
  };
}

/** Tabelle `punkte` (felder, werte) -> FeatureCollection; fehlende Werte fehlen, `k` aus der Quelle. */
export function punkteAlsGeojson(tabelle, quellen) {
  const features = [];
  if (!tabelle) return { type: "FeatureCollection", features };
  const ix = Object.fromEntries(tabelle.felder.map((f, i) => [f, i]));
  for (const zeile of tabelle.werte) {
    const properties = { k: quellen[zeile[ix.q]]?.kennzahl };
    tabelle.felder.forEach((f, i) => {
      if (f !== "lon" && f !== "lat" && zeile[i] != null) properties[f] = zeile[i];
    });
    features.push({ type: "Feature", geometry: { type: "Point", coordinates: [zeile[ix.lon], zeile[ix.lat]] }, properties });
  }
  return { type: "FeatureCollection", features };
}

/** Thema im Stand der Karte (unbekannt: Kfz). */
export const themaIn = (thema) => (thema in MENGEN_THEMEN ? thema : "kfz");

/** Farbe je Objekt: Stufe des Werts, ohne Wert grau. */
export function farbe(thema) {
  const feld = MENGEN_THEMEN[themaIn(thema)].feld;
  const grenzen = MENGEN_STUFEN[themaIn(thema)];
  const stufen = ["step", ["get", feld], MENGEN_FARBEN[0]];
  grenzen.forEach((g, i) => stufen.push(g, MENGEN_FARBEN[i + 1]));
  return ["case", ["has", feld], stufen, MENGEN_GRAU];
}

/** Linienbreite: wächst mit dem Zoom und mit dem Wert (Kfz bis 100.000, Schwerverkehr bis
 *  15.000); ohne Wert dünn. */
export function breite(thema) {
  const feld = MENGEN_THEMEN[themaIn(thema)].feld;
  const oben = themaIn(thema) === "sv" ? 15000 : 100000;
  const faktor = ["case", ["has", feld],
    ["interpolate", ["linear"], ["get", feld], 0, 0.8, oben / 5, 1.5, oben, 2.6], 0.6];
  return ["interpolate", ["linear"], ["zoom"],
    5, ["*", 0.5, faktor], 9, ["*", 1.1, faktor], 13, ["*", 2.2, faktor], 16, ["*", 3.6, faktor]];
}

/** Zeichenreihenfolge: hohe Werte oben, ohne Wert ganz unten. */
export const reihenfolge = (thema) => ["coalesce", ["get", MENGEN_THEMEN[themaIn(thema)].feld], -1];

/** Legende: je Stufe Farbe und Text (hohe Werte oben), dazu „keine Angabe“. */
export function legendenZeilen(thema) {
  const zeilen = stufenText(MENGEN_STUFEN[themaIn(thema)], "menge")
    .map((name, i) => ({ farbe: MENGEN_FARBEN[i], name, stufe: i }))
    .reverse();
  zeilen.push({ farbe: MENGEN_GRAU, name: t("mengen.ohne_wert"), ohne: true });
  return zeilen;
}

/** Name der Kennzahl („DTV“), ausführlich („Mittel aller Tage eines Jahres …“). */
export const kennzahlName = (k) => t(`mengen.kennzahl.${k}`);
export const kennzahlErklaerung = (k) => t(`mengen.kennzahl.${k}_tip`);

/** Was die Quelle als Schwerverkehr zählt („Lkw“), sonst „Schwerverkehr“. */
export const svName = (q) => q?.sv_name ?? t("gruppe.sv");

/** Jahr eines Werts: der Zeitraum eines Mittels über mehrere Jahre, sonst das Jahr. */
export const jahrText = (p) => p.zr ?? (p.j != null ? String(p.j) : "");

/** Kennzahl und Jahr, etwa „DTV 2021“ oder „24-h-Mittel 2019–2023“. */
export const kennzahlMitJahr = (p) => [kennzahlName(p.k), jahrText(p)].filter(Boolean).join(" ");

/** Liefert die Quelle Modellwerte (`modell`: was modelliert ist und worauf es beruht)? */
export const istModell = (q) => Boolean(q?.modell);

/** Kennzahl und Jahr eines Werts, bei Modellwerten mit „Modellwert“, etwa „DTV 2019 · Modellwert“. */
export const kennzahlZeile = (p, q) => [kennzahlMitJahr(p), istModell(q) ? t("mengen.modellwert") : ""]
  .filter(Boolean).join(" · ");

/** Namen der Quellen mit Modellwerten – für den Hinweis in der Legende. */
export const modellQuellen = (m) => (m?.quellen ?? []).filter(istModell).map((q) => q.name);

/** Die Werte eines Objekts für Kärtchen und Seitenleiste: [Bezeichnung, Wert]. */
export function werteZeilen(p, q) {
  const z = [[t("gruppe.kfz"), p.kfz != null ? `${formatiere(p.kfz, "menge")} ${t("mengen.je_tag")}` : t("mengen.ohne_wert")]];
  if (p.sv != null) z.push([svName(q), `${formatiere(p.sv, "menge")} ${t("mengen.je_tag")}`]);
  // ein Anteil, der sich auf eine andere Kennzahl bezieht (Hamburg: Werktage), nennt sie
  else if (p.svp != null) z.push([q?.svp_kennzahl ? `${t("anteil.sv")} (${kennzahlName(q.svp_kennzahl)})` : t("anteil.sv"), `${zahl(p.svp)} %`]);
  return z;
}

/** Name eines Objekts: Name laut Quelle, sonst Straßennummer, sonst die Klasse. */
export function titel(p) {
  if (p.n && p.s && !p.n.includes(p.s)) return `${p.n} (${p.s})`;
  return p.n ?? p.s ?? t(`mengen.klasse.${p.kl ?? "G"}`);
}

/** Quellen, deren Kennzahl nicht der DTV aller Tage ist – für den Hinweis in der Legende. */
export function abweichendeKennzahlen(m) {
  const je = {};
  for (const q of m.quellen) {
    if (q.kennzahl !== "DTV") (je[q.kennzahl] ??= []).push(q.name);
  }
  return KENNZAHLEN.filter((k) => je[k]).map((k) => ({ kennzahl: k, quellen: je[k] }));
}

/** Zahl der Objekte (Abschnitte in den Kacheln und Zählstellen). */
export const anzahlObjekte = (m) => (m?.anzahl ? m.anzahl.linien + m.anzahl.punkte : 0);
