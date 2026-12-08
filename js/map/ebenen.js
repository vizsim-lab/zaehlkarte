// ebenen.js — Quellen und Layer der Zählkarte: Zählstellen, gewählte Stelle, Datenlage und die
// Verkehrsmengen (Vektorkacheln, erst beim ersten Umschalten).
//
// Farbe, Rand, Radius und Zeichenreihenfolge jedes Punkts rechnet js/data/modell.js
// (features) – der Stil liest sie nur aus (["get", …]). So bleibt die Logik browserlos testbar.
// Die Verkehrsmengen kommen als Kacheln (pmtiles://, Bibliothek „pmtiles“); ihren Stil (Farbe,
// Breite, Reihenfolge) rechnet js/data/mengen.js als Ausdruck.
import { Protocol } from "pmtiles";
import { Popup, addProtocol } from "../lib/maplibre.js";
import { TAGE, formatiere, kennzahlText } from "../data/modell.js";
import { gruppenName, kennzahlTextDauer, tagtyp } from "../data/dauer.js";
import { breite, farbe, kennzahlMitJahr, reihenfolge, titel, werteZeilen } from "../data/mengen.js";
import { KOMMUNE_KLASSEN, klasseVon } from "../data/kommune.js";
import { datum, lokal, t, wochentag, zahl } from "../sprache/texte.js";

const LEER = { type: "FeatureCollection", features: [] };
export const DATENLAGE_GRAU = "#9ca3af";
// Kommunen der Datenlage: eine Farbe je Klasse über beide Zählarten (js/data/kommune.js, klasseVon)
// – blau, sobald Zählungen einer Zählart in der Karte sind; die Zählarten im Einzelnen zeigt der
// Steckbrief (js/ui/kommune.js). Die Namen der Stände je Zählart kommen mit datenlage.json.
const FARBEN = { in_karte: "#2a78d6", offen: "#1baf7a", kandidat: "#eb6834", sonst: DATENLAGE_GRAU };
export const DATENLAGE_KLASSEN = KOMMUNE_KLASSEN.map((id) => ({ id, farbe: FARBEN[id], get name() { return t(`datenlage.klasse.${id}`); } }));

/** Name eines Stands in der Familie und der gewählten Sprache (datenlage.stand bzw. stand_en). */
export const standText = (datenlage, code, familie) =>
  lokal(datenlage, "stand")?.[familie === "d" ? "dauer" : "kurzzeit"]?.[code] ?? code;

const FARBE = ["match", ["get", "klasse"], ...DATENLAGE_KLASSEN.flatMap((k) => [k.id, k.farbe]), DATENLAGE_GRAU];
// Zeichenreihenfolge: Kommunen mit Zählungen in der Karte oben
const REIHENFOLGE = ["match", ["get", "klasse"], ...KOMMUNE_KLASSEN.flatMap((k, i) => [k, KOMMUNE_KLASSEN.length - i]), 0];

