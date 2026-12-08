// zeitstrahl.js (ui) — Zeitstrahlen auf einer gemeinsamen Achse, für den Steckbrief einer Kommune
// (js/ui/kommune.js) und das Panel „Quellen im Ausschnitt“ (js/ui/quellen.js): Kurzzeitzählungen
// als Kästchen je Jahr (dunkler = mehr Zählungen, Lücken leer), Dauerzählstellen als Balken (hell,
// solange es nur Tageswerte der Quelle gibt). Die Klassen (kz-…) stehen in style.css.
import { anteil } from "../data/kommune.js";

const BLAU = [42, 120, 214]; // Farbe „in der Karte“ (js/map/ebenen.js)
const prozent = (a) => `${(a * 100).toFixed(2)}%`;

/** Kurzzeitzählungen: ein Kästchen je Jahr der Achse, je dunkler, desto mehr Zählungen. */
export function jahresKaestchen(x, achse) {
  const max = Math.max(...Object.values(x.jahre));
  let html = "";
  for (let j = achse[0]; j <= achse[1]; j += 1) {
    const n = x.jahre[j] ?? 0;
    const a = n ? (0.3 + 0.7 * (n / max)).toFixed(2) : 0;
    html += `<span class="kz-jahr"${n ? ` style="background:rgba(${BLAU.join(",")},${a})"` : ""}></span>`;
  }
  return html;
}

/** Dauerzählstellen: Balken vom ersten bis zum letzten Tag; hell, solange nur Tageswerte der Quelle. */
export function balken(x, achse) {
  const links = anteil(x.von, achse);
  const rechts = anteil(x.bis, achse);
  const tw = x.twBis && x.twBis >= x.von ? anteil(x.twBis < x.bis ? x.twBis : x.bis, achse) : null;
  const teil = (a, b, klasse) => `<span class="kz-balken${klasse}" style="left:${prozent(a)};width:${prozent(Math.max(b - a, 0.006))}"></span>`;
  if (tw == null) return teil(links, rechts, "");
  return teil(links, tw, " kz-balken--tw") + (rechts > tw ? teil(tw, rechts, "") : "");
}

/** Beschriftung der Achse: erstes und letztes Jahr, dazwischen volle Jahrzehnte mit Abstand zu den Enden. */
export function achsenText(achse) {
  const spanne = achse[1] + 1 - achse[0];
  const marken = [[achse[0], 0]];
  for (let j = Math.ceil((achse[0] + 1) / 10) * 10; j < achse[1]; j += 10) {
    const a = (j - achse[0]) / spanne;
    if (a > 0.18 && a < 0.82) marken.push([j, a]);
  }
  marken.push([achse[1], 1]);
  return marken.map(([j, a]) => `<span style="left:${(a * 100).toFixed(1)}%">${j}</span>`).join("");
}

/** Strich für einen Tag auf der Achse (gewählter Tag oder jüngster Schultag einer Quelle). */
export function tagesMarke(iso, achse) {
  return `<span class="kz-marke" style="left:${prozent(anteil(iso, achse))}"></span>`;
}

/** Gewählter Zeitraum der Kurzzeitzählungen [von, bis] (Jahre): die Jahre davor und danach blass. */
export function jahresFenster(jahre, achse) {
  const n = achse[1] + 1 - achse[0];
  const links = Math.min(1, Math.max(0, (jahre[0] - achse[0]) / n));
  const rechts = Math.min(1, Math.max(0, (jahre[1] + 1 - achse[0]) / n));
  return (links > 0 ? `<span class="kz-ausser" style="left:0;width:${prozent(links)}"></span>` : "")
    + (rechts < 1 ? `<span class="kz-ausser" style="left:${prozent(rechts)};width:${prozent(1 - rechts)}"></span>` : "");
}
