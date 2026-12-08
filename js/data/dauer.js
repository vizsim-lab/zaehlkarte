// dauer.js — Familie Dauerzählstellen: Stellen, Tagessummen (je Stelle am jüngsten Schultag oder
// alle am gewählten Tag), Themen und Klassen, CSV.
//
// REIN halten (kein DOM, kein window): tests/unit/dauer.test.js prüft es browserlos.
// Daten aus public/data/dauer/ (pipeline/src/zaehlkarte/dauer/site.py): index.json beim
// Umschalten (darin je Stelle der jüngste vollständig gezählte Schultag), tage/JJJJ_GRUPPE.json
// erst, wenn ein Tag gewählt ist – nur die Gruppen des gezeigten Themas (der CSV-Export holt alle),
// NN.json erst beim Klick.
//
// Eine Tagessumme gibt es nur, wenn jede Stunde des Tages gezählt ist – null heißt „nicht
// vollständig gezählt“, nie 0. Keine Mittelwerte, keine Hochrechnung: gezeigt wird ein Tag.
// Liefert eine Quelle für eine Stelle nur Tageswerte, steht ihr Tageswert da (`tageswerte_bis`:
// bis zu diesem Tag ist ein Wert der Tageswert der Quelle, ob jede Stunde gezählt ist, lässt sich
// nicht prüfen; danach die Summe der Stunden).
import { datum, sprache, t } from "../sprache/texte.js";
import { STUFENFARBEN, stufe } from "./modell.js";

/** Vertrag mit dauer/index.json (`version`, VERSION in pipeline/src/zaehlkarte/dauer/site.py).
 *  6: Land je Stelle (`land`) – eine Quelle des Bundes (BASt) hat Stellen in allen Ländern. */
export const DAUER_VERSION = 6;

// Gruppen, wie die Quellen sie zählen – in den Daten nie ineinander gemischt: Berlins und
// Ettlingens „Lkw“ und Hamburgs „Schwerverkehr“ sind je eine Klasse des Detektors, keine der
// Schwerverkehr der Kurzzeitzählungen. Welche es gibt, steht in dauer/index.json (`gruppen`,
// Bits der Stellen).
export const DAUER_GRUPPEN = ["kfz", "lkw", "sv", "rad", "fuss"];
const GRUPPEN_TEXTE = { kfz: "gruppe.kfz", lkw: "gruppe.lkw", sv: "gruppe.sv_detektor", rad: "gruppe.rad", fuss: "gruppe.fuss" };
/** Name einer Gruppe der Daten („Lkw (Detektor)“). */
export const gruppenName = (g) => (GRUPPEN_TEXTE[g] ? t(GRUPPEN_TEXTE[g]) : g);

// Themen der Karte (die Chips) und die Gruppen, die jedes zeigt. Lkw und Schwerverkehr stehen
// unter einem Chip: jede Stelle zeigt die Klasse ihres Detektors und nennt sie, zusammengezählt
// oder umgerechnet wird nichts (hätte eine Stelle beide Klassen, zeigte die Karte die erste).
export const DAUER_THEMEN = {
  kfz: { gruppen: ["kfz"], get name() { return t("gruppe.kfz"); } },
  sv: { gruppen: ["lkw", "sv"], get name() { return t("gruppe.schwer"); } },
  rad: { gruppen: ["rad"], get name() { return t("gruppe.rad"); } },
  fuss: { gruppen: ["fuss"], get name() { return t("gruppe.fuss"); } },
};
/** Thema einer Gruppe (lkw -> sv) – so gelten auch alte Links mit t=lkw.menge. */
export const themaVon = (g) => Object.keys(DAUER_THEMEN).find((k) => DAUER_THEMEN[k].gruppen.includes(g)) ?? g;
/** Gruppe, die eine Stelle im Thema zeigt (null: die Stelle zählt keine seiner Gruppen). */
export const gruppeFuer = (s, thema) => DAUER_THEMEN[thema]?.gruppen.find((g) => s.gruppen.includes(g)) ?? null;
/** Hat die Daten eine Gruppe des Themas? */
export const hatThema = (d, thema) => DAUER_THEMEN[thema]?.gruppen.some((g) => d.gruppen.includes(g)) ?? false;