export function fuegeEbenenHinzu(map, datenlage) {
  // Klasse je Kommune über beide Zählarten (Farbe, Legende) – einmal beim Start
  for (const f of datenlage.features) f.properties.klasse = klasseVon(f.properties);
  map.addSource("stellen", { type: "geojson", data: LEER });
  map.addSource("dauer", { type: "geojson", data: LEER });
  map.addSource("auswahl", { type: "geojson", data: LEER });
  map.addSource("datenlage", { type: "geojson", data: datenlage });

  map.addLayer({
    id: "stellen-kreis",
    type: "circle",
    source: "stellen",
    layout: { "circle-sort-key": ["get", "o"] },
    paint: {
      "circle-color": ["get", "c"],
      "circle-radius": [
        "interpolate", ["exponential", 1.5], ["zoom"],
        5, ["*", ["get", "r"], 0.4],
        10, ["*", ["get", "r"], 0.9],
        13, ["*", ["get", "r"], 1.5],
        16, ["*", ["get", "r"], 2.6],
      ],
      "circle-stroke-color": ["get", "sc"],
      "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 5, 0.2, 11, 0.8, 14, 1.2],
    },
  });
  // Dauerzählstellen: dieselben Farben und Stufen, etwas größer und mit kräftigerem Rand; die
  // gewählte Familie zeigt immer nur eine der beiden Ebenen (setzeFamilie).
  map.addLayer({
    id: "dauer-kreis",
    type: "circle",
    source: "dauer",
    layout: { "circle-sort-key": ["get", "o"], visibility: "none" },
    paint: {
      "circle-color": ["get", "c"],
      "circle-radius": [
        "interpolate", ["exponential", 1.5], ["zoom"],
        5, ["*", ["get", "r"], 0.5],
        10, ["*", ["get", "r"], 1.0],
        13, ["*", ["get", "r"], 1.6],
        16, ["*", ["get", "r"], 2.6],
      ],
      "circle-stroke-color": ["get", "sc"],
      "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 5, 0.3, 11, 1, 14, 1.5],
    },
  });
  map.addLayer({
    id: "auswahl-ring",
    type: "circle",
    source: "auswahl",
    // nur Punkte: Ein Kreis-Layer zeichnet sonst jeden Knick eines gewählten Abschnitts der
    // Verkehrsmengen als Ring (die Linie markiert „auswahl-linie“)
    filter: ["==", ["geometry-type"], "Point"],
    paint: {
      "circle-color": "rgba(0,0,0,0)",
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 5, 6, 14, 13],
      "circle-stroke-color": "#111827",
      "circle-stroke-width": 2.5,
    },
  });
  map.addLayer({
    id: "datenlage-kreis",
    type: "circle",
    source: "datenlage",
    maxzoom: 10,
    layout: { "circle-sort-key": REIHENFOLGE },
    paint: {
      "circle-color": FARBE,
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 4, 4.5, 9, 9],
      "circle-stroke-color": "#ffffff",
      "circle-stroke-width": 1.5,
      "circle-opacity": ["interpolate", ["linear"], ["zoom"], 8.5, 1, 10, 0],
      "circle-stroke-opacity": ["interpolate", ["linear"], ["zoom"], 8.5, 1, 10, 0],
    },
  });
  map.addLayer({
    id: "datenlage-text",
    type: "symbol",
    source: "datenlage",
    minzoom: 5,
    maxzoom: 10,
    layout: {
      "text-field": ["get", "name"],
      "text-font": ["Noto Sans Regular"],
      "text-size": 11,
      "text-anchor": "top",
      "text-offset": [0, 0.9],
      "text-optional": true,
    },
    paint: { "text-color": "#374151", "text-halo-color": "#ffffff", "text-halo-width": 1.3 },
  });
}

export function setzeStellen(map, featureCollection) {
  map.getSource("stellen")?.setData(featureCollection);
}

export function setzeDauer(map, featureCollection) {
  map.getSource("dauer")?.setData(featureCollection);
}

export const MENGEN_EBENEN = ["mengen-punkte", "mengen-linien"];
let mitPmtiles = false;

/** Verkehrsmengen: Kacheln (pmtiles://`url`) und ihre Ebenen – einmal, beim ersten Umschalten.
 *  Unter den Zählstellen, damit die Auswahl und die Kommunen darüber liegen. */
export function fuegeMengenHinzu(map, url, punkte) {
  if (map.getSource("mengen")) return;
  if (!mitPmtiles) {
    addProtocol("pmtiles", new Protocol().tile);
    mitPmtiles = true;
  }
  map.addSource("mengen", { type: "vector", url: `pmtiles://${url}` });
  // Zählstellen ohne Kacheln: aus der Tabelle in mengen/index.json
  map.addSource("mengen-punkte", { type: "geojson", data: punkte ?? LEER });
  const vor = map.getLayer("stellen-kreis") ? "stellen-kreis" : undefined;
  map.addLayer({
    id: "mengen-linien",
    type: "line",
    source: "mengen",
    "source-layer": "linien",
    layout: { "line-cap": "round", "line-join": "round", "line-sort-key": reihenfolge("kfz"), visibility: "none" },
    paint: { "line-color": farbe("kfz"), "line-width": breite("kfz") },
  }, vor);
  map.addLayer({
    id: "mengen-punkte",
    type: "circle",
    source: "mengen-punkte",
    // wie die Abschnitte in den Kacheln: bei kleinem Maßstab nur das Hauptnetz (`z` je Punkt)
    filter: [">=", ["zoom"], ["get", "z"]],
    layout: { "circle-sort-key": reihenfolge("kfz"), visibility: "none" },
    paint: {
      "circle-color": farbe("kfz"),
      // klein bei kleinem Maßstab (sonst überdecken die Punkte der BASt das Netz), ohne Rand
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 5, 1.4, 8, 2.4, 11, 4, 14, 6, 16, 8],
      "circle-stroke-color": "#ffffff",
      "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 7, 0, 9, 0.8, 14, 1.5],
    },
  }, vor);
  map.addLayer({
    id: "auswahl-linie",
    type: "line",
    source: "auswahl",
    filter: ["!=", ["geometry-type"], "Point"],
    layout: { "line-cap": "round", "line-join": "round" },
    paint: { "line-color": "#111827", "line-width": ["interpolate", ["linear"], ["zoom"], 5, 3, 14, 7], "line-opacity": 0.35 },
  }, vor);
}

