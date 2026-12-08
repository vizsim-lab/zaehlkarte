// dauerdetail.js — Seitenleiste einer Dauerzählstelle: Tagessummen über die ganze Reihe,
// Tagesgang des gezeigten Tags (im Standard ihr jüngster Schultag, sonst der gewählte), Herkunft,
// Lizenz und CSV.
//
// Nur gezählte Werte: eine Tagessumme gibt es nur, wenn jede Stunde des Tages gezählt ist;
// sonst steht da, wie viele Stunden fehlen. Texte aus den Daten (Straßen, Richtungen,
// Hinweise der Stammdaten) sind fremd: immer über esc() ins HTML, lang="de".
import { ladeDauer } from "../data/laden.js";
import {
  DAUER_GRUPPEN, amSelbenPunkt, ausTageswert, gruppeFuer, gruppenName, hatGruppe, imJuengsten, juengsterVon, plusTage, stundenAm,
  ort, stundenDesTags, tagAusDetail, tageZwischen, tagtyp, zeitraumText,
} from "../data/dauer.js";
import { TAGE } from "../data/modell.js";
import { datum, t, uhr, wochentag, zahl } from "../sprache/texte.js";
import { TG, TR_FARBEN, tagesgang, tagesreihe } from "./diagramme.js";
import { kommuneLink, quelleLink } from "./detail.js";
import { lizenzHtml, ohneLizenzHtml } from "./lizenz.js";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
// Farben der Reihen im Tagesgang nach Reihenfolge der Gruppen der Stelle (wie bei den
// Kurzzeitzählungen: erste Reihe blau, zweite orange)
const FARBEN = ["#2a78d6", "#eb6834", "#1f9e6e", "#8a5cd1"];

