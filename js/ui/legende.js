// legende.js — die Legende rechts: Verkehrsart, Darstellung, Kennzahl, Klassen mit Zählern,
// Filter, Datenlage, Quellen. Setzt nur ZUSTAND und ruft `geaendert()`; was die Karte daraus
// macht, entscheidet main.js. Was unter dem Familien-Umschalter steht, folgt der Familie – außer
// der Datenlage: Die Kommunen stehen in beiden Ansichten, je Kommune der beste Stand beider
// Zählarten; was es dort je Zählart gibt, zeigt der Steckbrief (Klick auf die Kommune).
// Eine Auswahl der Quellen gibt es nicht mehr (bis November 2026: Häkchen je Kurzzeit-Quelle) –
// welche Quelle wo und für welchen Zeitraum zählt, zeigt das Panel „Quellen im Ausschnitt“
// (js/ui/quellen.js; Einstieg unter dem Familien-Umschalter, dort auch die Quelle im Fokus) und je
// Kommune der Steckbrief. Die Liste „Gezeigte Tage je Quelle“ (bis Dezember 2026) steht jetzt dort.
//
// data-tip nur an reinen Hinweis-Zeichen (ⓘ), nie an Bedienelementen: der Tooltip fängt
// Klicks darauf ab (Touch-Bedienung, js/ui/tooltip.js). Knöpfe tragen `title`.
// Texte der Oberfläche über t() (js/sprache/texte.js); nach einem Sprachwechsel baut
// `uebersetze()` die erzeugten Listen neu.
import { ARTEN, STUFENFARBEN, TAGE, THEMEN, kennzahlText, stufenFuer, stufenText } from "../data/modell.js";
import {
  DAUER_STUFEN, DAUER_THEMEN, gruppenName, hatThema, imJuengsten, kennzahlTextDauer, kennzahlTextJuengster,
  klassenDerQuellen, orteMitTageswerten, plusTage, quellenOhneTag, tageZwischen, tagtypen, tagtypenGruppiert,
  zeitraumText,
} from "../data/dauer.js";
import {
  MENGEN_THEMEN, abweichendeKennzahlen, anzahlObjekte, istModell, kennzahlName, legendenZeilen, modellQuellen, zoomAlle,
} from "../data/mengen.js";
import { DATENLAGE_KLASSEN } from "../map/ebenen.js";
import { anzahl, datum, t, wochentag, zahl } from "../sprache/texte.js";
import { lizenzHtml, ohneLizenzHtml } from "./lizenz.js";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

/** Ein Eintrag unter „Quellen & Lizenzen“: Titel (Link zur Herkunft), Herausgeber, Lizenz – bei einer
 *  Quelle ohne Lizenz dazu, wie die Kommune die Werte herausgegeben hat, und „Entfernen lassen“. */
const lizenzEintrag = (l) => `<li>${l.herkunft_url ? `<a href="${esc(l.herkunft_url)}" target="_blank" rel="noopener">${esc(l.titel)}</a>` : esc(l.titel)}${l.herausgeber ? `, ${esc(l.herausgeber)}` : ""} – ${lizenzHtml(l)}${ohneLizenzHtml(l)}</li>`;

/** Gemeindegrenzen (dauer/index.json, `gemeinden`): wofür, Quelle, Lizenz und der Quellenvermerk –
 *  „BKG“ und die Lizenz darin verlinkt, wie es die Nutzungsbedingungen des BKG verlangen. */
