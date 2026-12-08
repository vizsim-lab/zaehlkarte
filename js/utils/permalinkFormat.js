// permalinkFormat.js — Zustand der Karte <-> URL-Hash. REIN (kein DOM, kein window), damit
// browserlos testbar (tests/unit/permalink.test.js); die DOM-Bindung steht in main.js.
//
// Kürzel sind ein Vertrag mit geteilten Links: nie umdeuten, nur ergänzen.
//   t  Verkehrsart.Darstellung  kfz.menge | sv.menge | sv.anteil | rad.menge | rad.anteil | fuss.menge
//   a  Kennzahl-Art    w (7–19 Uhr) | w24 | sp (stärkste Stunde) | w16 (6–22 Uhr)
//   j  Jahre           1990-2025
//   d  Zähltage        Teilmenge von "sfhwu" (Schultag, Ferien, Feiertag, Wochenende, unbekannt)
//   q  Quellen         bis November 2026 die gewählten Kurzzeit-Quellen – die Auswahl gibt es
//                      nicht mehr, alte Links zeigen alle Quellen (im selben Ausschnitt)
//   u  übertragene Lagen zeigen: 0 | 1
//   dl Ebene Datenlage: 0 | 1 (fehlt: seit Dezember 2026 aus, vorher an – ältere Links ohne dl
//                      zeigen sie darum nicht mehr; mit k= schaltet der Steckbrief sie ein)
//   m  Kartenausschnitt zoom/lat/lon
//   s  gewählte Stelle (id aus index.json bzw. dauer/index.json)
//   k  Steckbrief einer Kommune: ihr Gemeinde- bzw. Kreisschlüssel (ags aus datenlage.json)
//   f  Familie         k Kurzzeitzählungen (Standard) | d Dauerzählstellen | v Verkehrsmengen
//                      (seit Dezember 2026). Fehlt f, gilt k – auch weiterhin. Nur ganz ohne
//                      #-Teil (die Startseite, ohneLink) beginnt die Karte seit Dezember 2026 mit
//                      den Dauerzählstellen; der Link danach trägt dann f=d.
//   z  gewählter Tag   JJJJ-MM-TT (Dauerzählstellen; fehlt = je Stelle ihr jüngster vollständig
//                      gezählter Schultag – bis November 2026: der Standardtag der Daten, der
//                      sich mit jedem Bau verschob)
//   qf Quelle im Fokus Code einer Quelle der gewählten Familie (seit Dezember 2026): die Karte
//                      zeigt nur ihre Stellen (nicht q: das stand für die alte Auswahl)
//   qp Panel „Quellen im Ausschnitt“ offen: 1 (seit Dezember 2026; nur ohne s und k)
// Bei f=d steht in t die Verkehrsart der Dauerzählstellen (kfz.menge | sv.menge = Lkw/Schwerverkehr
// | rad.menge | fuss.menge); lkw.menge (bis November 2026 ein eigener Chip) gilt als sv.menge. Die
// übrigen Kürzel behalten ihre Bedeutung für die Kurzzeitzählungen. Bei f=v steht in t die
// Verkehrsart der Verkehrsmengen (kfz.menge | sv.menge); eine gewählte Stelle (s) gibt es dort
// nicht – die Abschnitte stehen nur in den Kacheln.
import { DAUER_THEMEN, themaVon } from "../data/dauer.js";
import { MENGEN_THEMEN } from "../data/mengen.js";
import { TAGE, THEMEN } from "../data/modell.js";

const ARTEN = ["w", "w24", "sp", "w16"];