export function erstelleDauerDetail({ gibDauer, gibZustand, gibTag, kommuneVon, beiKommune, beiQuelle, beiTag, beiStelle, beiSchliessen }) {
  const el = document.getElementById("dauer-detail");
  let stelle = null;
  let detail = null;
  let fehler = null;
  let ladeNr = 0;

  el.addEventListener("click", (e) => {
    if (e.target.closest("[data-schliessen]")) { schliesse(); return; }
    const kommune = e.target.closest("[data-kommune]");
    if (kommune) { beiKommune?.(kommune.dataset.kommune); return; }
    const quelle = e.target.closest("[data-quelle-link]");
    if (quelle) { beiQuelle?.(quelle.dataset.quelleLink); return; }
    const andere = e.target.closest("[data-stelle]");
    if (andere) {
      const s = gibDauer()?.jeId.get(andere.dataset.stelle);
      if (s && s.id !== stelle?.id) beiStelle?.(s);
      return;
    }
    if (e.target.closest("[data-csv-tage]")) { csvTage(); return; }
    if (e.target.closest("[data-csv-stunden]")) csvStunden();
  });

  async function zeige(s) {
    stelle = s;
    detail = null;
    fehler = null;
    el.hidden = false;
    const nr = ++ladeNr;
    zeichne();
    try {
      const d = gibDauer();
      const chunk = await ladeDauer(d.dateien.details.replace("{n}", String(s.chunk)));
      if (nr !== ladeNr) return;
      detail = chunk.stellen[s.id] ?? null;
    } catch (err) {
      if (nr !== ladeNr) return;
      fehler = err.message;
    }
    zeichne();
  }

  function schliesse() {
    if (el.hidden) return;
    el.hidden = true;
    stelle = null;
    detail = null;
    ladeNr += 1;
    beiSchliessen?.();
  }

  const quelle = (d) => d.quellenMeta.find((q) => q.code === stelle.quelle);

  function zeichne() {
    if (!stelle) return;
    const d = gibDauer();
    const z = gibZustand();
    const tag = gibTag(stelle);
    // Standardansicht: der Tag ist der jüngste vollständig gezählte Schultag der Stelle (ohne
    // einen solchen ihr letzter vollständiger Tag – dann ohne den Hinweis)
    const juengster = imJuengsten(d, z) && stelle.gruppen.some((x) => juengsterVon(d, stelle, x)?.[0] === tag);
    // der jüngste Schultag mit einem Tageswert der Quelle: „vollständig gezählt“ lässt sich nicht prüfen
    const juengsterTw = juengster && stelle.gruppen.some((x) => juengsterVon(d, stelle, x)?.[0] === tag && ausTageswert(d, stelle, x, tag));
    const q = quelle(d);
    // mehrere Stellen am selben Punkt (alle Richtungen eines Sensors): hier umschalten, in der
    // Karte liegen sie übereinander
    const punkt = amSelbenPunkt(d, stelle);
    const umschalter = punkt.length > 1 ? `
          <div class="dd-punkt" role="group" aria-label="${esc(t("dd.am_punkt"))}">
            <span>${esc(t("dd.am_punkt"))}</span>
            ${punkt.map((s) => `<button type="button" class="legend-chip${s.id === stelle.id ? " is-active" : ""}" data-stelle="${esc(s.id)}" aria-pressed="${s.id === stelle.id}" lang="de">${esc(s.richtung || s.id.split(":").slice(1).join(":"))}</button>`).join("")}
          </div>` : "";
    const kopf = `
      <header class="detail-kopf">
        <div>
          <div class="pop-eyebrow">${esc(t("dd.typ"))} · ${esc(q?.name ?? stelle.quelle)} · ${esc(stelle.id.split(":").slice(1).join(":"))}</div>
          <h2 class="detail-titel">${esc(stelle.name)}</h2>
          <div class="pop-meta" lang="de">${esc([stelle.abschnitt, stelle.richtung].filter(Boolean).join(" · "))}</div>
          ${kommuneLink(kommuneVon?.(stelle))}${quelleLink(stelle.quelle, q ? ort(q) : stelle.quelle)}${umschalter}
        </div>
        <button class="detail-zu" data-schliessen aria-label="${esc(t("schliessen"))}" type="button">×</button>
      </header>`;
    if (!detail) {
      el.innerHTML = `${kopf}<div class="pop-meta">${esc(fehler ? t("detail.ladefehler", { fehler }) : t("detail.lade"))}</div>`;
      return;
    }
    // Gruppe der Reihe: die Klasse der Stelle im gezeigten Thema (Lkw oder Schwerverkehr), sonst ihre erste
    const g = gruppeFuer(stelle, z.dthema) ?? stelle.gruppen[0];
    // Reihe der gewählten Gruppe von ihrem ersten bis zum letzten vollständigen Tag (Hamburg:
    // Schwerverkehr seit März, Kfz erst seit September – sonst stünde vorn eine lange Lücke)
    const alle = detail.tage[g] ?? [];
    const erster = Math.max(0, alle.findIndex((v) => v != null));
    const letzter = Math.max(erster, alle.findLastIndex((v) => v != null));
    const werte = alle.slice(erster, letzter + 1);
    const reiheVon = plusTage(detail.von, erster);
    const kal = d.kalender?.[stelle.land ?? q?.land] ?? "";
    const ab = tageZwischen(d.von, reiheVon);
    const typen = kal.slice(ab, ab + werte.length);
    const gewaehlt = tageZwischen(reiheVon, tag);
    const tr = tagesreihe(werte, typen, reiheVon, gewaehlt);
    // Tageswerte der Quelle (ohne Stunden): bis zu welchem Tag die Reihe aus ihnen besteht
    const twBis = detail.tageswerte_bis?.[g];
    const reiheBis = plusTage(detail.von, letzter);
    const twHinweis = twBis && twBis >= reiheVon
      ? t(twBis >= reiheBis ? "dd.reihe_tw_alle" : "dd.reihe_tw", { datum: datum(twBis) }) : null;
    const reihe = tr.svg ? `
      <div class="detail-abschnitt">${esc(t(twBis && twBis >= reiheBis ? "dd.reihe_tageswerte" : "dd.reihe", { gruppe: gruppenName(g), zeitraum: zeitraumText(reiheVon, reiheBis) }))}</div>
      <div class="tr-wrap">${tr.svg}<div class="tg-tooltip" hidden></div></div>
      <div class="tr-legende">
        <span><i style="background:${TR_FARBEN.s}"></i>${esc(TAGE.s)}</span>
        <span><i style="background:${TR_FARBEN.f}"></i>${esc(TAGE.f)}</span>
        <span><i style="background:${TR_FARBEN.w}"></i>${esc(t("dd.legende.w"))}</span>
      </div>
      <div class="pop-meta">${esc(t("dd.reihe_hinweis"))}</div>
      ${twHinweis ? `<div class="pop-meta dd-tw">${esc(twHinweis)}</div>` : ""}` : "";

    // der gewählte Tag
    const typ = tagtyp(d, stelle.land ?? q?.land, tag);
    let tagTeil;
    let stunden = null; // { reihen, tg }, wenn es Stundenwerte des Tags gibt
    if (tag < stelle.von || tag > stelle.bis) {
      tagTeil = `<div class="pop-meta">${esc(t("dd.ausserhalb", { datum: datum(tag), von: datum(stelle.von), bis: datum(stelle.bis) }))}</div>`;
    } else {
      const gruppen = DAUER_GRUPPEN.filter((x) => hatGruppe(stelle, x));
      const reihen = gruppen.map((x, i) => ({ id: x, name: gruppenName(x), farbe: FARBEN[i], stunden: stundenAm(detail, x, tag) }))
        .filter((r) => r.stunden);
      const tg = reihen.length ? tagesgang(reihen) : null;
      const soll = stundenDesTags(tag);
      const tage = gruppen.map((x) => ({ x, ...tagAusDetail(detail, x, tag) }));
      const zeilen = tage.map(({ x, wert, stunden }) => {
        const text = wert != null ? zahl(wert) : t(stunden ? "dd.unvollstaendig" : "dd.nicht_gezaehlt", { n: zahl(stunden), soll });
        return `<tr><td>${esc(gruppenName(x))}</td><td${wert == null ? ' class="is-leer"' : ""}>${esc(text)}</td></tr>`;
      }).join("");
      // Tageswerte der Quelle: keine Stunden, Vollständigkeit nicht prüfbar
      const mitWert = tage.filter((x) => x.wert != null);
      const tw = mitWert.some((x) => x.tw);
      const kopfSpalte = tw && mitWert.every((x) => x.tw) ? t("dd.tageswert_kopf") : t("dd.summe");
      const hinweise = [
        tw ? t("dd.tageswert") : null,
        detail.doppelt?.includes(tag) ? t("dd.doppelt") : null,
        soll === 23 ? t("dd.sommerzeit") : null,
      ].filter(Boolean);
      tagTeil = `
        ${tg ? `<div class="tg-wrap">${tg.svg}<div class="tg-tooltip" hidden></div></div>
          ${reihen.length > 1 ? `<div class="tg-legende">${reihen.map((r) => `<span><i style="background:${r.farbe}"></i>${esc(r.name)}</span>`).join("")}</div>` : ""}
          <div class="pop-meta">${esc(t("dd.stunden"))}</div>`
        : `<div class="pop-meta">${esc(tw ? t("dd.nur_tageswert") : t("dd.ohne_stunden", { datum: datum(detail.stunden_von) }))}</div>`}
        <table class="pop-table detail-kennwerte"><thead><tr><td></td><td>${esc(kopfSpalte)}</td></tr></thead><tbody>${zeilen}</tbody></table>
        ${hinweise.map((h) => `<div class="pop-meta">${esc(h)}</div>`).join("")}`;
      if (tg) stunden = { reihen, tg };
    }

    const lz = q?.lizenzen?.[0] ?? {};
    const verfahren = (q?.verfahren ?? []).find((v) => v.von <= tag && tag <= v.bis) ?? (q?.verfahren ?? []).at(-1);
    const hinweise = [...(detail.hinweise ?? []), ...(q?.hinweise ?? [])].map((h) => `<li>${esc(h)}</li>`).join("");
    el.innerHTML = `${kopf}
      ${reihe}
      <section class="detail-tag" aria-live="polite">
        <div class="detail-abschnitt">${esc(t("dd.tag", { wochentag: wochentag(tag), datum: datum(tag), tag: TAGE[typ] }))}</div>
        ${juengster ? `<div class="pop-meta dd-juengster">${esc(t(juengsterTw ? "dd.juengster_tw" : "dd.juengster"))}</div>` : ""}
        ${tagTeil}
      </section>
      ${hinweise ? `<div class="detail-abschnitt">${esc(t("detail.hinweise"))}</div><ul class="detail-hinweise" lang="de">${hinweise}</ul>` : ""}
      <div class="detail-abschnitt">${esc(t("detail.herkunft"))}</div>
      <table class="pop-table">
        <tr><td>${esc(t("detail.kennung"))}</td><td>${esc(detail.kennung)}</td></tr>
        ${stelle.richtung ? `<tr><td>${esc(t("dd.richtung"))}</td><td lang="de">${esc(stelle.richtung)}</td></tr>` : ""}
        ${detail.fahrstreifen?.length ? `<tr><td>${esc(t("dd.fahrstreifen"))}</td><td lang="de">${detail.fahrstreifen.map(esc).join("<br>")}</td></tr>` : ""}
        <tr><td>${esc(t("dd.zeitraum"))}</td><td>${esc(datum(stelle.von))} – ${esc(datum(stelle.bis))}</td></tr>
        ${verfahren ? `<tr><td>${esc(t("dd.verfahren"))}</td><td lang="de">${esc(verfahren.text)}</td></tr>` : ""}
        <tr><td>${esc(t("detail.quelle"))}</td><td lang="de">${esc(lz.titel ?? "")}${lz.herausgeber ? `, ${esc(lz.herausgeber)}` : ""}</td></tr>
        <tr><td>${esc(t("detail.lizenz"))}</td><td>${lizenzHtml(lz)}</td></tr>
      </table>
      ${ohneLizenzHtml(lz)}
      <div class="pop-foot detail-links">
        ${q?.archiv ? `<a href="${esc(q.archiv)}" target="_blank" rel="noopener">${esc(t("dd.archiv"))}</a>` : ""}
        ${lz.herkunft_url ? `<a href="${esc(lz.herkunft_url)}" target="_blank" rel="noopener">${esc(t("detail.herkunft_link"))}</a>` : ""}
        ${lz.ohne_lizenz ? `<span class="pop-meta">${esc(t("lizenz.kein_export"))}</span>` : `
        <button type="button" class="link-knopf" data-csv-tage>${esc(t("dd.csv_tage"))}</button>
        ${stunden ? `<button type="button" class="link-knopf" data-csv-stunden>${esc(t("dd.csv_stunden"))}</button>` : ""}`}
      </div>`;
    if (tr.svg) bindeReihe(el.querySelector(".tr-wrap"), werte, typen, tr, reiheVon);
    if (stunden) bindeTagesgang(el.querySelector(".detail-tag .tg-wrap"), stunden.reihen, stunden.tg);
  }

  /** Hover und Klick auf der Tagesreihe: Wert des Tags zeigen, Klick wählt den Tag. */
  function bindeReihe(wrap, werte, typen, tr, von) {
    const svg = wrap.querySelector("svg");
    const kreuz = svg.querySelector(".tg-kreuz");
    const tip = wrap.querySelector(".tg-tooltip");
    const breite = Number(svg.viewBox.baseVal.width);
    const position = (clientX) => {
      const box = svg.getBoundingClientRect();
      return tr.index(((clientX - box.left) / box.width) * breite);
    };
    svg.addEventListener("pointermove", (e) => {
      const i = position(e.clientX);
      const iso = plusTage(von, i);
      const box = svg.getBoundingClientRect();
      const xx = tr.x(i);
      kreuz.setAttribute("x1", xx);
      kreuz.setAttribute("x2", xx);
      kreuz.setAttribute("visibility", "visible");
      tip.replaceChildren();
      const k = document.createElement("div");
      k.className = "tg-tip-kopf";
      k.textContent = `${wochentag(iso)} ${datum(iso)} · ${TAGE[typen[i] || "u"]}`;
      const b = document.createElement("b");
      b.textContent = werte[i] == null ? t("dauer.nicht") : zahl(werte[i]);
      tip.append(k, b);
      tip.hidden = false;
      const links = (xx / breite) * box.width;
      tip.style.left = `${Math.min(box.width - 150, Math.max(0, links + 8))}px`;
    });
    svg.addEventListener("pointerleave", () => {
      kreuz.setAttribute("visibility", "hidden");
      tip.hidden = true;
    });
    svg.addEventListener("click", (e) => beiTag?.(plusTage(von, position(e.clientX))));
  }

  function bindeTagesgang(wrap, reihen, tg) {
    const svg = wrap.querySelector("svg");
    const kreuz = svg.querySelector(".tg-kreuz");
    const tip = wrap.querySelector(".tg-tooltip");
    svg.addEventListener("pointermove", (e) => {
      const box = svg.getBoundingClientRect();
      const sx = ((e.clientX - box.left) / box.width) * TG.breite;
      const h = Math.max(0, Math.min(23, Math.floor(((sx - TG.l) / (TG.breite - TG.l - TG.r)) * 24)));
      const xx = tg.x(h + 0.5);
      kreuz.setAttribute("x1", xx);
      kreuz.setAttribute("x2", xx);
      kreuz.setAttribute("visibility", "visible");
      tip.replaceChildren();
      const k = document.createElement("div");
      k.className = "tg-tip-kopf";
      k.textContent = uhr(`${h}–${h + 1}`);
      tip.append(k);
      for (const r of reihen) {
        const zeile = document.createElement("div");
        const strich = document.createElement("i");
        strich.style.background = r.farbe;
        const b = document.createElement("b");
        b.textContent = r.stunden[h] == null ? t("detail.nicht_gezaehlt") : zahl(r.stunden[h]);
        zeile.append(strich, b, document.createTextNode(` ${r.name}`));
        tip.append(zeile);
      }
      tip.hidden = false;
      tip.style.left = `${Math.min(box.width - 120, Math.max(0, (xx / TG.breite) * box.width + 8))}px`;
    });
    svg.addEventListener("pointerleave", () => {
      kreuz.setAttribute("visibility", "hidden");
      tip.hidden = true;
    });
  }

  function quellzeile() {
    const q = quelle(gibDauer());
    const lz = q?.lizenzen?.[0] ?? {};
    const von = `${lz.titel ?? ""}${lz.herausgeber ? `, ${lz.herausgeber}` : ""}`;
    return `# ${stelle.name}${stelle.richtung ? ` (${stelle.richtung})` : ""}; ${t("csv.quelle", { von, lizenz: lz.lizenz ?? "" }, "de")}`;
  }

  function lade(text, name) {
    const blob = new Blob([`﻿${text}`], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  /** Quelle ohne Lizenz: kein CSV (CLAUDE.md, „Quellen ohne Lizenz“). */
  const ohneLizenz = () => Boolean(quelle(gibDauer())?.lizenzen?.[0]?.ohne_lizenz);

  function csvTage() {
    if (!detail || ohneLizenz()) return;
    const d = gibDauer();
    const q = quelle(d);
    const gruppen = DAUER_GRUPPEN.filter((x) => detail.tage[x]);
    // je Gruppe: Tagessumme (alle Stunden gezählt), gezählte Stunden und Tageswert der Quelle
    const zeilen = [["datum", "tagtyp", ...gruppen.flatMap((x) => [`${x}_tagessumme`, `${x}_gezaehlte_stunden`, `${x}_tageswert_quelle`])].join(";")];
    const n = detail.tage[gruppen[0]]?.length ?? 0;
    for (let i = 0; i < n; i += 1) {
      const iso = plusTage(detail.von, i);
      zeilen.push([iso, t(`tag.${tagtyp(d, stelle.land ?? q?.land, iso)}`, {}, "de"),
        ...gruppen.flatMap((x) => {
          const { wert, stunden, tw } = tagAusDetail(detail, x, iso);
          return tw ? ["", stunden, wert] : [wert ?? "", stunden, ""];
        })].join(";"));
    }
    zeilen.push("", quellzeile());
    lade(`${zeilen.join("\n")}\n`, `dauerzaehlstelle_${detail.kennung}_tage.csv`);
  }

  function csvStunden() {
    if (!detail || ohneLizenz()) return;
    const tag = gibTag(stelle);
    const gruppen = DAUER_GRUPPEN.filter((x) => stundenAm(detail, x, tag));
    const reihen = gruppen.map((x) => stundenAm(detail, x, tag));
    const zeilen = [["stunde", ...gruppen].join(";")];
    for (let h = 0; h < 24; h += 1) zeilen.push([`${h}-${h + 1}`, ...reihen.map((r) => r[h] ?? "")].join(";"));
    zeilen.push("", `${quellzeile()}; ${tag}`);
    lade(`${zeilen.join("\n")}\n`, `dauerzaehlstelle_${detail.kennung}_${tag}.csv`);
  }

  return {
    zeige,
    schliesse,
    aktualisiere() { if (stelle) zeichne(); },
    get stelle() { return stelle; },
  };
}
