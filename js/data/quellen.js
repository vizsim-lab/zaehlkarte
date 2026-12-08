// quellen.js — Quellen im Überblick (Panel „Quellen im Ausschnitt“, js/ui/quellen.js): je Zählart
// und Verkehrsart, welche Quelle wo und für welchen Zeitraum Zählungen hat. Gezeigt wird, was es
// gibt – gleich, welcher Zeitraum (Kurzzeitzählungen) oder Tag (Dauerzählstellen) gewählt ist; den
// markiert das Panel auf dem Zeitstrahl.
//
// REIN halten (kein DOM, kein window): tests/unit/quellen.test.js prüft es browserlos.
//
// Ebene einer Quelle (die Gruppen im Panel):
// - Bund: eine Quelle ohne eigenes Land (die BASt zählt in allen Ländern).
// - Kommune: genau eine Kommune der Datenlage nennt sie als ihre (`quellen` im Block der Zählart).
// - Land: alle übrigen – Quellen des Landes und Bündel mehrerer Kommunen (MobiData BW, VMZ
//   Niedersachsen).
import { hat } from "./modell.js";
import { DAUER_THEMEN, ort } from "./dauer.js";

export const EBENEN = ["bund", "land", "kommune"];

/** Je Quelle der Zählart (k | d) die Zahl der Kommunen der Datenlage, die sie als ihre nennen. */
export function kommunenJeQuelle(datenlage, familie) {
  const block = familie === "d" ? "dauer" : "kurzzeit";
  const n = new Map();
  for (const f of datenlage.features) {
    for (const q of f.properties[block]?.quellen ?? []) n.set(q, (n.get(q) ?? 0) + 1);
  }
  return n;
}

/** Ebene einer Quelle: ihr Land (null: Bund) und wie viele Kommunen sie nennen. */
export function ebeneVon(land, kommunen) {
  if (!land) return "bund";
  return kommunen === 1 ? "kommune" : "land";
}

/** Name ohne Zusatz in Klammern und der Zusatz: „Berlin (Rad-Zählstellen)“ -> Berlin, Rad-Zählstellen. */
function teile(name) {
  const kurz = ort({ name });
  const zusatz = /\((.*)\)\s*$/.exec(name)?.[1] ?? "";
  return { ort: kurz, zusatz };
}

/** Umriss [[West, Süd], [Ost, Nord]] von Stellen mit Lage (null ohne). */
export function umriss(stellen) {
  let w = Infinity; let s = Infinity; let o = -Infinity; let n = -Infinity;
  for (const x of stellen) {
    if (x.lon == null || x.lat == null) continue;
    w = Math.min(w, x.lon); s = Math.min(s, x.lat); o = Math.max(o, x.lon); n = Math.max(n, x.lat);
  }
  return Number.isFinite(w) ? [[w, s], [o, n]] : null;
}

const hatLage = (s) => s.lon != null && s.lat != null;

function sortiere(a, b) {
  return EBENEN.indexOf(a.ebene) - EBENEN.indexOf(b.ebene)
    || a.ort.localeCompare(b.ort, "de") || a.name.localeCompare(b.name, "de");
}

/**
 * Kurzzeitzählungen je Quelle (Verkehrsart `thema`, null: alle): ihre Stellen mit Lage und
 * Zählungen der Verkehrsart, Zählungen je Jahr, erstes und letztes Jahr. `quellen`: Einträge aus
 * manifest.json, `kommunen`: kommunenJeQuelle(datenlage, "k").
 */
export function vorratKurzzeit(daten, quellen, thema, kommunen) {
  const je = new Map();
  for (const s of daten.stellen) {
    if (!hatLage(s)) continue;
    let mit = 0;
    let x = je.get(s.quelle);
    for (const z of s.zaehlungen) {
      if (thema && !hat(z, thema)) continue;
      mit += 1;
      if (!x) {
        x = { stellen: [], jahre: {}, zaehlungen: 0 };
        je.set(s.quelle, x);
      }
      x.zaehlungen += 1;
      if (z.jahr != null) x.jahre[z.jahr] = (x.jahre[z.jahr] ?? 0) + 1;
    }
    if (mit) x.stellen.push(s);
  }
  return quellen.filter((q) => je.get(q.code)?.stellen.length).map((q) => {
    const x = je.get(q.code);
    const js = Object.keys(x.jahre).map(Number);
    return {
      familie: "k", code: q.code, name: q.name, ...teile(q.name), ebene: ebeneVon(q.land, kommunen.get(q.code) ?? 0),
      stellen: x.stellen, gesamt: x.stellen.length, umriss: umriss(x.stellen),
      zeit: { jahre: x.jahre, zaehlungen: x.zaehlungen, von: js.length ? Math.min(...js) : null, bis: js.length ? Math.max(...js) : null },
      meta: q,
    };
  }).sort(sortiere);
}

const frueher = (a, b) => (a == null || b < a ? b : a);
const spaeter = (a, b) => (a == null || b > a ? b : a);

