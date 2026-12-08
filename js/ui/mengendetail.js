// mengendetail.js — Seitenleiste eines Abschnitts (oder einer Zählstelle) der Verkehrsmengen:
// der Kennwert der Quelle mit Kennzahl und Jahr, was die Quelle sonst nennt (Schwerverkehr,
// Straßenklasse, Nummer), ihre Hinweise, Herkunft und Lizenz.
//
// Die Werte stehen nur in den Kacheln: Die Seitenleiste bekommt die Eigenschaften des
// angeklickten Objekts (js/map/ebenen.js); was sie bedeuten, steht in pipeline/src/zaehlkarte/
// mengen/site.py. Texte aus den Daten (Namen, Hinweise) sind fremd: über esc() ins HTML, lang="de".
import { istModell, kennzahlErklaerung, kennzahlZeile, titel, werteZeilen } from "../data/mengen.js";
import { t } from "../sprache/texte.js";
import { lizenzHtml, ohneLizenzHtml } from "./lizenz.js";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

export function erstelleMengenDetail({ gibMengen, beiSchliessen }) {
  const el = document.getElementById("mengen-detail");
  let p = null; // Eigenschaften des gewählten Objekts

  el.addEventListener("click", (e) => {
    if (e.target.closest("[data-schliessen]")) schliesse();
  });

  function zeige(eigenschaften) {
    p = eigenschaften;
    el.hidden = false;
    zeichne();
  }

  function schliesse() {
    if (el.hidden) return;
    el.hidden = true;
    p = null;
    beiSchliessen?.();
  }

  function zeichne() {
    const m = gibMengen();
    if (!p || !m) return;
    const q = m.quellen[p.q];
    const [kfz, ...weitere] = werteZeilen(p, q);
    const zeilen = [
      ...weitere,
      [t("mengen.kennzahl"), kennzahlZeile(p, q)],
      [t("mengen.klasse"), t(`mengen.klasse.${p.kl ?? "G"}`)],
      ...(p.s ? [[t("mengen.strasse"), p.s]] : []),
      ...(p.id ? [[t("mengen.kennung"), p.id]] : []),
    ];
    el.innerHTML = `
      <header class="detail-kopf">
        <div>
          <div class="pop-eyebrow">${esc(t("familie.v"))} · ${esc(q ? t(`mengen.ebene.${q.ebene}`) : "")}</div>
          <h2 class="detail-titel" lang="de">${esc(titel(p))}</h2>
          <div class="pop-meta">${esc(q?.name ?? "")}</div>
        </div>
        <button class="detail-zu" data-schliessen aria-label="${esc(t("schliessen"))}" type="button">×</button>
      </header>
      <div class="mengen-hero">
        <div class="pop-hero">${esc(kfz[1])}</div>
        <div class="pop-meta">${esc(kennzahlZeile(p, q))} <span class="info-icon" data-tip="${esc(kennzahlErklaerung(p.k))}">i</span></div>
      </div>
      ${istModell(q) ? `<div class="mengen-modell-hinweis"><strong>${esc(t("mengen.modell_wert"))}</strong> – <span lang="de">${esc(q.modell)}</span></div>` : ""}
      ${p.h ? `<div class="pop-meta mengen-wert-hinweis">${esc(t(`mengen.h.${p.h}`))}</div>` : ""}
      <dl class="mengen-tabelle">${zeilen.map(([k, v]) => `<dt>${esc(k)}</dt><dd lang="de">${esc(v)}</dd>`).join("")}</dl>
      <div class="pop-meta mengen-hinweis">${esc(t(istModell(q) ? "mengen.hinweis_modell" : "mengen.hinweis"))}</div>
      ${q ? `
      <div class="detail-abschnitt">${esc(t("detail.quelle"))}</div>
      <div class="pop-meta" lang="de">${esc(q.art ?? "")}${q.weg ? ` · ${esc(q.weg)}` : ""}</div>
      ${q.hinweise?.length ? `<ul class="mengen-quellhinweise" lang="de">${q.hinweise.map((h) => `<li>${esc(h)}</li>`).join("")}</ul>` : ""}
      <ul class="mengen-lizenz" lang="de">${q.lizenzen.map((l) => `<li>${l.herkunft_url ? `<a href="${esc(l.herkunft_url)}" target="_blank" rel="noopener">${esc(l.titel)}</a>` : esc(l.titel)}${l.herausgeber ? `, ${esc(l.herausgeber)}` : ""} – ${lizenzHtml(l)}${ohneLizenzHtml(l)}</li>`).join("")}</ul>` : ""}`;
  }

  return {
    zeige,
    schliesse,
    aktualisiere: zeichne,
    get offen() { return !el.hidden; },
  };
}
