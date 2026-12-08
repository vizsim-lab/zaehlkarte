// quellen.js (ui) — Panel „Quellen im Ausschnitt“: welche Quelle wo und für welchen Zeitraum
// zählt, für die gewählte Zählart und Verkehrsart (docs/KARTE.md, „Quellen im Ausschnitt“).
// Je Quelle eine Zeile mit Zeitstrahl auf gemeinsamer Achse wie im Steckbrief (js/ui/zeitstrahl.js),
// gruppiert nach Bund, Land und Kommune; markiert ist der gewählte Zeitraum (Kurzzeitzählungen)
// bzw. der gezeigte Tag (Dauerzählstellen). Mit der Maus über einer Zeile leuchten ihre Stellen in
// der Karte auf; ein Klick zeigt nur diese Quelle (Fokus, Permalink qf=) und zoomt auf ihre Stellen,
// ein zweiter wieder alle. Was die Karte daraus macht, entscheidet main.js; gerechnet wird in
// js/data/quellen.js (rein). Texte aus den Daten (Namen, Art, Träger) nur über esc(), lang="de".
import { hatIn, imAusschnitt, kommunenJeQuelle, naechste, vorratDauer, vorratKurzzeit } from "../data/quellen.js";
import { DAUER_THEMEN, zeitraumText } from "../data/dauer.js";
import { THEMEN } from "../data/modell.js";
import { anzahl, datum, t, zahl } from "../sprache/texte.js";
import { lizenzHtml, ohneLizenzHtml } from "./lizenz.js";
import { achsenText, balken, jahresFenster, jahresKaestchen, tagesMarke } from "./zeitstrahl.js";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const quellenText = (n) => anzahl(n, "quellen.anzahl");
const stellenText = (n) => anzahl(n, "quellen.stellen");
const jahreText = (von, bis) => (von === bis ? String(von) : `${von}–${bis}`);
/** Achse über den Zeitstrahlen – im Raster der Zeilen (Name, Spur, Zahl, Aufklappen). */
const achseHtml = (achse) => `<div class="qz-achse" aria-hidden="true"><div class="kz-achse"><span></span><span class="kz-achse-skala">${achsenText(achse)}</span><span></span></div><span></span></div>`;

/**
 * `gibAusschnitt()`: der sichtbare Teil der Karte [[West, Süd], [Ost, Nord]]; `gibMitte()`:
 * [lon, lat]; `gibTag()`: gewählter Tag der Dauerzählstellen oder null (je Stelle ihr jüngster
 * Schultag); `gibGezeigteTage()`: dann je Quelle der früheste und jüngste gezeigte Tag
 * (Map Code -> { von, bis }). Rückrufe: beiHover(code|null), beiZeile(zeile), beiFokus(null),
 * beiFamilie(f), beiTag(iso), beiFlug([lon, lat]), beiSchliessen().
 */