// Klassengrenzen der Tagessummen je Thema (4 Grenzen -> 5 Stufen), an den Quintilen der
// Quellen ausgerichtet (Bericht von `zaehlkarte dauer site`, November 2026):
// Kfz Berlin 6.350 / 9.760 / 12.820 / 16.820, Hamburg 5.000 / 8.140 / 11.950 / 18.190;
// Lkw Berlin 190 / 360 / 590 / 990, Schwerverkehr Hamburg 170 / 350 / 600 / 990 – eine Skala für
// beide Klassen (nur die Farbstufen; die Werte bleiben je Klasse, wie die Quelle sie zählt);
// Rad Hamburg 360 / 660 / 1.100 / 1.950; seit den Rad-Zählstellen (Berlin, Münster, Aachen,
// München, MobiData BW) die Quintile der jüngsten Schultage aller 578 Rad-Stellen
// 330 / 720 / 1.290 / 2.460 (je Stufe 18–21 % der Stellen); mit der zweiten Runde (Würzburg,
// Rhein-Kreis Neuss, Dortmund, Essen, Leipzig, Rostock, Bochum) 642 Stellen: 330 / 720 / 1.290 /
// 2.420, mit Bonn und Düsseldorf 675 Stellen: 330 / 700 / 1.250 / 2.330 – die Stufen bleiben (je
// Stufe 18–22 %). Fuß (seit November 2026: Augsburg, Annastraße; Bochum, fünf Trassen und
// Straßen): zu wenige Stellen für Quintile, und zwei Welten – Fußgängerzone (Annastraße: Median
// 17.600, Quintile 10.090 / 16.160 / 18.900 / 22.690) und Rad- und Fußwege (Bochum: Median 250,
// Quintile 160 / 220 / 300 / 460). Die Stufen trennen beide: 250 / 1.000 / 5.000 / 15.000.
export const DAUER_STUFEN = {
  kfz: [6000, 10000, 13000, 17000],
  sv: [200, 350, 600, 1000],
  rad: [350, 700, 1300, 2500],
  fuss: [250, 1000, 5000, 15000],
};

const TAG_MS = 86_400_000;
/** "2025-06-26" -> Tage seit 1970-01-01 (UTC, ohne Zeitzone). */
export const tagNr = (iso) => Date.UTC(Number(iso.slice(0, 4)), Number(iso.slice(5, 7)) - 1, Number(iso.slice(8, 10))) / TAG_MS;
export const isoAus = (nr) => new Date(nr * TAG_MS).toISOString().slice(0, 10);
export const tageZwischen = (von, bis) => tagNr(bis) - tagNr(von);
export const plusTage = (iso, n) => isoAus(tagNr(iso) + n);
const gueltigesDatum = (iso) => /^\d{4}-\d{2}-\d{2}$/.test(iso ?? "") && isoAus(tagNr(iso)) === iso;

/** index.json -> { stellen (Objekte), quellen (Codes), quellenMeta, … } */
export function entpackeDauer(index) {
  const f = index.stellen.felder;
  const gruppen = index.gruppen ?? ["kfz"];
  const landDerQuelle = new Map(index.quellen.map((q) => [q.code, q.land]));
  const stellen = index.stellen.werte.map((r, i) => {
    const s = Object.fromEntries(f.map((k, j) => [k, r[j]]));
    return { ...s, land: s.land ?? landDerQuelle.get(s.quelle) ?? null, index: i, gruppen: gruppen.filter((_, b) => (s.g & (1 << b)) !== 0) };
  });
  // Länder je Quelle: ihr eigenes, bei einer Quelle des Bundes die Länder ihrer Stellen
  const laender = new Map(index.quellen.map((q) => [q.code, new Set(q.land ? [q.land] : [])]));
  for (const s of stellen) if (s.land) laender.get(s.quelle)?.add(s.land);
  return {
    ...index,
    stellen,
    quellen: index.quellen.map((q) => q.code),
    quellenMeta: index.quellen.map((q) => ({ ...q, laender: [...(laender.get(q.code) ?? [])].sort() })),
    // Zeitraum je Quelle und Gruppe: Hamburg zählt Schwerverkehr länger als Kfz (Stunden der
    // Quelle verfallen nach zwei Monaten) – außerhalb fehlt die Gruppe, statt „nicht vollständig“
    zeitraeume: new Map(index.quellen.map((q) => [q.code, q.zeitraeume ?? {}])),
    jeId: new Map(stellen.map((s) => [s.id, s])),
  };
}