/** Verkehrsmengen: Verkehrsart (kfz | sv) für Farbe, Breite und Reihenfolge. */
export function setzeMengenThema(map, thema) {
  if (!map.getLayer("mengen-linien")) return;
  map.setPaintProperty("mengen-linien", "line-color", farbe(thema));
  map.setPaintProperty("mengen-linien", "line-width", breite(thema));
  map.setLayoutProperty("mengen-linien", "line-sort-key", reihenfolge(thema));
  map.setPaintProperty("mengen-punkte", "circle-color", farbe(thema));
  map.setLayoutProperty("mengen-punkte", "circle-sort-key", reihenfolge(thema));
}

/** Familie zeigen: k Kurzzeitzählungen | d Dauerzählstellen | v Verkehrsmengen (immer nur eine). */
export function setzeFamilie(map, familie) {
  const sichtbar = { "stellen-kreis": familie === "k", "dauer-kreis": familie === "d" };
  for (const id of MENGEN_EBENEN) sichtbar[id] = familie === "v";
  for (const [id, an] of Object.entries(sichtbar)) {
    if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", an ? "visible" : "none");
  }
}

/** Gewählter Abschnitt der Verkehrsmengen (Form aus der Kachel) – oder nichts. */
export function setzeAuswahlForm(map, geometrie) {
  map.getSource("auswahl")?.setData(geometrie
    ? { type: "FeatureCollection", features: [{ type: "Feature", geometry: geometrie, properties: {} }] }
    : LEER);
}

export function setzeAuswahl(map, stelle) {
  map.getSource("auswahl")?.setData(stelle
    ? { type: "FeatureCollection", features: [{ type: "Feature", geometry: { type: "Point", coordinates: [stelle.lon, stelle.lat] }, properties: {} }] }
    : LEER);
}

/**
 * Stellen einer Quelle hervorheben (Maus über ihrer Zeile im Panel „Quellen im Ausschnitt“): die
 * übrigen Stellen werden blass – Farbe und Größe bleiben, die Farbe ist der Zählwert. null: alle wie
 * gewohnt. Die Quelle steht in jedem Punkt (`q`, features in js/data/modell.js bzw. dauer.js).
 */
export function hebeHervor(map, code) {
  const deckkraft = code ? ["case", ["==", ["get", "q"], code], 1, 0.12] : 1;
  for (const id of ["stellen-kreis", "dauer-kreis"]) {
    if (!map.getLayer(id)) continue;
    map.setPaintProperty(id, "circle-opacity", deckkraft);
    map.setPaintProperty(id, "circle-stroke-opacity", deckkraft);
  }
}

/** Ebene Datenlage: sichtbar oder nicht – alle Kommunen, gleich welche Zählart gewählt ist. */
export function setzeDatenlage(map, sichtbar) {
  for (const id of ["datenlage-kreis", "datenlage-text"]) {
    if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", sichtbar ? "visible" : "none");
  }
}

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

/** Kärtchen eines Abschnitts der Verkehrsmengen: Quelle, Name, Wert mit Kennzahl und Jahr. */
function mengenHtml(p, m) {
  const q = m?.quellen[p.q];
  const [kfz, ...weitere] = werteZeilen(p, q);
  return `<div class="pop-eyebrow">${esc(t("hover.mengen", { quelle: q?.name ?? "" }))}</div>
    <div class="pop-title" lang="de">${esc(titel(p))}</div>
    <div class="pop-hero">${esc(kfz[1])}</div>
    <div class="pop-meta">${esc(kennzahlMitJahr(p))}</div>
    ${weitere.map(([k, v]) => `<div class="pop-meta">${esc(k)}: ${esc(v)}</div>`).join("")}
    ${p.h ? `<div class="pop-meta">${esc(t(`mengen.h.${p.h}`))}</div>` : ""}
    <div class="pop-pinhint">${esc(t("hover.mengen_details"))}</div>`;
}

/**
 * EIN Hover-Popup für Zählstellen, Dauerzählstellen und Datenlage (wie in der Unfallkarte) – nur
 * mit Maus: Auf Touch-Geräten (hover: none) käme es beim Antippen und bliebe neben dem Sheet
 * stehen, das dasselbe zeigt. `gibRand(punkt)`: verdeckte Ränder (js/ui/platz.js), damit MapLibre
 * das Kärtchen zur freien Seite verankert statt unter Seitenleiste oder Legende.
 */