export function erstelleQuellen({
  manifest, daten, datenlage, gibDauer, holeDauer, gibtDauer, gibZustand, gibAusschnitt, gibMitte, gibTag, gibGezeigteTage,
  beiHover, beiZeile, beiFokus, beiFamilie, beiTag, beiFlug, beiSchliessen,
}) {
  const el = document.getElementById("quellen-panel");
  const kommunen = { k: kommunenJeQuelle(datenlage, "k"), d: kommunenJeQuelle(datenlage, "d") };
  const vorraete = new Map(); // je Zählart und Verkehrsart – die Daten ändern sich nicht
  let nurAusschnitt = true;
  let ausserhalbOffen = false;
  const aufgeklappt = new Set(); // Codes der Zeilen mit Einzelheiten
  let hover = null;
  let dauerVersucht = false; // Dauerzählstellen für die Zeile der anderen Zählart nur einmal nachladen
  let zeilen = new Map(); // Code -> Zeile der letzten Zeichnung (für Klicks)

  /** Vorrat einer Zählart und Verkehrsart (null: alle); null, solange die Dauerzählstellen fehlen. */
  function vorrat(familie, thema) {
    const d = familie === "d" ? gibDauer() : null;
    if (familie === "d" && !d) return null;
    const schluessel = `${familie}:${thema ?? "*"}`;
    if (!vorraete.has(schluessel)) {
      vorraete.set(schluessel, familie === "d" ? vorratDauer(d, thema, kommunen.d) : vorratKurzzeit(daten, manifest.quellen, thema, kommunen.k));
    }
    return vorraete.get(schluessel);
  }

  const themaVon = (z) => (z.familie === "d" ? z.dthema : z.thema);
  const artName = (familie, thema) => (familie === "d" ? DAUER_THEMEN[thema]?.name : THEMEN[thema]?.name) ?? thema;

  /** Das Panel kennt Kurzzeitzählungen und Dauerzählstellen; die Verkehrsmengen nennen ihre Quellen
   *  in der Legende (Kennzahl und Jahr je Quelle). */
  const mitPanel = (z) => z.familie === "k" || z.familie === "d";

  /** Quellen und Stellen im sichtbaren Teil der Karte (Zählart und Verkehrsart der Karte) – für die Legende. */
  function zahlen() {
    const z = gibZustand();
    if (!mitPanel(z)) return null;
    const v = vorrat(z.familie, themaVon(z));
    if (!v) return null;
    const a = imAusschnitt(v, gibAusschnitt());
    return { quellen: a.drin.length, stellen: a.stellen };
  }

  /** Was es im Ausschnitt `a` gibt – für die Legende (Chips ganz leicht blau): je Zählart
   *  (Kurzzeitzählungen; Dauerzählstellen, sobald geladen) und je Verkehrsart der gewählten Zählart
   *  (k oder d), gleich, welcher Zeitraum gewählt ist. Die Verkehrsmengen ergänzt main.js. */
  function vorhanden(a) {
    const z = gibZustand();
    const familien = { k: hatIn(vorrat("k", null), a) };
    const vd = vorrat("d", null);
    if (vd) familien.d = hatIn(vd, a);
    const themen = {};
    if (z.familie === "k" || (z.familie === "d" && vd)) {
      for (const th of Object.keys(z.familie === "d" ? DAUER_THEMEN : THEMEN)) themen[th] = hatIn(vorrat(z.familie, th), a);
    }
    return { familien, themen };
  }

  /** Verkehrsart der gewählten Zählart, in der eine Quelle Stellen hat – die gewählte, wenn sie
   *  dort zählt (null: nirgends). Für Links auf eine Quelle (Steckbrief: Rad aus Hamburg). */
  function themaFuer(code) {
    const z = gibZustand();
    const themen = [themaVon(z), ...Object.keys(z.familie === "d" ? DAUER_THEMEN : THEMEN)];
    return themen.find((th) => vorrat(z.familie, th)?.some((q) => q.code === code)) ?? null;
  }

  /** Name einer Quelle der Zählart (Ort ohne Zusatz) oder ihr Code. */
  function name(familie, code) {
    return vorrat(familie, null)?.find((q) => q.code === code)?.ort ?? code;
  }

  el.addEventListener("click", (e) => {
    if (e.target.closest("[data-schliessen]")) { schliesse(); return; }
    const mehr = e.target.closest("[data-mehr]");
    if (mehr) {
      const code = mehr.closest("[data-quelle]").dataset.quelle;
      if (aufgeklappt.has(code)) aufgeklappt.delete(code); else aufgeklappt.add(code);
      zeichne();
      el.querySelector(`[data-quelle="${CSS.escape(code)}"] [data-mehr]`)?.focus();
      return;
    }
    const zeile = e.target.closest("[data-zeile]");
    if (zeile) { beiZeile?.(zeilen.get(zeile.closest("[data-quelle]").dataset.quelle)); return; }
    if (e.target.closest("[data-ausserhalb]")) { ausserhalbOffen = !ausserhalbOffen; zeichne(); return; }
    const andere = e.target.closest("[data-familie-wechsel]");
    if (andere) { beiFamilie?.(andere.dataset.familieWechsel); return; }
    if (e.target.closest("[data-fokus-aus]")) { beiFokus?.(null); return; }
    const flug = e.target.closest("[data-naechste]");
    if (flug) { beiFlug?.([Number(flug.dataset.lon), Number(flug.dataset.lat)]); return; }
    const sprung = e.target.closest("[data-sprung]");
    if (sprung) beiTag?.(sprung.dataset.sprung);
  });
  el.addEventListener("change", (e) => {
    if (!e.target.matches("[data-nur]")) return;
    nurAusschnitt = e.target.checked;
    zeichne();
  });
  // Hover und Tastatur: die Stellen der Quelle in der Karte hervorheben
  const setzeHover = (code) => {
    if (code === hover) return;
    hover = code;
    beiHover?.(code);
  };
  el.addEventListener("mouseover", (e) => setzeHover(e.target.closest(".qz-zeile")?.dataset.quelle ?? null));
  el.addEventListener("mouseleave", () => setzeHover(null));
  el.addEventListener("focusin", (e) => setzeHover(e.target.closest(".qz-zeile")?.dataset.quelle ?? null));
  el.addEventListener("focusout", (e) => { if (!el.contains(e.relatedTarget)) setzeHover(null); });

  /** Panel öffnen; `quelle`: diese Zeile aufklappen und zeigen (aus Seitenleiste oder Steckbrief). */
  function zeige({ quelle = null } = {}) {
    if (!mitPanel(gibZustand())) return;
    el.hidden = false;
    if (quelle) aufgeklappt.add(quelle);
    zeichne({ oben: !quelle });
    if (quelle) {
      if (!el.querySelector(`[data-quelle="${CSS.escape(quelle)}"]`)) {
        ausserhalbOffen = true; // die Quelle liegt nicht im Ausschnitt
        zeichne();
      }
      el.querySelector(`[data-quelle="${CSS.escape(quelle)}"]`)?.scrollIntoView({ block: "nearest" });
    }
  }

  function schliesse() {
    if (el.hidden) return;
    el.hidden = true;
    setzeHover(null);
    beiSchliessen?.();
  }

  /** Dauerzählstellen nachladen (für die Zeile der anderen Zählart), wie beim Steckbrief. */
  function ladeDauer() {
    if (gibDauer() || dauerVersucht) return;
    dauerVersucht = true;
    gibtDauer().then((da) => (da ? holeDauer() : null)).then((d) => { if (d) zeichne(); }).catch(() => {});
  }

  /** Zeitstrahl einer Zeile; Dauer: Strich am gewählten Tag, im Standard am jüngsten gezeigten Tag der Quelle. */
  function spur(q, achse, z, tag, gezeigt) {
    if (q.familie === "k") return `<span class="kz-spur">${jahresKaestchen(q.zeit, achse)}${jahresFenster(z.jahre, achse)}</span>`;
    const marke = tag ?? gezeigt?.get(q.code)?.bis ?? q.zeit.standardtag;
    return `<span class="kz-spur">${balken(q.zeit, achse)}</span>${marke ? tagesMarke(marke, achse) : ""}`;
  }

  /** Liegt die Quelle außerhalb des gewählten Zeitraums bzw. Tags? { kurz, lang } dazu, sonst null. */
  function ohneText(q, z, tag) {
    if (q.familie === "k") {
      if (q.zeit.von == null || (q.zeit.bis >= z.jahre[0] && q.zeit.von <= z.jahre[1])) return null;
      return { kurz: t("quellen.ohne_jahre_kurz"), lang: t("quellen.ohne_jahre", { jahre: jahreText(z.jahre[0], z.jahre[1]) }) };
    }
    if (!tag || (tag >= q.zeit.von && tag <= q.zeit.bis)) return null;
    return { kurz: t("quellen.ohne_tag_kurz"), lang: t("quellen.ohne_tag", { datum: datum(tag) }) };
  }

  function details(q) {
    const m = q.meta;
    const zeitraum = q.familie === "k" ? jahreText(q.zeit.von, q.zeit.bis) : `${datum(q.zeit.von)} – ${datum(q.zeit.bis)}`;
    const umfang = q.familie === "k"
      ? t("quellen.umfang_k", { zaehlungen: zahl(q.zeit.zaehlungen), stellen: stellenText(q.gesamt) }) : stellenText(q.gesamt);
    const lizenzen = (m.lizenzen ?? []).map((l) => `<li>${l.herkunft_url ? `<a href="${esc(l.herkunft_url)}" target="_blank" rel="noopener">${esc(l.titel)}</a>` : esc(l.titel)} – ${lizenzHtml(l)}${ohneLizenzHtml(l)}</li>`).join("");
    const sprung = q.familie === "d" && q.zeit.standardtag
      ? `<button type="button" class="link-knopf" data-sprung="${esc(q.zeit.standardtag)}">${esc(t("quellen.juengster", { datum: datum(q.zeit.standardtag) }))}</button>` : "";
    return `<div class="qz-details">
      <table class="pop-table">
        ${m.art ? `<tr><td>${esc(t("quellen.was"))}</td><td lang="de">${esc(m.art)}</td></tr>` : ""}
        ${m.traeger ? `<tr><td>${esc(t("quellen.traeger"))}</td><td lang="de">${esc(m.traeger)}</td></tr>` : ""}
        <tr><td>${esc(t("quellen.zeitraum"))}</td><td>${esc(zeitraum)}${q.zeit.twBis ? `<br><span class="pop-meta">${esc(t("quellen.tw_bis", { datum: datum(q.zeit.twBis) }))}</span>` : ""}</td></tr>
        <tr><td>${esc(t("quellen.umfang_titel"))}</td><td>${esc(umfang)}</td></tr>
      </table>
      ${lizenzen ? `<ul class="qz-lizenzen" lang="de">${lizenzen}</ul>` : ""}
      ${m.portal || sprung ? `<p class="detail-links">${m.portal ? `<a href="${esc(m.portal)}" target="_blank" rel="noopener">${esc(t("detail.herkunft_link"))}</a>` : ""}${sprung}</p>` : ""}
    </div>`;
  }

  function zeileHtml(q, achse, z, tag, gezeigt) {
    const fokus = z.fokus === q.code;
    const ohne = ohneText(q, z, tag);
    const zeitraum = q.familie === "k" ? jahreText(q.zeit.von, q.zeit.bis) : zeitraumText(q.zeit.von, q.zeit.bis);
    const art = artName(q.familie, themaVon(z));
    const titel = nurAusschnitt
      ? t("quellen.zeile", { quelle: q.name, art, zeitraum, stellen: stellenText(q.n), gesamt: zahl(q.gesamt) })
      : t("quellen.zeile_alle", { quelle: q.name, art, zeitraum, gesamt: stellenText(q.gesamt) });
    const offen = aufgeklappt.has(q.code);
    return `<div class="qz-zeile${fokus ? " is-fokus" : ""}${ohne ? " is-ohne" : ""}" data-quelle="${esc(q.code)}">
      <button type="button" class="qz-haupt" data-zeile aria-pressed="${fokus}" title="${esc(titel + (ohne ? ` (${ohne.lang})` : ""))}">
        <span class="qz-name"><span class="qz-ort" lang="de">${esc(q.ort)}</span><span class="qz-zusatz">${ohne ? esc(ohne.kurz) : `<span lang="de">${esc(q.zusatz || zeitraum)}</span>`}</span></span>
        <span class="qz-spur" aria-hidden="true">${spur(q, achse, z, tag, gezeigt)}</span>
        <span class="kz-n">${zahl(nurAusschnitt ? q.n : q.gesamt)}</span>
      </button>
      <button type="button" class="qz-mehr" data-mehr aria-expanded="${offen}" aria-label="${esc(t("quellen.mehr", { quelle: q.ort }))}" title="${esc(t("quellen.mehr", { quelle: q.ort }))}">›</button>
      ${offen ? details(q) : ""}
    </div>`;
  }

  function gruppen(liste, achse, z, tag, gezeigt) {
    let html = "";
    let ebene = null;
    for (const q of liste) {
      if (q.ebene !== ebene) {
        ebene = q.ebene;
        html += `<div class="qz-gruppe">${esc(t(`quellen.ebene.${ebene}`))}</div>`;
      }
      html += zeileHtml(q, achse, z, tag, gezeigt);
    }
    return html;
  }

  /** Zeile zur anderen Zählart: wie viele Quellen sie hier hat (ein Klick stellt um). */
  function andereZaehlart(z, ausschnitt) {
    const f = z.familie === "d" ? "k" : "d";
    const v = vorrat(f, null);
    if (!v) {
      if (f === "d") ladeDauer();
      return "";
    }
    const n = imAusschnitt(v, ausschnitt).drin.length;
    if (!n) return "";
    const text = t(`${ausschnitt ? "quellen.andere" : "quellen.andere_alle"}.${f}`, { quellen: quellenText(n) });
    return `<p class="qz-andere"><button type="button" class="link-knopf" data-familie-wechsel="${f}">${esc(text)} ›</button></p>`;
  }

  function zeichne({ oben = false } = {}) {
    if (el.hidden) return;
    const z = gibZustand();
    if (!mitPanel(z)) { schliesse(); return; }
    const scroll = el.scrollTop;
    const thema = themaVon(z);
    const familieName = t(z.familie === "d" ? "familie.d" : "familie.k");
    const art = artName(z.familie, thema);
    const kopf = (meta) => `
      <header class="detail-kopf">
        <div><div class="pop-eyebrow">${esc(`${familieName} · ${art}`)}</div>
        <h2 class="detail-titel">${esc(t(nurAusschnitt ? "quellen.panel_titel" : "quellen.panel_titel_alle"))}</h2>
        ${meta ? `<div class="pop-meta">${esc(meta)}</div>` : ""}</div>
        <button class="detail-zu" type="button" data-schliessen aria-label="${esc(t("schliessen"))}">×</button>
      </header>`;
    const v = vorrat(z.familie, thema);
    if (!v) {
      el.innerHTML = `${kopf("")}<div class="kz-hinweis" data-laedt>${esc(t("kommune.dauer_laedt"))}</div>`;
      return;
    }
    const ausschnitt = nurAusschnitt ? gibAusschnitt() : null;
    const a = imAusschnitt(v, ausschnitt);
    const tag = z.familie === "d" ? gibTag() : null;
    const gezeigt = z.familie === "d" && !tag ? gibGezeigteTage?.() : null;
    zeilen = new Map([...a.drin, ...a.ausserhalb].map((q) => [q.code, q]));
    const fokus = z.fokus
      ? `<div class="qz-fokus"><span>${esc(t("quellen.fokus", { quelle: name(z.familie, z.fokus) }))}</span><button type="button" data-fokus-aus aria-label="${esc(t("quellen.fokus_aus"))}" title="${esc(t("quellen.fokus_aus"))}">×</button></div>` : "";
    let liste = "";
    if (a.drin.length) {
      liste = `${achseHtml(a.achse)}${gruppen(a.drin, a.achse, z, tag, gezeigt)}`;
    } else {
      // nichts im Ausschnitt: die nächste Stelle dieser Zählart und Verkehrsart
      const n = naechste(v, gibMitte());
      liste = `<div class="qz-leer"><p>${esc(t("quellen.leer", { art, familie: familieName }))}</p>
        ${n ? `<button type="button" class="link-knopf" data-naechste data-lon="${n.lon}" data-lat="${n.lat}">${esc(t("quellen.naechste", { quelle: n.ort, km: zahl(Math.max(1, Math.round(n.km))) }))} ›</button>` : ""}</div>`;
    }
    const ausserhalb = ausschnitt && a.ausserhalb.length ? `
      <button type="button" class="link-knopf qz-ausserhalb" data-ausserhalb aria-expanded="${ausserhalbOffen}">${esc(t("quellen.ausserhalb", { quellen: quellenText(a.ausserhalb.length) }))} ${ausserhalbOffen ? "▾" : "▸"}</button>
      ${ausserhalbOffen ? `<div class="qz-ausserhalb-liste">${a.drin.length ? "" : achseHtml(a.achse)}${gruppen(a.ausserhalb, a.achse, z, tag, gezeigt)}</div>` : ""}` : "";
    el.innerHTML = `${kopf(`${quellenText(a.drin.length)} · ${stellenText(a.stellen)}`)}
      <label class="qz-nur"><input type="checkbox" data-nur${nurAusschnitt ? " checked" : ""}> ${esc(t("quellen.nur_ausschnitt"))}</label>
      ${fokus}
      ${liste}
      ${ausserhalb}
      ${andereZaehlart(z, ausschnitt)}
      <p class="kz-tipp">${esc(t(`quellen.tipp.${z.familie === "d" ? "d" : "k"}`))}</p>`;
    el.dataset.familie = z.familie;
    el.scrollTop = oben ? 0 : scroll;
  }

  let timer = null;
  /** Karte bewegt: neu zeichnen, sobald sie steht (nur, wenn das Panel offen ist). */
  function ausschnittGeaendert() {
    if (el.hidden) return;
    clearTimeout(timer);
    timer = setTimeout(() => zeichne(), 80);
  }

  return {
    zeige, schliesse, zeichne, zahlen, vorhanden, name, themaFuer, ausschnittGeaendert,
    get offen() { return !el.hidden; },
  };
}