/** Gewählter Tag innerhalb des Zeitraums; ungültig oder außerhalb -> Standardtag der Daten. */
export function tagImZeitraum(d, iso) {
  if (!gueltigesDatum(iso)) return d.standardtag ?? d.bis;
  if (iso < d.von) return d.von;
  if (iso > d.bis) return d.bis;
  return iso;
}

/** Tagtyp am Tag (s Schultag, f Ferien, h Feiertag, w Wochenende, u unbekannt). */
export function tagtyp(d, land, iso) {
  const k = d.kalender?.[land];
  return (k && k[tageZwischen(d.von, iso)]) || "u";
}

export const hatGruppe = (s, g) => s.gruppen.includes(g);

/**
 * Stellen derselben Quelle am selben Punkt, die Stelle selbst eingeschlossen (Ettlingen: alle
 * Fahrtrichtungen eines Sensors haben eine Lage). In der Karte liegen sie übereinander – die
 * Seitenleiste schaltet zwischen ihnen um. Nur eine Stelle -> [stelle].
 */
export function amSelbenPunkt(d, stelle) {
  return d.stellen.filter((s) => s.quelle === stelle.quelle && s.lon === stelle.lon && s.lat === stelle.lat);
}

/** Thema, das die Karte zeigt: das gewählte, wenn es in den Daten vorkommt, sonst das der ersten Gruppe. */
export function themaIn(d, thema) {
  const th = themaVon(thema);
  return hatThema(d, th) ? th : themaVon(d.gruppen[0]);
}

/** Ortsname einer Quelle: „Hamburg (Kfz, Wärmebildkameras)“ -> „Hamburg“. */
/** Ort einer Quelle: ihr Name ohne den Zusatz in Klammern („Berlin (Rad-Zählstellen)“ -> „Berlin“). */
export const ort = (q) => q.name.replace(/\s*\(.*\)\s*$/, "");

/**
 * Themen mit mehreren Klassen (Lkw/Schwerverkehr): je Gruppe der Daten die Orte, deren Quellen
 * sie zählen – [{ gruppe, orte }] für den Hinweis in der Legende; sonst [].
 */
export function klassenDerQuellen(d, thema) {
  const gruppen = DAUER_THEMEN[thema]?.gruppen ?? [];
  if (gruppen.length < 2) return [];
  return gruppen.filter((g) => d.gruppen.includes(g)).map((g) => ({
    gruppe: g,
    orte: [...new Set(d.quellenMeta.filter((q) => (q.gruppen ?? d.gruppen).includes(g)).map(ort))],
  })).filter((x) => x.orte.length);
}

/**
 * Verkehrsart für den Blick auf eine Kommune („hinzoomen“ in der Datenlage): das gewählte Thema,
 * wenn die Quellen der Kommune es zählen, sonst das ihrer ersten Gruppe – Leipzig und Essen zählen
 * nur Rad, mit Kfz gewählt bliebe die Karte dort leer. Die Quellen nennt die Datenlage
 * (`dauer.quellen` je Kommune, auch Bündel wie MobiData BW); ohne Quellen bleibt das Thema.
 */
export function themaFuerKommune(d, quellen, thema) {
  const gruppen = d.quellenMeta.filter((q) => quellen?.includes(q.code)).flatMap((q) => q.gruppen ?? d.gruppen);
  if (!gruppen.length) return thema;
  return gruppen.some((g) => themaVon(g) === thema) ? thema : themaVon(gruppen[0]);
}

