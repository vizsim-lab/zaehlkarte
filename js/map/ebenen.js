// ebenen.js — Quellen und Layer der Zählkarte: Zählstellen, gewählte Stelle, Datenlage.
//
// Farbe, Rand, Radius und Zeichenreihenfolge jedes Punkts rechnet js/data/modell.js
// (features) – der Stil liest sie nur aus (["get", …]). So bleibt die Logik browserlos testbar.
import { Popup } from "../lib/maplibre.js";
import { TAGE, formatiere, kennzahlText } from "../data/modell.js";
import { gruppenName, kennzahlTextDauer, tagtyp } from "../data/dauer.js";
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

/** Familie zeigen: k Kurzzeitzählungen | d Dauerzählstellen (immer nur eine Ebene). */
export function setzeFamilie(map, familie) {
  if (map.getLayer("stellen-kreis")) map.setLayoutProperty("stellen-kreis", "visibility", familie === "d" ? "none" : "visible");
  if (map.getLayer("dauer-kreis")) map.setLayoutProperty("dauer-kreis", "visibility", familie === "d" ? "visible" : "none");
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

/**
 * EIN Hover-Popup für Zählstellen, Dauerzählstellen und Datenlage (wie in der Unfallkarte) – nur
 * mit Maus: Auf Touch-Geräten (hover: none) käme es beim Antippen und bliebe neben dem Sheet
 * stehen, das dasselbe zeigt. `gibRand(punkt)`: verdeckte Ränder (js/ui/platz.js), damit MapLibre
 * das Kärtchen zur freien Seite verankert statt unter Seitenleiste oder Legende.
 */
export function bindeHover(map, { daten, manifest, datenlage, gibZustand, gibEintrag, gibDauer, gibRand = null }) {
  const popup = new Popup({ closeButton: false, closeOnClick: false, maxWidth: "280px", offset: 10 });
  const jeAgs = new Map(datenlage.features.map((f) => [f.properties.ags, f.properties]));
  const ebenen = ["stellen-kreis", "dauer-kreis", "datenlage-kreis"];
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
    if (f.layer.id === "dauer-kreis") {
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