export function bindeHover(map, { daten, manifest, datenlage, gibZustand, gibEintrag, gibDauer, gibMengen = () => null, gibRand = null }) {
  const popup = new Popup({ closeButton: false, closeOnClick: false, maxWidth: "280px", offset: 10 });
  const jeAgs = new Map(datenlage.features.map((f) => [f.properties.ags, f.properties]));
  const ebenen = ["stellen-kreis", "dauer-kreis", ...MENGEN_EBENEN, "datenlage-kreis"];
  const ohneHover = window.matchMedia("(hover: none)");
  map.on("mousemove", (e) => {
    if (ohneHover.matches) return;
    const f = map.queryRenderedFeatures(e.point, { layers: ebenen.filter((id) => map.getLayer(id)) })[0];
    if (!f) {
      popup.remove();
      map.getCanvas().style.cursor = "";
      return;
    }
    map.getCanvas().style.cursor = "pointer";
    let html;
    if (MENGEN_EBENEN.includes(f.layer.id)) {
      html = mengenHtml(f.properties, gibMengen());
    } else if (f.layer.id === "dauer-kreis") {
      // Tag und Gruppe je Eintrag: im Standard der jüngste Schultag der Stelle, sonst der gewählte;
      // die Gruppe ist die Klasse der Stelle (bei Lkw/Schwerverkehr je Stadt eine andere)
      const { d, juengster, eintrag } = gibDauer();
      const s = d.stellen[f.properties.i];
      const e = eintrag(s.index);
      const q = d.quellenMeta.find((x) => x.code === s.quelle);
      const tag = e?.tag ?? null;
      const hero = e?.wert != null
        ? `<div class="pop-hero">${formatiere(e.wert, "menge")}</div><div class="pop-meta">${esc(kennzahlTextDauer(gruppenName(e.gruppe), `${wochentag(tag)} ${datum(tag)}`, e.tw))}</div>`
        : `<div class="pop-meta">${esc(t(juengster ? "dauer.nicht_j" : "dauer.nicht"))}${tag ? ` · ${esc(datum(tag))}` : ""}</div>`;
      html = `<div class="pop-eyebrow">${esc(t("hover.dauer", { quelle: q?.name ?? s.quelle }))}</div>
        <div class="pop-title">${esc(s.name)}</div>
        ${s.richtung ? `<div class="pop-meta" lang="de">${esc(s.richtung)}</div>` : ""}${hero}
        ${tag ? `<div class="pop-meta">${esc(TAGE[tagtyp(d, q?.land, tag)])}</div>` : ""}
        <div class="pop-pinhint">${esc(t("hover.dauer_details"))}</div>`;
    } else if (f.layer.id === "datenlage-kreis") {
      // die Eigenschaften aus datenlage.json (in der Kartenquelle sind Objekte zu Text geworden)
      const p = jeAgs.get(f.properties.ags) ?? f.properties;
      const zeilen = [["k", p.kurzzeit], ["d", p.dauer]].filter(([, b]) => b).map(([fam, b]) =>
        `<div class="pop-meta">${esc(t(fam === "d" ? "familie.d" : "familie.k"))}: ${esc(standText(datenlage, b.stand, fam))}</div>`);
      html = `<div class="pop-eyebrow">${esc(t("hover.kommune", { land: p.land ?? "" }))}</div>
        <div class="pop-title">${esc(p.name)}</div>${zeilen.join("")}
        <div class="pinhint pop-pinhint">${esc(t("hover.kommune_klick"))}</div>`;
    } else {
      const z = gibZustand();
      const s = daten.stellen[f.properties.i];
      const eintrag = gibEintrag(s.index);
      const modus = z.modus[z.thema];
      const zeile = eintrag
        ? `<div class="pop-hero">${formatiere(eintrag.wert, modus)}</div>
          <div class="pop-meta">${esc(kennzahlText(z.thema, modus, z.art))}</div>`
        : "";
      const tag = eintrag?.z?.datum ? datum(eintrag.z.datum) : "";
      html = `<div class="pop-eyebrow">${esc(manifest.quellen.find((q) => q.code === s.quelle)?.name ?? s.quelle)}</div>
        <div class="pop-title">${esc(s.name)}</div>${zeile}
        <div class="pop-meta">${esc(tag)}${eintrag?.z ? ` · ${esc(TAGE[eintrag.z.tag ?? "u"])}` : ""}${s.zaehlungen.length > 1 ? ` · ${esc(t("hover.mehrere", { n: zahl(s.zaehlungen.length) }))}` : ""}</div>
        <div class="pop-pinhint">${esc(t("hover.details"))}</div>`;
    }
    if (gibRand) popup.setPadding(gibRand(e.point));
    popup.setLngLat(e.lngLat).setHTML(html).addTo(map);
  });
  map.getCanvas().addEventListener("mouseleave", () => popup.remove());
  return popup;
}