/**
 * Dauerzählstellen je Quelle (Verkehrsart `thema`, null: alle Gruppen): ihre Stellen mit Lage und
 * einer Gruppe der Verkehrsart; der Zeitraum der Quelle in diesen Gruppen (`zeitraeume`) und bis
 * wann es davon nur Tageswerte der Quelle gibt (`tageswerte`, null ohne) – Tageswerte stehen nur
 * vor der ersten gezählten Stunde. `kommunen`: kommunenJeQuelle(datenlage, "d").
 */
export function vorratDauer(d, thema, kommunen) {
  const gruppen = thema ? DAUER_THEMEN[thema]?.gruppen ?? [] : d.gruppen;
  const je = new Map();
  for (const s of d.stellen) {
    if (!hatLage(s) || !s.gruppen.some((g) => gruppen.includes(g))) continue;
    if (!je.has(s.quelle)) je.set(s.quelle, []);
    je.get(s.quelle).push(s);
  }
  return d.quellenMeta.filter((q) => je.has(q.code)).map((q) => {
    const stellen = je.get(q.code);
    let von = null; let bis = null; let twBis = null;
    for (const g of gruppen) {
      const zr = q.zeitraeume?.[g];
      if (!zr) continue;
      von = frueher(von, zr[0]);
      bis = spaeter(bis, zr[1]);
      const tw = q.tageswerte?.[g];
      if (tw) twBis = spaeter(twBis, tw[1]);
    }
    return {
      familie: "d", code: q.code, name: q.name, ...teile(q.name), ebene: ebeneVon(q.land, kommunen.get(q.code) ?? 0),
      stellen, gesamt: stellen.length, umriss: umriss(stellen),
      zeit: { von: von ?? q.von, bis: bis ?? q.bis, twBis, standardtag: q.standardtag ?? null },
      meta: q,
    };
  }).sort(sortiere);
}

/** Liegt eine Stelle im Ausschnitt [[West, Süd], [Ost, Nord]]? */
export const liegtIn = (s, a) => s.lon >= a[0][0] && s.lon <= a[1][0] && s.lat >= a[0][1] && s.lat <= a[1][1];

/** Hat der Vorrat (vorratKurzzeit, vorratDauer) eine Stelle im Ausschnitt? Bricht beim ersten
 *  Treffer ab – für die Legende, die Chips mit Daten im Ausschnitt ganz leicht blau färbt. */
export const hatIn = (vorrat, a) => Boolean(vorrat?.some((q) => q.stellen.some((s) => liegtIn(s, a))));

/** Zeitachse [erstes, letztes Jahr] über Zeilen, mindestens drei Jahre breit; null ohne Zeilen. */
export function achseVon(zeilen) {
  const jahre = zeilen.flatMap((z) => [z.zeit.von, z.zeit.bis]).filter((x) => x != null)
    .map((x) => (typeof x === "number" ? x : Number(String(x).slice(0, 4))));
  if (!jahre.length) return null;
  let von = Math.min(...jahre);
  let bis = Math.max(...jahre);
  while (bis - von < 2) {
    von -= 1;
    if (bis - von < 2) bis += 1;
  }
  return [von, bis];
}

/**
 * Das Panel zu einem Ausschnitt ([[West, Süd], [Ost, Nord]], null: alle Quellen): je Quelle die
 * Stellen darin (`n`); `drin` die Quellen mit Stellen im Ausschnitt, `ausserhalb` die übrigen, je
 * nach Ebene und Name; `stellen` die Stellen im Ausschnitt; `achse` über die Zeilen von `drin`
 * (ohne solche über alle).
 */
export function imAusschnitt(vorrat, ausschnitt) {
  const zeilen = vorrat.map((q) => ({ ...q, n: ausschnitt ? q.stellen.filter((s) => liegtIn(s, ausschnitt)).length : q.gesamt }));
  const drin = zeilen.filter((z) => z.n > 0);
  const ausserhalb = zeilen.filter((z) => z.n === 0);
  return {
    drin, ausserhalb,
    stellen: drin.reduce((n, z) => n + z.n, 0),
    achse: achseVon(drin.length ? drin : zeilen),
  };
}

/** Entfernung in km zwischen zwei Punkten [lon, lat] (Großkreis). */
export function km(a, b) {
  const rad = Math.PI / 180;
  const dLat = (b[1] - a[1]) * rad;
  const dLon = (b[0] - a[0]) * rad;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a[1] * rad) * Math.cos(b[1] * rad) * Math.sin(dLon / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.min(1, Math.sqrt(h)));
}

/** Nächste Stelle zur Kartenmitte [lon, lat] über alle Quellen: { code, ort, km, lon, lat } oder null. */
export function naechste(vorrat, mitte) {
  let best = null;
  for (const q of vorrat) {
    for (const s of q.stellen) {
      const e = km(mitte, [s.lon, s.lat]);
      if (!best || e < best.km) best = { code: q.code, ort: q.ort, km: e, lon: s.lon, lat: s.lat };
    }
  }
  return best;
}