/**
 * Quellen, die das Thema zählen, aber am Tag keine Werte haben (ihr Zeitraum für die Gruppe
 * endet vorher oder beginnt später): [{ quelle, von, bis, sprung }] – `sprung` ist der
 * Standardtag der Quelle, liegt er außerhalb, das Ende ihres Zeitraums.
 */
export function quellenOhneTag(d, thema, iso) {
  const out = [];
  for (const q of d.quellenMeta) {
    const g = (DAUER_THEMEN[thema]?.gruppen ?? []).find((x) => (q.gruppen ?? d.gruppen).includes(x));
    if (!g) continue;
    const [von, bis] = q.zeitraeume?.[g] ?? [q.von, q.bis];
    if (iso >= von && iso <= bis) continue;
    const sprung = q.standardtag && q.standardtag >= von && q.standardtag <= bis ? q.standardtag : bis;
    out.push({ quelle: q, von, bis, sprung });
  }
  return out;
}

/** Tagtyp je Land der Quellen, die den Tag abdecken: [{ land, typ }] (gleiche Typen zusammen);
 *  eine Quelle des Bundes bringt die Länder ihrer Stellen mit. */
export function tagtypen(d, iso) {
  const aktiv = d.quellenMeta.filter((q) => q.von <= iso && iso <= q.bis);
  const laender = [...new Set(aktiv.flatMap((q) => q.laender ?? (q.land ? [q.land] : [])))].sort();
  const liste = (laender.length ? laender : [d.quellenMeta[0]?.land]).map((land) => ({ land, typ: tagtyp(d, land, iso) }));
  return new Set(liste.map((x) => x.typ)).size === 1 ? [{ land: null, typ: liste[0].typ }] : liste;
}

/** Tagtypen zusammengefasst: je Typ die Länder ([{ typ, laender }], in der Folge der Typen). */
export function tagtypenGruppiert(typen) {
  const je = new Map();
  for (const x of typen) {
    if (!je.has(x.typ)) je.set(x.typ, []);
    if (x.land) je.get(x.typ).push(x.land);
  }
  return [...je].map(([typ, laender]) => ({ typ, laender }));
}

/**
 * Ist der Wert einer Stelle am Tag der Tageswert der Quelle (keine Stunden, Vollständigkeit nicht
 * prüfbar)? Bis `tageswerte_bis` je Gruppe und Stelle ja, danach Summe der Stunden.
 */
export function ausTageswert(d, s, g, iso) {
  const bis = d?.tageswerte_bis?.[g]?.[s.index];
  return Boolean(bis && iso && iso <= bis);
}

/** Tagessumme einer Stelle am Tag aus der Jahresdatei (null = nicht vollständig gezählt). */
/**
 * Jahresdateien für einen gewählten Tag (Vertrag 6: je Jahr und Gruppe eine Datei, `tage_gruppen`
 * sagt, welche es gibt): die Pfade der `gruppen`, für die es im Jahr Werte gibt.
 */
export function tageDateien(d, jahr, gruppen) {
  const da = d.tage_gruppen?.[String(jahr)] ?? [];
  return gruppen.filter((g) => da.includes(g))
    .map((g) => ({ gruppe: g, pfad: d.dateien.tage.replace("{jahr}", String(jahr)).replace("{gruppe}", g) }));
}

/** Die geladenen Dateien eines Jahres ({ jahr, tage, gruppe, werte }) -> { jahr, tage, werte: { gruppe: … } }. */
export function jahrAusTeilen(jahr, teile) {
  const werte = {};
  let tage = null;
  for (const teil of teile) {
    werte[teil.gruppe] = teil.werte;
    tage = teil.tage;
  }
  return { jahr: Number(jahr), tage, werte };
}

/** Die Gruppen eines Themas (Lkw/Schwerverkehr: beide Klassen der Detektoren). */
export const gruppenDesThemas = (thema) => DAUER_THEMEN[thema]?.gruppen ?? [];

export function wertAm(jahr, stelle, g, iso) {
  const reihe = jahr?.werte?.[g]?.[stelle.index];
  if (!reihe) return null;
  return reihe[tageZwischen(`${iso.slice(0, 4)}-01-01`, iso)] ?? null;
}