function gemeindenEintrag(g) {
  if (!g) return "";
  const link = (url, text) => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(text)}</a>`;
  // URLs im Vermerk (Datenquellen) als Link, im übrigen Text „BKG“ und der Name der Lizenz
  const vermerk = String(g.quellenvermerk ?? "").split(/(https:\/\/\S+)/).map((x, i) => (i % 2 ? link(x, x)
    : esc(x).replace("BKG", link(g.herausgeber_url, "BKG")).replace(esc(g.lizenz), link(g.lizenz_url, g.lizenz)))).join("");
  return `
      <div class="quelle-eintrag" id="quelle-gemeinden">
        <div class="quelle-name">${esc(t("quellen.gemeinden"))}</div>
        <div class="pop-meta">${esc(t("quellen.gemeinden_text"))}</div>
        <ul lang="de">${lizenzEintrag(g)}<li>${vermerk}</li></ul>
      </div>`;
}

const $ = (id) => document.getElementById(id);

/** Legende auf- oder zuklappen (Klasse, Pfeil, aria-expanded) – von js/ui/platz.js, wenn eine
 *  Seitenleiste Platz braucht. Von Hand (Titelzeile) meldet die Legende das als Ereignis
 *  „legende-klappt“ (detail.vonHand), damit platz.js dann nichts mehr von selbst ändert. */
export function klappeLegende(zu) {
  const legende = $("legend");
  if (!legende || legende.classList.contains("collapsed") === zu) return;
  legende.classList.toggle("collapsed", zu);
  const pfeil = legende.querySelector(".toggle-root");
  pfeil?.classList.toggle("open", !zu);
  pfeil?.setAttribute("aria-expanded", String(!zu));
}

const MODUS_TIPS = { "sv.anteil": "modus.sv.anteil_tip", "rad.anteil": "modus.rad.anteil_tip" };

function setzeChips(container, attr, wert) {
  container.querySelectorAll(`[data-${attr}]`).forEach((b) => {
    const an = b.dataset[attr] === wert;
    b.classList.toggle("is-active", an);
    b.setAttribute("aria-checked", String(an));
  });
}

export function erstelleLegende({ manifest, daten, zustand, geaendert, datenlage, familieWechseln, tagWechseln, dauerModus, oeffneQuellen, fokusAus, gibZoom = () => 0 }) {
  const legende = $("legend");
  let dauer = null; // entpackte dauer/index.json, sobald geladen
  let dauerDa = false; // gibt es Dauerzählstellen (HEAD auf dauer/index.json)?
  let tagJetzt = null; // gezeigter Tag der Dauerzählstellen
  let mengen = null; // entpackte mengen/index.json, sobald geladen
  let mengenDa = false; // gibt es Verkehrsmengen (HEAD auf mengen/index.json)?
  let vorhanden = null; // was es im Ausschnitt gibt (main.js): { familien: {k, d, v}, themen: {…} }

  // Ein-/Ausklappen: Wurzel und Abschnitte (Zustand als Klasse, CSS entscheidet)
  legende.addEventListener("click", (e) => {
    const kopf = e.target.closest("[data-toggle]");
    if (!kopf || e.target.closest("input, label, .info-icon, .sprachwahl")) return;
    const ziel = kopf.dataset.toggle === "legend-root" ? legende : kopf.closest(".legend-section");
    const zu = ziel.classList.toggle("collapsed");
    const pfeil = kopf.querySelector(".toggle-arrow");
    pfeil?.classList.toggle("open", !zu);
    pfeil?.setAttribute("aria-expanded", String(!zu));
    if (ziel === legende) legende.dispatchEvent(new CustomEvent("legende-klappt", { detail: { zu, vonHand: true } }));
  });
  if (legende.classList.contains("collapsed")) {
    legende.querySelector(".toggle-root")?.classList.remove("open");
  }

  for (const [id, feld] of [["thema-chips", "thema"], ["modus-chips", "modus"], ["art-chips", "art"]]) {
    $(id).addEventListener("click", (e) => {
      const b = e.target.closest(`[data-${feld}]`);
      if (!b) return;
      if (feld === "modus") zustand.modus[zustand.thema] = b.dataset.modus;
      else if (feld === "thema" && zustand.familie === "d") zustand.dthema = b.dataset.thema;
      else if (feld === "thema" && zustand.familie === "v") zustand.vthema = b.dataset.thema;
      else zustand[feld] = b.dataset[feld];
      zeichne();
      geaendert();
    });
  }

  // Quellen im Ausschnitt (Panel) und die Quelle im Fokus (× zeigt wieder alle)
  $("quellen-einstieg").addEventListener("click", () => oeffneQuellen?.());
  $("quellen-fokus-aus").addEventListener("click", () => fokusAus?.());

  // Familie: Kurzzeitzählungen | Dauerzählstellen | Verkehrsmengen (das Laden übernimmt main.js)
  $("familie-chips").addEventListener("click", (e) => {
    const b = e.target.closest("[data-familie]");
    if (!b || b.disabled || b.dataset.familie === zustand.familie) return;
    familieWechseln?.(b.dataset.familie);
  });

  // Tag der Dauerzählstellen: je Stelle der jüngste Schultag (j) oder ein Tag für alle (t) –
  // dann Pfeile, Datumsfeld, Regler über den ganzen Zeitraum
  $("dauer-modus").addEventListener("click", (e) => {
    const b = e.target.closest("[data-dmodus]");
    if (b) dauerModus?.(b.dataset.dmodus);
  });
  legende.querySelectorAll("[data-schritt]").forEach((b) => b.addEventListener("click", () => {
    if (dauer && tagJetzt) tagWechseln?.(plusTage(tagJetzt, Number(b.dataset.schritt)));
  }));
  $("dauer-quellen").addEventListener("click", (e) => {
    const b = e.target.closest("[data-sprung]");
    if (b) tagWechseln?.(b.dataset.sprung);
  });
  $("dauer-datum").addEventListener("change", (e) => {
    if (e.target.value) tagWechseln?.(e.target.value);
  });
  let reglerTimer = null;
  $("dauer-regler").addEventListener("input", (e) => {
    if (!dauer) return;
    const iso = plusTage(dauer.von, Number(e.target.value));
    $("dauer-tag-wert").textContent = tagText(iso);
    clearTimeout(reglerTimer);
    reglerTimer = setTimeout(() => tagWechseln?.(iso), 120);
  });

  // Jahre: zwei Regler übereinander
  const von = $("jahr-von");
  const bis = $("jahr-bis");
  for (const r of [von, bis]) {
    r.min = daten.jahre[0];
    r.max = daten.jahre[1];
    r.step = 1;
  }
  const jahre = (e) => {
    let a = Number(von.value);
    let b = Number(bis.value);
    if (a > b) {
      if (e?.target === von) b = a; else a = b;
    }
    zustand.jahre = [a, b];
    zeichneJahre();
    geaendert();
  };
  von.addEventListener("input", jahre);
  bis.addEventListener("input", jahre);

  $("tage-liste").addEventListener("change", (e) => {
    const tag = e.target.dataset.tag;
    if (!tag) return;
    if (e.target.checked) zustand.tage.add(tag); else zustand.tage.delete(tag);
    geaendert();
  });
  $("toggle-uebertragen").addEventListener("change", (e) => {
    zustand.uebertragen = e.target.checked;
    geaendert();
  });
  $("toggle-datenlage").addEventListener("change", (e) => {
    zustand.datenlage = e.target.checked;
    zeichne(); // die Stände auf- bzw. zuklappen – in jeder Zählart
    geaendert();
  });

  /** Erzeugte Listen mit Texten der Oberfläche (beim Start und nach einem Sprachwechsel). */
  function uebersetze() {
    // Zähltage
    $("tage-liste").innerHTML = Object.entries(TAGE).map(([k, name]) => `
      <label class="legend-item legend-item--check"><span class="label-wrapper">
        <input type="checkbox" data-tag="${k}"> ${esc(name)}</span><span class="count-badge" id="tag-n-${k}">0</span></label>`).join("");

    // Quellen & Lizenzen aus dem Manifest (Beschreibungen der Quellen bleiben deutsch)
    const deutsch = t("quellen.deutsch");
    $("quellen-text").innerHTML = (deutsch ? `<div class="pop-meta">${esc(deutsch)}</div>` : "") + manifest.quellen.map((q) => `
      <div class="quelle-eintrag">
        <div class="quelle-name">${esc(q.name)} <span class="pop-meta">${esc(t("quellen.umfang", { zaehlungen: zahl(q.zaehlungen), stellen: zahl(q.stellen) }))}${q.von ? `, ${q.von === q.bis ? q.von : `${q.von}–${q.bis}`}` : ""}</span></div>
        <div class="pop-meta" lang="de">${esc(q.art ?? "")}${q.weg ? ` · ${esc(q.weg)}` : ""}</div>
        ${q.ohne_lage ? `<div class="pop-meta">${esc(t("quellen.ohne_lage", { n: zahl(q.ohne_lage) }))}</div>` : ""}
        <ul lang="de">${q.lizenzen.map(lizenzEintrag).join("")}</ul>
      </div>`).join("") + `<div class="pop-meta">${esc(t("quellen.karte", { datum: datum(manifest.erzeugt) }))}</div>`;
    zeichne();
  }

  /** "Do. 26.06.2025 · Schultag" für den Tag der Dauerzählstellen; unterscheiden sich die
   *  Länder der Quellen an dem Tag: "… · BE Schultag, HH Ferien", bei vielen Ländern (Quelle des
   *  Bundes) je Typ: "… · Schultag: BE, BW, …; Ferien: BY, HH". */
  function tagText(iso) {
    const typen = tagtypen(dauer, iso);
    const text = typen.length > 3
      ? tagtypenGruppiert(typen).map((x) => `${TAGE[x.typ]}: ${x.laender.join(", ")}`).join("; ")
      : typen.map((x) => (x.land ? `${x.land} ${TAGE[x.typ]}` : TAGE[x.typ])).join(", ");
    return `${wochentag(iso)} ${datum(iso)} · ${text}`;
  }

  function zeichneJahre() {
    $("jahre-wert").textContent = zustand.jahre[0] === zustand.jahre[1]
      ? String(zustand.jahre[0]) : `${zustand.jahre[0]}–${zustand.jahre[1]}`;
  }

  /** Text und Tooltip-Schlüssel setzen (data-i18n-attr, damit der Sprachumschalter sie mitnimmt). */
  function setzeTip(el, schluessel) {
    el.dataset.tip = t(schluessel);
    el.dataset.i18nAttr = `data-tip:${schluessel}`;
  }

  /** Datenlage: Klassen der Kommunen über beide Zählarten mit Zählern (`klasse`, ebenen.js). */
  function zeichneDatenlage() {
    $("datenlage-legende").innerHTML = DATENLAGE_KLASSEN.map((k) => {
      const n = datenlage.features.filter((f) => f.properties.klasse === k.id).length;
      return `
      <div class="legend-item"><span class="label-wrapper"><span class="punkt" style="background:${k.farbe}"></span>${esc(k.name)}</span>
      <span class="count-badge">${zahl(n)}</span></div>`;
    }).join("");
  }

  /**
   * Chips, zu denen es im Ausschnitt Daten gibt (Zählart, Verkehrsart der gewählten Zählart): ganz
   * leicht blau (`hat-daten`, style.css), im Tooltip „Im Kartenausschnitt vorhanden“. Der Tooltip
   * baut sich aus dem Schlüssel in data-i18n-attr neu auf – so bleibt er nach dem Sprachwechsel richtig.
   */
  function zeigeVorhanden() {
    const setze = (b, da) => {
      b.classList.toggle("hat-daten", da);
      const schluessel = /(?:^|;)title:([^;]+)/.exec(b.dataset.i18nAttr ?? "")?.[1];
      const titel = [schluessel ? t(schluessel) : "", da ? t("legende.im_ausschnitt") : ""].filter(Boolean).join("\n");
      if (titel) b.title = titel; else b.removeAttribute("title");
    };
    $("familie-chips").querySelectorAll("[data-familie]").forEach((b) => setze(b, !b.disabled && Boolean(vorhanden?.familien?.[b.dataset.familie])));
    $("thema-chips").querySelectorAll("[data-thema]").forEach((b) => setze(b, Boolean(vorhanden?.themen?.[b.dataset.thema])));
  }

  /** Was es im Ausschnitt gibt (main.js, nach jeder Bewegung der Karte und jedem Umschalten). */
  function setzeVorhanden(x) {
    vorhanden = x;
    zeigeVorhanden();
  }

  /** Statische Teile nach Zustand (Chips, Regler, Häkchen). */
  function zeichne() {
    const d = zustand.familie === "d";
    const v = zustand.familie === "v";
    // Dauerzählstellen im Standard: je Stelle ihr jüngster Schultag (ohne Tagwahl)
    const j = d && dauer != null && imJuengsten(dauer, zustand);
    setzeChips($("familie-chips"), "familie", zustand.familie);
    $("familie-chips").querySelector('[data-familie="d"]').disabled = !dauerDa;
    $("familie-chips").querySelector('[data-familie="v"]').disabled = !mengenDa;
    $("thema-chips").querySelectorAll("[data-thema]").forEach((b) => {
      if (v) b.hidden = !(b.dataset.thema in MENGEN_THEMEN);
      else b.hidden = d ? !(b.dataset.thema in DAUER_THEMEN) || (dauer != null && !hatThema(dauer, b.dataset.thema))
        : !(b.dataset.thema in THEMEN);
    });
    // Schwerverkehr: bei den Dauerzählstellen EIN Chip für die Klassen der Detektoren – Lkw oder
    // Schwerverkehr, je Stelle ihre – nicht der gezählte Schwerverkehr der Kurzzeitzählungen
    const sv = $("thema-chips").querySelector('[data-thema="sv"]');
    sv.dataset.i18n = d ? "gruppe.schwer" : "gruppe.sv";
    const svTip = d ? "thema.schwer_tip" : v ? "thema.sv_mengen_tip" : "thema.sv_tip";
    sv.dataset.i18nAttr = `title:${svTip}`;
    sv.textContent = t(sv.dataset.i18n);
    sv.title = t(svTip);
    $("art-wahl").hidden = d || v;
    $("dauer-tag").hidden = !d;
    $("dauer-modus").hidden = !dauer?.juengster;
    setzeChips($("dauer-modus"), "dmodus", j ? "j" : "t");
    $("dauer-tag-einzeln").hidden = j;
    legende.querySelector('[data-section="filter"]').hidden = d || v;
    $("fc-zaehlungen-stat").hidden = v;
    $("fc-zaehlungen-name").dataset.i18n = d ? "dauer.zaehler.voll" : "zaehler.zaehlungen";
    $("fc-zaehlungen-name").textContent = t($("fc-zaehlungen-name").dataset.i18n);
    const zj = j ? "_j" : "";
    setzeTip($("fc-stellen-stat"), v ? "mengen.zaehler" : d ? `dauer.zaehler.stellen_tip${zj}` : "zaehler.stellen_tip");
    setzeTip($("fc-zaehlungen-stat"), d ? `dauer.zaehler.voll_tip${zj}` : "zaehler.zaehlungen_tip");
    const knopf = $("export-csv");
    knopf.hidden = v; // für die Verkehrsmengen kein CSV – die Werte stehen bei den Quellen
    const [label, titel] = d ? [`dauer.export.label${zj}`, `dauer.export.titel${zj}`] : ["export.label", "export.titel"];
    knopf.title = t(titel);
    knopf.setAttribute("aria-label", t(label));
    knopf.dataset.i18nAttr = `aria-label:${label};title:${titel}`;
    zeichneDatenlage();
    // Datenlage je Kommune: nur die Zeile mit dem Häkchen, die Stände erst, wenn sie an ist; bei
    // den Verkehrsmengen gar nicht (sie kennt nur Kurzzeitzählungen und Dauerzählstellen)
    $("toggle-datenlage").checked = zustand.datenlage;
    legende.querySelector('[data-section="datenlage"]').hidden = v;
    $("datenlage-legende").hidden = !zustand.datenlage;
    $("datenlage-hinweis").hidden = !zustand.datenlage;
    zeigeVorhanden();
    if (d || v) {
      setzeChips($("thema-chips"), "thema", d ? zustand.dthema : zustand.vthema);
      $("modus-chips").hidden = true;
      return;
    }
    setzeChips($("thema-chips"), "thema", zustand.thema);
    const modi = Object.entries(THEMEN[zustand.thema].modi);
    $("modus-chips").hidden = modi.length < 2;
    $("modus-chips").innerHTML = modi.map(([id, m]) => {
      const tip = MODUS_TIPS[`${zustand.thema}.${id}`];
      return `<button type="button" class="legend-chip" data-modus="${id}" role="radio"${tip ? ` title="${esc(t(tip))}"` : ""}>${esc(m.name)}</button>`;
    }).join("");
    setzeChips($("modus-chips"), "modus", zustand.modus[zustand.thema]);
    setzeChips($("art-chips"), "art", zustand.art);
    von.value = zustand.jahre[0];
    bis.value = zustand.jahre[1];
    zeichneJahre();
    legende.querySelectorAll("[data-tag]").forEach((c) => { c.checked = zustand.tage.has(c.dataset.tag); });
    $("toggle-uebertragen").checked = zustand.uebertragen;
  }

  /** Klassenzeilen mit Zählern (nach jedem Filterwechsel). */
  function zeichneKlassen(n, zahlen) {
    const modus = zustand.modus[zustand.thema];
    const grenzen = stufenFuer(zustand.thema, modus, zustand.art);
    const zeilen = stufenText(grenzen, modus).map((name, i) => ({ farbe: STUFENFARBEN[i], name, n: n[String(i)] ?? 0, groesse: i }));
    zeilen.reverse();
    zeilen.push({
      name: t("klasse.nicht", { art: ARTEN[zustand.art] }),
      n: n["-1"] ?? 0,
      hohl: true,
      tip: t("klasse.nicht_tip"),
    });
    $("klassen-legende").innerHTML = `<div class="legend-hint legend-hint--titel">${esc(kennzahlText(zustand.thema, modus, zustand.art))}</div>` + zeilen.map((z) => `
      <div class="legend-item"><span class="label-wrapper">
        <span class="punkt${z.hohl ? " punkt--hohl" : ""}" style="${z.farbe ? `background:${z.farbe};` : ""}${z.groesse != null ? `--g:${z.groesse}` : ""}"></span>
        ${esc(z.name)}${z.tip ? ` <span class="info-icon" data-tip="${esc(z.tip)}">i</span>` : ""}</span>
        <span class="count-badge">${zahl(z.n)}</span></div>`).join("");
    $("fc-stellen").textContent = zahl(zahlen.stellen);
    $("fc-zaehlungen").textContent = zahl(zahlen.zaehlungen);
    for (const [k, v] of Object.entries(zahlen.tage)) {
      const el = $(`tag-n-${k}`);
      if (el) el.textContent = zahl(v);
    }
  }

  /**
   * Klassenzeilen und Zähler der Dauerzählstellen: am gewählten Tag (`iso`) oder – iso null – je
   * Stelle am jüngsten Schultag (`eintraege` mit dem Tag je Stelle).
   */
  function zeichneDauer(iso, zahlen, eintraege = []) {
    tagJetzt = iso;
    const j = iso == null;
    const thema = zustand.dthema;
    const grenzen = DAUER_STUFEN[thema];
    const zeilen = stufenText(grenzen, "menge").map((name, i) => ({ farbe: STUFENFARBEN[i], name, n: zahlen.klassen[String(i)] ?? 0, groesse: i }));
    zeilen.reverse();
    zeilen.push({ name: t(j ? "dauer.nicht_j" : "dauer.nicht"), n: zahlen.klassen["-1"] ?? 0, hohl: true, tip: t(j ? "dauer.nicht_j_tip" : "dauer.nicht_tip") });
    const name = DAUER_THEMEN[thema].name;
    // Lkw/Schwerverkehr: welche Stadt welche Klasse zählt (je Stelle ihre, nie zusammengezählt)
    const klassen = klassenDerQuellen(dauer, thema);
    const klassenText = klassen.map((k) => `${gruppenName(k.gruppe)}: ${k.orte.join(", ")}`).join(" · ");
    // Quellen nur mit Tageswerten (ohne Stunden): Werte wie geliefert, Vollständigkeit nicht prüfbar
    const twOrte = orteMitTageswerten(dauer, eintraege);
    $("klassen-legende").innerHTML = `<div class="legend-hint legend-hint--titel">${esc(j ? kennzahlTextJuengster(name) : kennzahlTextDauer(name, datum(iso)))}</div>`
      + (klassen.length ? `<div class="legend-hint dauer-klassen">${esc(t("dauer.klassen", { klassen: klassenText }))} <span class="info-icon" data-tip="${esc(t("dauer.klassen_tip"))}">i</span></div>` : "")
      + (twOrte.length ? `<div class="legend-hint dauer-tw">${esc(t("dauer.tw_hinweis", { orte: twOrte.join(", ") }))} <span class="info-icon" data-tip="${esc(t("dauer.tw_hinweis_tip"))}">i</span></div>` : "")
      + zeilen.map((z) => `
      <div class="legend-item"><span class="label-wrapper">
        <span class="punkt${z.hohl ? " punkt--hohl" : ""}" style="${z.farbe ? `background:${z.farbe};` : ""}${z.groesse != null ? `--g:${z.groesse}` : ""}"></span>
        ${esc(z.name)}${z.tip ? ` <span class="info-icon" data-tip="${esc(z.tip)}">i</span>` : ""}</span>
        <span class="count-badge">${zahl(z.n)}</span></div>`).join("");
    if (j) {
      // je Quelle die gezeigten Tage stehen im Panel „Quellen im Ausschnitt“ (Strich auf dem Zeitstrahl)
      $("dauer-quellen").hidden = true;
      $("dauer-quellen").innerHTML = "";
    } else {
      $("dauer-tag-wert").textContent = tagText(iso);
      $("dauer-datum").value = iso;
      $("dauer-regler").value = String(tageZwischen(dauer.von, iso));
      legende.querySelector('[data-schritt="-1"]').disabled = iso <= dauer.von;
      legende.querySelector('[data-schritt="1"]').disabled = iso >= dauer.bis;
      // Quellen mit dieser Verkehrsart, die an dem Tag keine Werte haben: Zeitraum und Sprung
      const ohne = quellenOhneTag(dauer, thema, iso);
      $("dauer-quellen").hidden = !ohne.length;
      $("dauer-quellen").innerHTML = ohne.map((o) => `
      <div class="dauer-quelle"><span>${esc(t("dauer.ohne_tag", { quelle: o.quelle.name, von: datum(o.von), bis: datum(o.bis) }))}</span>
        <button type="button" class="link-knopf" data-sprung="${esc(o.sprung)}">${esc(t("dauer.springen", { datum: datum(o.sprung) }))}</button></div>`).join("");
    }
    $("fc-stellen").textContent = zahl(zahlen.stellen);
    $("fc-zaehlungen").textContent = zahl(zahlen.vollstaendig);
  }

  /**
   * Klassenzeilen der Verkehrsmengen: Kennwerte der Quellen auf eigener Farbskala (Linien), dazu
   * der Hinweis, dass es keine gezählten Tage sind, und welche Quellen eine andere Kennzahl als
   * den DTV nennen. Zähler: Abschnitte und Zählstellen in den Daten (die Kacheln zählt niemand).
   */
  /** Hinweis „nur das Hauptnetz“ nur, solange die Karte nicht alles zeigt (Zoom der Leiter). */
  const zeigeZoomHinweis = () => Boolean(mengen) && gibZoom() < zoomAlle(mengen);

  /** Nach jedem Zoom: den Hinweis „nur das Hauptnetz“ zeigen oder verbergen. */
  function zoomGeaendert() {
    const el = document.getElementById("mengen-zoom-hinweis");
    if (el) el.hidden = !zeigeZoomHinweis();
  }

  function zeichneMengen() {
    if (!mengen) return;
    const thema = zustand.vthema in MENGEN_THEMEN ? zustand.vthema : "kfz";
    const andere = abweichendeKennzahlen(mengen)
      .map((x) => `${kennzahlName(x.kennzahl)}: ${x.quellen.join(", ")}`).join(" · ");
    const modell = modellQuellen(mengen).join(", ");
    $("klassen-legende").innerHTML = `<div class="legend-hint legend-hint--titel">${esc(t("mengen.titel", { thema: MENGEN_THEMEN[thema].name }))}</div>`
      + `<div class="legend-hint mengen-hinweis">${esc(t("mengen.hinweis"))} <span class="info-icon" data-tip="${esc(t("mengen.hinweis_tip"))}">i</span></div>`
      + (andere ? `<div class="legend-hint mengen-andere" lang="de">${esc(t("mengen.abweichend", { liste: andere }))}</div>` : "")
      + (modell ? `<div class="legend-hint mengen-modell" lang="de">${esc(t("mengen.modell_legende", { liste: modell }))} <span class="info-icon" data-tip="${esc(t("mengen.modell_tip"))}">i</span></div>` : "")
      + legendenZeilen(thema).map((z) => `
      <div class="legend-item"><span class="label-wrapper">
        <span class="linie${z.ohne ? " linie--ohne" : ""}" style="background:${z.farbe};${z.stufe != null ? `--g:${z.stufe}` : ""}"></span>
        ${esc(z.name)}</span></div>`).join("")
      + `<div class="legend-hint" id="mengen-zoom-hinweis"${zeigeZoomHinweis() ? "" : " hidden"}>${esc(t("mengen.zoom"))}</div>`;
    $("fc-stellen").textContent = zahl(anzahlObjekte(mengen));
  }

  /** Verkehrsmengen bekannt machen: verfügbar (HEAD) bzw. geladen (Quellen). */
  function setzeMengen({ da, m }) {
    if (da != null) mengenDa = da;
    if (m) {
      mengen = m;
      zeichneQuellenMengen();
    }
    zeichne();
  }

  function zeichneQuellenMengen() {
    $("quellen-mengen")?.remove();
    if (!mengen) return;
    const block = document.createElement("div");
    block.id = "quellen-mengen";
    const umfang = (q) => [q.linien ? t("quellen.mengen_linien", { n: zahl(q.linien) }) : "",
      q.punkte ? t("quellen.mengen_punkte", { n: zahl(q.punkte) }) : ""].filter(Boolean).join(", ");
    const jahre = (q) => (q.jahre ? (q.jahre[0] === q.jahre[1] ? String(q.jahre[0]) : `${q.jahre[0]}–${q.jahre[1]}`) : "");
    block.innerHTML = `<div class="legend-section-subtitle">${esc(t("quellen.mengen"))}</div>`
      + (mengen.erzeugt ? `<div class="pop-meta">${esc(t("quellen.mengen_stand", { datum: datum(mengen.erzeugt) }))}</div>` : "")
      + mengen.quellen.map((q) => `
      <div class="quelle-eintrag">
        <div class="quelle-name">${esc(q.name)}${istModell(q) ? ` <span class="modell-marke">${esc(t("mengen.modell_marke"))}</span>` : ""} <span class="pop-meta">${esc(t("quellen.mengen_umfang", { anzahl: umfang(q), kennzahl: kennzahlName(q.kennzahl), jahre: jahre(q) }))}</span></div>
        ${istModell(q) ? `<div class="pop-meta mengen-modell" lang="de">${esc(q.modell)}</div>` : ""}
        <div class="pop-meta" lang="de">${esc(q.art ?? "")}${q.weg ? ` · ${esc(q.weg)}` : ""}</div>
        <ul lang="de">${q.lizenzen.map(lizenzEintrag).join("")}</ul>
      </div>`).join("");
    const ziel = $("quellen-text");
    ziel.insertBefore(block, ziel.lastElementChild);
  }

  /** Dauerzählstellen bekannt machen: verfügbar (HEAD) bzw. geladen (Zeitraum, Quellen). */
  function setzeDauer({ da, d }) {
    if (da != null) dauerDa = da;
    if (d) {
      dauer = d;
      for (const el of [$("dauer-datum"), $("dauer-regler")]) {
        el.min = el === $("dauer-datum") ? d.von : "0";
        el.max = el === $("dauer-datum") ? d.bis : String(tageZwischen(d.von, d.bis));
      }
      $("dauer-regler").step = "1";
      zeichneQuellenDauer();
    }
    zeichne();
  }

  function zeichneQuellenDauer() {
    $("quellen-dauer")?.remove();
    if (!dauer) return;
    const block = document.createElement("div");
    block.id = "quellen-dauer";
    block.innerHTML = `<div class="legend-section-subtitle">${esc(t("quellen.dauer"))}</div>`
      + (dauer.erzeugt ? `<div class="pop-meta">${esc(t("quellen.dauer_stand", { datum: datum(dauer.erzeugt) }))}</div>` : "")
      + dauer.quellenMeta.map((q) => `
      <div class="quelle-eintrag">
        <div class="quelle-name">${esc(q.name)} <span class="pop-meta">${esc(t("quellen.dauer_umfang", { stellen: zahl(q.stellen), zeitraum: zeitraumText(q.von, q.bis) }))}</span></div>
        <div class="pop-meta" lang="de">${esc(q.art ?? "")}${q.weg ? ` · ${esc(q.weg)}` : ""}</div>
        <ul lang="de">${q.lizenzen.map(lizenzEintrag).join("")}</ul>
      </div>`).join("")
      + gemeindenEintrag(dauer.gemeinden);
    const ziel = $("quellen-text");
    ziel.insertBefore(block, ziel.lastElementChild);
  }

  /** Einstieg ins Panel: Quellen und Stellen im sichtbaren Teil der Karte (null: noch nichts zu zählen). */
  function setzeEinstieg(z) {
    const knopf = $("quellen-einstieg");
    knopf.hidden = !z;
    if (!z) return;
    knopf.textContent = `${z.quellen ? t("quellen.einstieg", { quellen: anzahl(z.quellen, "quellen.anzahl"), stellen: anzahl(z.stellen, "quellen.stellen") }) : t("quellen.einstieg_leer")} ›`;
  }

  /** Quelle im Fokus: Name als Chip mit ×, null: alle Quellen. */
  function setzeFokus(name) {
    $("quellen-fokus").hidden = !name;
    $("quellen-fokus-text").textContent = name ? t("quellen.fokus", { quelle: name }) : "";
  }

  function hinweis(text) {
    $("familie-hinweis").textContent = text ?? "";
    $("familie-hinweis").hidden = !text;
  }

  uebersetze();
  return {
    zeichne, zeichneKlassen, zeichneDauer, setzeDauer, zeichneMengen, setzeMengen, zoomGeaendert,
    setzeEinstieg, setzeFokus, setzeVorhanden, hinweis,
    uebersetze() { uebersetze(); zeichneQuellenDauer(); zeichneQuellenMengen(); },
  };
}
