// laden.js — Kartendaten holen: manifest.json und index.json beim Start, details/NN.json erst
// beim Klick auf eine Stelle (je Stelle eine Datei, siehe pipeline/src/zaehlkarte/site.py).
// Dauerzählstellen (pipeline/src/zaehlkarte/dauer/site.py): dauer/index.json erst beim
// Umschalten, dauer/tage/JJJJ_GRUPPE.json je Jahr des gewählten Tags und Gruppe des Themas,
// dauer/NN.json beim Klick.
// Verkehrsmengen (pipeline/src/zaehlkarte/mengen/site.py): mengen/index.json beim Umschalten, die
// Kacheln mengen/mengen.pmtiles liest MapLibre selbst (Protokoll pmtiles://, js/map/ebenen.js).

import { jahrAusTeilen, tageDateien } from "./dauer.js";

const BASIS = "./data/";
const cache = new Map();

async function json(pfad) {
  const r = await fetch(BASIS + pfad);
  if (!r.ok) throw new Error(`${pfad}: HTTP ${r.status}`);
  return r.json();
}

export async function ladeStart() {
  const manifest = await json("manifest.json");
  const [index, datenlage] = await Promise.all([
    json(manifest.dateien.index),
    json(manifest.dateien.datenlage),
  ]);
  // datenlage.json (Version 2) bringt den Stand je Familie flach mit (`stand_k`, `stand_d`, nur wo
  // die Familie einen Eintrag hat) – die Ebene filtert und färbt danach
  return { manifest, index, datenlage };
}

/** Details einer Chunk-Datei (zwischengespeichert). */
export function ladeDetails(manifest, chunk) {
  if (!cache.has(chunk)) {
    const p = json(manifest.dateien.details.replace("{n}", String(chunk))).catch((e) => {
      cache.delete(chunk);
      throw e;
    });
    cache.set(chunk, p);
  }
  return cache.get(chunk);
}

/** Gibt es Dauerzählstellen? Nur ein HEAD auf dauer/index.json – geladen wird erst beim Umschalten. */
export async function gibtDauer() {
  try {
    return (await fetch(`${BASIS}dauer/index.json`, { method: "HEAD" })).ok;
  } catch {
    return false;
  }
}

/** Eine Datei der Dauerzählstellen (Pfad relativ zu data/, zwischengespeichert). */
export function ladeDauer(pfad = "dauer/index.json") {
  const schluessel = `dauer:${pfad}`;
  if (!cache.has(schluessel)) {
    cache.set(schluessel, json(pfad).catch((e) => {
      cache.delete(schluessel);
      throw e;
    }));
  }
  return cache.get(schluessel);
}

/** Ein Jahr der Dauerzählstellen, nur `gruppen` (je Gruppe eine Datei, zwischengespeichert). */
export async function ladeDauerJahr(d, jahr, gruppen) {
  const dateien = tageDateien(d, jahr, gruppen);
  const teile = await Promise.all(dateien.map((x) => ladeDauer(x.pfad)));
  return jahrAusTeilen(jahr, teile);
}

/** Gibt es Verkehrsmengen? Nur ein HEAD auf mengen/index.json – geladen wird beim Umschalten. */
export async function gibtMengen() {
  try {
    return (await fetch(`${BASIS}mengen/index.json`, { method: "HEAD" })).ok;
  } catch {
    return false;
  }
}

/** mengen/index.json (zwischengespeichert). */
export function ladeMengen() {
  const schluessel = "mengen:index";
  if (!cache.has(schluessel)) {
    cache.set(schluessel, json("mengen/index.json").catch((e) => {
      cache.delete(schluessel);
      throw e;
    }));
  }
  return cache.get(schluessel);
}

/** Absolute URL einer Datei der Verkehrsmengen (für das Protokoll pmtiles://). */
export const mengenUrl = (datei) => new URL(`${BASIS}mengen/${datei}`, location.href).href;