/**
 * Je Stelle, die an dem Tag besteht und das Thema zählt: ihre Gruppe, Wert und Stufe
 * (-1 = nicht vollständig gezählt).
 */
export function ansichtDauer(d, zustand, jahr, iso) {
  const grenzen = DAUER_STUFEN[zustand.dthema];
  const out = [];
  for (const s of d.stellen) {
    const g = gruppeFuer(s, zustand.dthema);
    if (!g || iso < s.von || iso > s.bis) continue;
    const z = d.zeitraeume?.get(s.quelle)?.[g];
    if (z && (iso < z[0] || iso > z[1])) continue;
    const v = wertAm(jahr, s, g, iso);
    out.push({ stelle: s, gruppe: g, tag: iso, wert: v, stufe: v == null ? -1 : stufe(v, grenzen),
      tw: v != null && ausTageswert(d, s, g, iso) });
  }
  return out;
}

/** Jüngster vollständig gezählter Schultag einer Stelle in einer Gruppe: [Tag, Tagessumme] oder null. */
export const juengsterVon = (d, s, g) => d.juengster?.[g]?.[s.index] ?? null;

/**
 * Standardansicht: je Stelle ihr jüngster vollständig gezählter Schultag – solange kein Tag
 * gewählt ist und die Daten ihn kennen (eine dauer/index.json ohne `juengster`: der Standardtag).
 * So stehen alle Quellen zugleich in der Karte, auch wenn ihre Zeiträume sich nicht überschneiden.
 */
export const imJuengsten = (d, zustand) => zustand.tag == null && d?.juengster != null;

/** Je Stelle mit dem Thema: Gruppe, Tag, Wert und Stufe am jüngsten Schultag (-1 = an keinem vollständig). */
export function ansichtJuengster(d, zustand) {
  const grenzen = DAUER_STUFEN[zustand.dthema];
  const out = [];
  for (const s of d.stellen) {
    const g = gruppeFuer(s, zustand.dthema);
    if (!g) continue;
    const j = juengsterVon(d, s, g);
    out.push({ stelle: s, gruppe: g, tag: j?.[0] ?? null, wert: j?.[1] ?? null, stufe: j ? stufe(j[1], grenzen) : -1,
      tw: Boolean(j) && ausTageswert(d, s, g, j[0]) });
  }
  return out;
}

/** Orte der Quellen, deren gezeigte Werte Tageswerte der Quelle sind (für den Hinweis der Legende). */
export function orteMitTageswerten(d, eintraege) {
  const codes = new Set(eintraege.filter((e) => e.tw).map((e) => e.stelle.quelle));
  return d.quellenMeta.filter((q) => codes.has(q.code)).map(ort);
}

/** Je Quelle der Einträge mit Wert: frühester und jüngster gezeigter Tag – [{ quelle, ort, von, bis }]. */
export function tageJeQuelle(d, eintraege) {
  const je = new Map();
  for (const e of eintraege) {
    if (e.wert == null || !e.tag) continue;
    const x = je.get(e.stelle.quelle);
    if (!x) je.set(e.stelle.quelle, { von: e.tag, bis: e.tag });
    else if (e.tag < x.von) x.von = e.tag;
    else if (e.tag > x.bis) x.bis = e.tag;
  }
  return d.quellenMeta.filter((q) => je.has(q.code)).map((q) => ({ quelle: q, ort: ort(q), ...je.get(q.code) }));
}

/**
 * Tag, den Hover und Seitenleiste einer Stelle zeigen: der gewählte; ohne gewählten Tag ihr
 * jüngster Schultag in der Gruppe des Themas (sonst der jüngste in einer anderen Gruppe, sonst
 * ihr letzter vollständig gezählter Tag).
 */
export function tagDerStelle(d, zustand, s) {
  if (!imJuengsten(d, zustand)) return tagImZeitraum(d, zustand.tag);
  const g = gruppeFuer(s, zustand.dthema);
  const j = (g && juengsterVon(d, s, g))
    || s.gruppen.map((x) => juengsterVon(d, s, x)).filter(Boolean).sort((a, b) => b[0].localeCompare(a[0]))[0];
  return j?.[0] ?? s.bis;
}

