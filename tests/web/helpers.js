// Gemeinsame Schritte der Browser-Tests.
import { readFileSync } from "node:fs";
import { expect } from "@playwright/test";

// Datenlage aus einer kleinen Fixture (tests/web/fixtures/datenlage.json: zehn Kommunen mit echten
// Texten, Stand 14.11.2026) statt der echten Datei – die Tests hängen so nicht an der Recherche.
// Den Vertrag der echten datenlage.json prüft tests/web/vertrag.spec.js.
const DATENLAGE = readFileSync(new URL("./fixtures/datenlage.json", import.meta.url));

/** Seite öffnen, Netz außer dem Testserver sperren, warten bis die Karte bereit ist.
 *  `hash`: #-Teil, auch mit ?lang= davor. `datenlage`: Funktion, die die Fixture vor dem Laden
 *  ändert (bekommt das geparste JSON). Ganz ohne #-Teil beginnt die Karte mit den
 *  Dauerzählstellen (main.js) – die Tests öffnen darum ohne #-Teil die Kurzzeitzählungen (#f=k),
 *  außer sie prüfen genau diesen Start (`ohneLink`). */
export async function oeffne(page, hash = "", { datenlage = null, ohneLink = false } = {}) {
  const fehler = [];
  page.on("pageerror", (e) => fehler.push(e.message));
  await page.route(/^https?:\/\/(?!127\.0\.0\.1[:/])/, (route) => route.abort());
  const body = datenlage ? JSON.stringify(datenlage(JSON.parse(DATENLAGE))) : DATENLAGE;
  await page.route(/\/data\/datenlage\.json$/, (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body }));
  await page.goto(`/index.html${ohneLink || hash.includes("#") ? hash : `${hash}#f=k`}`);
  await page.waitForFunction(() => document.documentElement.dataset.bereit === "1");
  return fehler;
}

const FIXTURES = new URL("./fixtures/", import.meta.url);

/** Anfragen an data/dauer/ aus den Fixtures beantworten (tests/web/fixtures/dauer/; ohne
 *  Dauerzählstellen: 404) – so hängen die Tests nicht am Release-Asset „dauerzaehlstellen“. */
export async function dauerAusFixtures(page, { da = true } = {}) {
  await page.route(/\/data\/dauer\/.*\.json$/, (route) => {
    const pfad = new URL(route.request().url()).pathname.replace(/^.*\/data\//, "");
    let body = null;
    try {
      if (da) body = readFileSync(new URL(pfad, FIXTURES));
    } catch {
      body = null;
    }
    return body ? route.fulfill({ status: 200, contentType: "application/json", body }) : route.fulfill({ status: 404, body: "" });
  });
}

/** Verkehrsmengen aus der Fixture (tests/web/fixtures/mengen/, pipeline/werkzeuge/mengen_fixture.py):
 *  index.json und die Kacheln – MapLibre liest sie über pmtiles:// mit Range-Anfragen, die Route
 *  antwortet darum mit 206. */
export async function mengenAusFixtures(page) {
  const index = readFileSync(new URL("mengen/index.json", FIXTURES));
  const kacheln = readFileSync(new URL("mengen/mengen.pmtiles", FIXTURES));
  await page.route(/\/data\/mengen\/index\.json$/, (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: index }));
  await page.route(/\/data\/mengen\/mengen\.pmtiles$/, (route) => {
    const bereich = /bytes=(\d+)-(\d+)/.exec(route.request().headers().range ?? "");
    if (!bereich) return route.fulfill({ status: 200, body: kacheln });
    const von = Number(bereich[1]);
    const bis = Math.min(Number(bereich[2]), kacheln.length - 1);
    return route.fulfill({
      status: 206,
      body: kacheln.subarray(von, bis + 1),
      headers: { "content-range": `bytes ${von}-${bis}/${kacheln.length}`, "accept-ranges": "bytes",
        "content-type": "application/octet-stream" },
    });
  });
}

/** Zahl aus einem Element mit deutscher Tausendertrennung. */
export async function zahl(locator) {
  return Number((await locator.textContent()).replace(/\./g, ""));
}

/** Eine Stelle per Klick auf die Karte öffnen (Bildschirmpunkt aus MapLibre). */
export async function klickeStelle(page, auswahl) {
  const punkt = await page.evaluate(async (fn) => {
    const app = window.__app;
    const s = app.daten.stellen.find(new Function(`return ${fn}`)());
    app.karte.jumpTo({ center: [s.lon, s.lat], zoom: 16 });
    await new Promise((ok) => app.karte.once("idle", ok));
    const p = app.karte.project([s.lon, s.lat]);
    return { x: p.x, y: p.y, id: s.id, n: s.zaehlungen.length };
  }, auswahl.toString());
  await page.mouse.click(punkt.x, punkt.y);
  return punkt;
}

/** Steckbrief einer Kommune öffnen (wie ein Klick auf ihren Punkt) und warten, bis die
 *  Dauerzählstellen darin geladen sind. */
export async function oeffneKommune(page, ags) {
  await page.evaluate((a) => window.__app.oeffneKommune(a), ags);
  const el = page.locator("#kommune-detail");
  await page.waitForFunction(() => !document.querySelector("#kommune-detail [data-laedt]"));
  return el;
}

/** Datenlage im Steckbrief aufklappen, falls sie zu ist (zu ist sie, sobald etwas in der Karte
 *  ist – das hängt in den Smoke-Tests auch am Release-Asset der Dauerzählstellen im Build). */
export async function klappeDatenlageAuf(el) {
  const zu = el.locator(".kz-datenlage:not([open]) > summary");
  if (await zu.count()) await zu.click();
  await expect(el.locator(".kz-datenlage")).toHaveAttribute("open", "");
}