export function kodiere(zustand, standard, karte, stelle, kommune = null, quellenPanel = false) {
  const p = new URLSearchParams();
  if (zustand.familie === "d") {
    p.set("f", "d");
    if (zustand.dthema !== standard.dthema) p.set("t", `${zustand.dthema}.menge`);
    if (zustand.tag) p.set("z", zustand.tag);
  } else if (zustand.familie === "v") {
    p.set("f", "v");
    if (zustand.vthema !== standard.vthema) p.set("t", `${zustand.vthema}.menge`);
  } else {
    const tm = `${zustand.thema}.${zustand.modus[zustand.thema]}`;
    if (tm !== `${standard.thema}.${standard.modus[standard.thema]}`) p.set("t", tm);
  }
  if (zustand.art !== standard.art) p.set("a", zustand.art);
  if (zustand.jahre[0] !== standard.jahre[0] || zustand.jahre[1] !== standard.jahre[1]) {
    p.set("j", `${zustand.jahre[0]}-${zustand.jahre[1]}`);
  }
  const tage = Object.keys(TAGE).filter((t) => zustand.tage.has(t)).join("");
  if (tage !== Object.keys(TAGE).filter((t) => standard.tage.has(t)).join("")) p.set("d", tage || "-");
  if (zustand.uebertragen !== standard.uebertragen) p.set("u", zustand.uebertragen ? "1" : "0");
  if (zustand.datenlage !== standard.datenlage) p.set("dl", zustand.datenlage ? "1" : "0");
  if (zustand.fokus) p.set("qf", zustand.fokus);
  if (karte) p.set("m", `${karte.zoom.toFixed(2)}/${karte.lat.toFixed(5)}/${karte.lon.toFixed(5)}`);
  if (stelle && zustand.familie !== "v") p.set("s", stelle);
  else if (kommune) p.set("k", kommune);
  else if (quellenPanel) p.set("qp", "1");
  return p.toString().replaceAll("%2C", ",").replaceAll("%2F", "/").replaceAll("%3A", ":");
}

/** Hash -> { zustand (vollständig, Standard ergänzt), karte, stelle, kommune, quellen (Panel offen) };
 *  Ungültiges wird ignoriert. Ob es die Quelle im Fokus gibt, prüft main.js (Dauerzählstellen kommen später). */
/** Aufruf ganz ohne #-Teil (die Startseite, auch mit ?lang=)? Dann beginnt die Karte mit den
 *  Dauerzählstellen (main.js); jeder Link – auch einer ohne f= – bleibt, wie er war. */
export const ohneLink = (hash) => !hash || hash === "#";

export function dekodiere(hash, standard) {
  const p = new URLSearchParams(String(hash ?? "").replace(/^#/, ""));
  const z = {
    ...standard,
    modus: { ...standard.modus },
    jahre: [...standard.jahre],
    tage: new Set(standard.tage),
    quellen: new Set(standard.quellen),
  };
  if (p.get("f") === "d") z.familie = "d";
  if (p.get("f") === "v") z.familie = "v";
  const [thema, modus] = (p.get("t") ?? "").split(".");
  if (z.familie === "v") {
    if (MENGEN_THEMEN[thema] && modus === "menge") z.vthema = thema;
  } else if (z.familie === "d") {
    const dthema = themaVon(thema); // lkw -> sv
    if (DAUER_THEMEN[dthema] && modus === "menge") z.dthema = dthema;
    if (/^\d{4}-\d{2}-\d{2}$/.test(p.get("z") ?? "")) z.tag = p.get("z");
  } else if (THEMEN[thema]?.modi[modus]) {
    z.thema = thema;
    z.modus[thema] = modus;
  }
  if (ARTEN.includes(p.get("a"))) z.art = p.get("a");
  const j = /^(\d{4})-(\d{4})$/.exec(p.get("j") ?? "");
  if (j) {
    const von = Math.max(standard.jahre[0], Number(j[1]));
    const bis = Math.min(standard.jahre[1], Number(j[2]));
    if (von <= bis) z.jahre = [von, bis];
  }
  if (p.has("d")) z.tage = new Set([...p.get("d")].filter((t) => t in TAGE));
  if (p.has("u")) z.uebertragen = p.get("u") !== "0";
  if (p.has("dl")) z.datenlage = p.get("dl") !== "0";
  // Fokus und Panel gibt es bei den Kurzzeitzählungen und Dauerzählstellen (die Verkehrsmengen nennen
  // ihre Quellen in der Legende)
  if (z.familie !== "v" && /^[a-z0-9_]{1,64}$/.test(p.get("qf") ?? "")) z.fokus = p.get("qf");
  let karte = null;
  const m = /^(-?\d+(?:\.\d+)?)\/(-?\d+(?:\.\d+)?)\/(-?\d+(?:\.\d+)?)$/.exec(p.get("m") ?? "");
  if (m) {
    const [zoom, lat, lon] = m.slice(1).map(Number);
    if (zoom >= 0 && zoom <= 22 && Math.abs(lat) <= 85 && Math.abs(lon) <= 180) karte = { zoom, lat, lon };
  }
  const kommune = /^(\d{5}|\d{8})$/.test(p.get("k") ?? "") ? p.get("k") : null;
  return {
    zustand: z, karte, stelle: z.familie === "v" ? null : p.get("s") || null, kommune,
    quellen: z.familie !== "v" && p.get("qp") === "1",
  };
}