export function zaehleDauer(eintraege) {
  const klassen = {};
  for (const e of eintraege) klassen[String(e.stufe)] = (klassen[String(e.stufe)] ?? 0) + 1;
  return { stellen: eintraege.length, vollstaendig: eintraege.filter((e) => e.stufe >= 0).length, klassen };
}

/** GeoJSON für die Kartenquelle „dauer“: Farbe, Rand, Radius, Reihenfolge wie bei den Kurzzeitzählungen. */
export function featuresDauer(eintraege) {
  return {
    type: "FeatureCollection",
    features: eintraege.map((e) => {
      const mit = e.stufe >= 0;
      return {
        type: "Feature",
        id: e.stelle.index,
        geometry: { type: "Point", coordinates: [e.stelle.lon, e.stelle.lat] },
        properties: {
          i: e.stelle.index,
          q: e.stelle.quelle, // Quelle: hervorheben im Panel „Quellen im Ausschnitt“ (js/map/ebenen.js)
          c: mit ? STUFENFARBEN[e.stufe] : "rgba(255, 255, 255, 0.85)",
          sc: mit ? "rgba(17, 24, 39, 0.55)" : "#8b929c",
          r: mit ? 2.6 + e.stufe * 0.7 : 2.6,
          o: mit ? e.stufe + 1 : 0,
        },
      };
    }),
  };
}

/** Zeitraum einer Quelle oder Stelle: über Jahre „2015–2025“, sonst die Tage. */
export function zeitraumText(von, bis) {
  if (Number(bis.slice(0, 4)) - Number(von.slice(0, 4)) >= 2) return `${von.slice(0, 4)}–${bis.slice(0, 4)}`;
  return `${datum(von)} – ${datum(bis)}`;
}

/** Kurze Spanne gezeigter Tage: „05.11.2026“, „11.09.–05.11.2026“ (EN „11 Sep – 5 Nov 2026“), über Jahre „2020–2025“. */
export function tageSpanne(von, bis) {
  if (von === bis) return datum(bis);
  if (Number(bis.slice(0, 4)) - Number(von.slice(0, 4)) >= 2) return `${von.slice(0, 4)}–${bis.slice(0, 4)}`;
  const anfang = von.slice(0, 4) === bis.slice(0, 4) ? datum(von).replace(/\s*\d{4}$/, "") : datum(von);
  return sprache() === "de" ? `${anfang}–${datum(bis)}` : `${anfang} – ${datum(bis)}`;
}

/**
 * Bezeichnung der gezeigten Kennzahl: „Kfz, Tagessumme am 26.06.2025“ (Name des Themas oder der
 * Gruppe); `tw`: der Tageswert der Quelle („Rad, Tageswert der Quelle am …“).
 */
export function kennzahlTextDauer(name, datumText, tw = false) {
  return t(tw ? "dauer.kennzahl_tw" : "dauer.kennzahl", { gruppe: name, datum: datumText });
}

/** „Kfz, Tagessumme am jüngsten Schultag je Stelle“. */
export function kennzahlTextJuengster(name) {
  return t("dauer.kennzahl_j", { gruppe: name });
}

function csvFeld(v) {
  if (v == null) return "";
  const s = String(v);
  return /[";\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

/** [Tagessumme, Tageswert der Quelle] eines Werts – je nach Herkunft steht er in einer der Spalten. */
const zweiSpalten = (d, s, g, iso, v) => (v == null ? [null, null] : ausTageswert(d, s, g, iso) ? [null, v] : [v, null]);

/**
 * CSV (Semikolon, UTF-8) aller Stellen, die am Tag bestehen: je Gruppe die Tagessumme (alle
 * Stunden gezählt) oder der Tageswert der Quelle (Quelle nur mit Tageswerten), leer = nicht
 * vollständig gezählt. Spalten und Werte deutsch, in jeder Sprache gleich.
 * `lizenzVon(quelle)`: die Lizenz der Zeile (lizenzFuerCsv) – null: Quelle ohne Lizenz, weglassen.
 */
export function csvDauer(d, jahr, iso, lizenzVon) {
  const kopf = ["quelle", "stelle", "name", "abschnitt", "richtung", "lon", "lat", "datum", "tagtyp",
    ...d.gruppen.flatMap((g) => [`${g}_tagessumme`, `${g}_tageswert_quelle`]), "lizenz"];
  const zeilen = [kopf.join(";")];
  for (const s of d.stellen) {
    if (iso < s.von || iso > s.bis) continue;
    const lizenz = lizenzVon(s.quelle);
    if (lizenz === null) continue; // ohne Lizenz: nicht im Export
    const q = d.quellenMeta.find((x) => x.code === s.quelle);
    zeilen.push([
      s.quelle, s.id, s.name, s.abschnitt, s.richtung, s.lon, s.lat, iso,
      t(`tag.${tagtyp(d, s.land ?? q?.land, iso)}`, {}, "de"),
      ...d.gruppen.flatMap((g) => zweiSpalten(d, s, g, iso, hatGruppe(s, g) ? wertAm(jahr, s, g, iso) : null)),
      lizenz,
    ].map(csvFeld).join(";"));
  }
  return `﻿${zeilen.join("\n")}\n`;
}

/**
 * CSV (Semikolon, UTF-8) aller Stellen in der Standardansicht: je Gruppe der jüngste vollständig
 * gezählte Schultag und seine Tagessumme (oder der Tageswert der Quelle) – leer, wo die Stelle die
 * Gruppe nicht zählt oder an keinem Schultag vollständig. Spalten und Werte deutsch, in jeder
 * Sprache gleich. `lizenzVon(quelle)` wie bei csvDauer – Stellen ohne Lizenz bleiben weg.
 */
export function csvDauerJuengster(d, lizenzVon) {
  const kopf = ["quelle", "stelle", "name", "abschnitt", "richtung", "lon", "lat",
    ...d.gruppen.flatMap((g) => [`${g}_juengster_schultag`, `${g}_tagessumme`, `${g}_tageswert_quelle`]), "lizenz"];
  const zeilen = [kopf.join(";")];
  for (const s of d.stellen) {
    const lizenz = lizenzVon(s.quelle);
    if (lizenz === null) continue; // ohne Lizenz: nicht im Export
    zeilen.push([
      s.quelle, s.id, s.name, s.abschnitt, s.richtung, s.lon, s.lat,
      ...d.gruppen.flatMap((g) => {
        const j = juengsterVon(d, s, g);
        return j ? [j[0], ...zweiSpalten(d, s, g, j[0], j[1])] : [null, null, null];
      }),
      lizenz,
    ].map(csvFeld).join(";"));
  }
  return `﻿${zeilen.join("\n")}\n`;
}

/** Stundenwerte einer Stelle am Tag aus den Details (null außerhalb der jüngsten 12 Monate). */
export function stundenAm(detail, g, iso) {
  if (!detail?.stunden?.[g] || iso < detail.stunden_von) return null;
  return detail.stunden[g][tageZwischen(detail.stunden_von, iso)] ?? null;
}

/**
 * Tagessumme und gezählte Stunden einer Gruppe am Tag aus den Details; `tw`: der Wert ist der
 * Tageswert der Quelle (die Stelle hat an dem Tag keine Stunden).
 */
export function tagAusDetail(detail, g, iso) {
  const i = tageZwischen(detail.von, iso);
  if (i < 0) return { wert: null, stunden: 0, tw: false };
  const wert = detail.tage?.[g]?.[i] ?? null;
  const bis = detail.tageswerte_bis?.[g];
  return { wert, stunden: detail.n?.[g]?.[i] ?? 0, tw: wert != null && Boolean(bis) && iso <= bis };
}

/** Stunden, die es am Tag gibt: 23 am Tag der Umstellung auf Sommerzeit, sonst 24. */
export function stundenDesTags(iso) {
  const j = Number(iso.slice(0, 4));
  const maerz = tagNr(`${j}-03-31`);
  const sonntag = maerz - ((new Date(maerz * TAG_MS).getUTCDay() + 7) % 7);
  return tagNr(iso) === sonntag ? 23 : 24;
}
