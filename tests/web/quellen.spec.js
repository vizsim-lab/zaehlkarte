// Panel „Quellen im Ausschnitt“ (js/ui/quellen.js): welche Quelle wo und für welchen Zeitraum zählt.
// Kurzzeitzählungen aus den echten Daten im Git (Berlin und Potsdam im Ausschnitt), Dauerzählstellen
// aus den Fixtures (tests/web/fixtures/dauer/: Berlin, Hamburg, Ettlingen 2025). Berlin und Potsdam
// stehen nicht in der Fixture der Datenlage – ihre Quellen zählen hier darum als „Länder und Plattformen“.
import { expect, test } from "@playwright/test";
import { dauerAusFixtures, oeffne, oeffneKommune } from "./helpers.js";

const BERLIN = "#m=10.50/52.51000/13.40000";
const deckkraft = (page, ebene) => page.evaluate((id) => window.__app.karte.getPaintProperty(id, "circle-opacity"), ebene);
const nurQuelle = (page, code) => page.evaluate((c) => {
  const e = window.__app.eintraege();
  return e.length > 0 && e.every((x) => x.stelle.quelle === c);
}, code);

/** Neu laden (nur ein anderer #-Teil lädt die Seite nicht neu). */
async function neu(page, hash) {
  await page.goto("about:blank");
  return oeffne(page, hash);
}

test("Einstieg in der Legende: Panel mit Zeitstrahl je Quelle, Hover hebt ihre Stellen hervor", async ({ page }) => {
  await dauerAusFixtures(page);
  const fehler = await oeffne(page, BERLIN);
  const einstieg = page.locator("#quellen-einstieg");
  await expect(einstieg).toHaveText(/^Im Ausschnitt: 2 Quellen · [\d.]+ Stellen ›$/);
  const [, stellen] = (await einstieg.textContent()).match(/· ([\d.]+) Stellen/);
  await einstieg.click();
  await expect(page).toHaveURL(/qp=1/);
  const panel = page.locator("#quellen-panel");
  await expect(panel).toBeVisible();
  await expect(panel.locator(".detail-titel")).toHaveText("Quellen im Ausschnitt");
  await expect(panel.locator(".pop-eyebrow")).toHaveText("Kurzzeitzählungen · Kfz");
  // Panel und Einstieg zählen dasselbe – das Panel verdeckt nichts davon
  await expect(panel.locator(".detail-kopf .pop-meta")).toHaveText(`2 Quellen · ${stellen} Stellen`);
  const potsdam = panel.locator('[data-quelle="potsdam"]');
  await expect(potsdam.locator(".qz-ort")).toHaveText("Potsdam");
  await expect(potsdam.locator(".qz-zusatz")).toHaveText("2010–2023");
  await expect(potsdam.locator(".kz-jahr")).not.toHaveCount(0); // ein Kästchen je Jahr der Achse
  await expect(panel.locator('[data-quelle="berlin"]')).toBeVisible();
  await expect(panel.locator(".qz-gruppe")).toHaveText(["Länder und Plattformen"]);

  // Maus über der Zeile: Potsdams Stellen kräftig, die übrigen blass; weg damit: alle wie gewohnt
  await potsdam.locator("[data-zeile]").hover();
  await expect.poll(() => deckkraft(page, "stellen-kreis")).toEqual(["case", ["==", ["get", "q"], "potsdam"], 1, 0.12]);
  await page.mouse.move(800, 450);
  await expect.poll(() => deckkraft(page, "stellen-kreis")).toBe(1);

  // aufklappen: was, Zeitraum, Umfang, Lizenz
  await potsdam.locator("[data-mehr]").click();
  await expect(potsdam.locator("[data-mehr]")).toHaveAttribute("aria-expanded", "true");
  await expect(potsdam.locator(".qz-details")).toContainText("2010–2023");
  await expect(potsdam.locator(".qz-details")).toContainText(/Zählungen an [\d.]+ Stellen/);

  // die andere Zählart als eine Zeile
  await expect(panel.locator("[data-familie-wechsel]")).toHaveText("Auch hier: 1 Quelle mit Dauerzählstellen ›");
  await panel.locator("[data-schliessen]").click();
  await expect(panel).toBeHidden();
  await expect(page).not.toHaveURL(/qp=/);
  expect(fehler).toEqual([]);
});

test("Klick auf eine Zeile zeigt nur diese Quelle und zoomt hin; × oder ein zweiter Klick zeigt wieder alle", async ({ page }) => {
  await dauerAusFixtures(page);
  const fehler = await oeffne(page, `${BERLIN}&qp=1`);
  const panel = page.locator("#quellen-panel");
  const zeile = panel.locator('[data-quelle="potsdam"] [data-zeile]');
  await zeile.click();
  await expect(page).toHaveURL(/qf=potsdam/);
  await expect(page.locator("#quellen-fokus")).toHaveText(/Nur: Potsdam/);
  await expect(panel.locator(".qz-fokus")).toHaveText(/Nur: Potsdam/);
  await expect(panel.locator('[data-quelle="potsdam"]')).toHaveClass(/is-fokus/);
  await expect(zeile).toHaveAttribute("aria-pressed", "true");
  await expect.poll(() => nurQuelle(page, "potsdam")).toBe(true);
  // die Karte rückt auf Potsdams Stellen (westlich von Berlin, rechts neben dem Panel)
  await expect.poll(() => page.evaluate(() => window.__app.karte.getCenter().lng), { timeout: 5000 }).toBeLessThan(13.2);

  // × in der Legende: wieder alle Quellen
  await page.locator("#quellen-fokus-aus").click();
  await expect(page).not.toHaveURL(/qf=/);
  await expect(page.locator("#quellen-fokus")).toBeHidden();
  await expect.poll(() => page.evaluate(() => window.__app.eintraege().some((x) => x.stelle.quelle === "berlin"))).toBe(true);
  // dieselbe Zeile zweimal: an und wieder aus
  await zeile.click();
  await expect(page).toHaveURL(/qf=potsdam/);
  await zeile.click();
  await expect(page).not.toHaveURL(/qf=/);
  expect(fehler).toEqual([]);
});

test("Permalink: Quelle im Fokus und offenes Panel; ein Code der anderen Zählart gilt nicht", async ({ page }) => {
  await dauerAusFixtures(page);
  await oeffne(page, `${BERLIN}&qf=potsdam&qp=1`);
  await expect(page.locator("#quellen-panel")).toBeVisible();
  await expect(page.locator("#quellen-fokus")).toHaveText(/Nur: Potsdam/);
  expect(await nurQuelle(page, "potsdam")).toBe(true);

  // ein Code der Dauerzählstellen bei den Kurzzeitzählungen: alle Quellen
  await neu(page, `${BERLIN}&qf=berlin_viz`);
  await expect(page.locator("#quellen-fokus")).toBeHidden();
  await expect(page).not.toHaveURL(/qf=/);
  // bei den Dauerzählstellen gilt er; ein Wechsel der Zählart hebt den Fokus auf
  await neu(page, `${BERLIN}&f=d&qf=berlin_viz`);
  await expect(page.locator("#quellen-fokus")).toHaveText(/Nur: Berlin/);
  expect(await page.evaluate(() => window.__app.dauerEintraege().every((x) => x.stelle.quelle === "berlin_viz"))).toBe(true);
  await page.locator('[data-familie="k"]').click();
  await expect(page.locator("#quellen-fokus")).toBeHidden();
  await expect(page).not.toHaveURL(/qf=/);
});

test("Zeitraum: Quellen ohne Zählungen darin sind blass; ein Klick zeigt sie mit dem ganzen Zeitraum", async ({ page }) => {
  await dauerAusFixtures(page);
  const fehler = await oeffne(page, `${BERLIN}&j=2024-2026&qp=1`);
  const potsdam = page.locator('#quellen-panel [data-quelle="potsdam"]');
  await expect(potsdam).toHaveClass(/is-ohne/);
  await expect(potsdam.locator(".qz-zusatz")).toHaveText("nicht im Zeitraum");
  await expect(potsdam.locator(".kz-ausser")).toHaveCount(1); // die Jahre vor 2024 blass
  await expect(page.locator('#quellen-panel [data-quelle="berlin"]')).not.toHaveClass(/is-ohne/);
  await potsdam.locator("[data-zeile]").click();
  await expect(page).toHaveURL(/qf=potsdam/);
  await expect(page).not.toHaveURL(/j=/);
  await expect(potsdam).not.toHaveClass(/is-ohne/);
  expect(fehler).toEqual([]);
});

test("Dauerzählstellen: Balken je Quelle, Strich am gezeigten Tag, blass ohne Werte an dem Tag", async ({ page }) => {
  await dauerAusFixtures(page);
  const fehler = await oeffne(page, "#f=d&qp=1");
  const panel = page.locator("#quellen-panel");
  await expect(panel.locator(".pop-eyebrow")).toHaveText("Dauerzählstellen · Kfz");
  await expect(panel.locator(".qz-zeile")).toHaveCount(3); // Berlin, Ettlingen, Hamburg
  await expect(panel.locator(".qz-gruppe")).toHaveText(["Länder und Plattformen", "Kommunen"]);
  for (const code of ["berlin_viz", "ettlingen", "hamburg_kfz"]) {
    await expect(panel.locator(`[data-quelle="${code}"] .kz-balken`)).not.toHaveCount(0);
    await expect(panel.locator(`[data-quelle="${code}"] .kz-marke`)).toHaveCount(1);
  }
  // Standard: Strich am jüngsten gezeigten Tag je Quelle – Berlin (30.6.) vor Hamburg (10.7.)
  const links = (code) => panel.locator(`[data-quelle="${code}"] .kz-marke`).evaluate((el) => parseFloat(el.style.left));
  expect(await links("berlin_viz")).toBeLessThan(await links("hamburg_kfz"));
  // ein Tag für alle: Berlin hat am 5.7. keine Werte mehr – blass, alle Striche am selben Tag
  await page.evaluate(() => window.__app.tagWechseln("2025-07-05"));
  await expect(panel.locator('[data-quelle="berlin_viz"]')).toHaveClass(/is-ohne/);
  await expect(panel.locator('[data-quelle="berlin_viz"] .qz-zusatz')).toHaveText("nicht an dem Tag");
  expect(await links("berlin_viz")).toBeCloseTo(await links("hamburg_kfz"), 3);
  // Lkw/Schwerverkehr: Hamburgs Schwerverkehr und die Lkw aus Berlin und Ettlingen in einer Liste
  await page.locator('#thema-chips [data-thema="sv"]').click();
  await expect(panel.locator(".pop-eyebrow")).toHaveText("Dauerzählstellen · Lkw/Schwerverkehr");
  await expect(panel.locator(".qz-zeile")).toHaveCount(3);
  // Klick auf die Zeile der anderen Zählart: umgestellt
  const andere = panel.locator('[data-familie-wechsel="k"]');
  await expect(andere).toHaveText(/^Auch hier: \d+ Quellen mit Kurzzeitzählungen ›$/);
  await andere.click();
  await expect(page).not.toHaveURL(/f=d/);
  await expect(panel.locator(".pop-eyebrow")).toHaveText(/^Kurzzeitzählungen · /);
  expect(fehler).toEqual([]);
});

test("Von der Stelle zur Quelle: Seitenleiste und Steckbrief öffnen das Panel bei ihr", async ({ page }) => {
  await dauerAusFixtures(page);
  const fehler = await oeffne(page, "#f=d&s=berlin_viz:TE001");
  const detail = page.locator("#dauer-detail");
  const panel = page.locator("#quellen-panel");
  await expect(detail.locator("[data-quelle-link]")).toHaveText("Quelle Berlin: Zeitraum und Stellen ›");
  await detail.locator("[data-quelle-link]").click();
  await expect(detail).toBeHidden(); // nie zwei Panels
  await expect(panel).toBeVisible();
  await expect(panel.locator('[data-quelle="berlin_viz"] [data-mehr]')).toHaveAttribute("aria-expanded", "true");
  await expect(panel.locator('[data-quelle="berlin_viz"] .qz-details')).toContainText("01.06.2025 – 30.06.2025");

  // Steckbrief Hamburg: der Name der Rad-Quelle führt zu ihr – mit der Verkehrsart Rad
  const kommune = await oeffneKommune(page, "02000000");
  await expect(panel).toBeHidden();
  await kommune.locator('.kz-quelle[data-quelle-link="hamburg_rad"]').click();
  await expect(page.locator("#kommune-detail")).toBeHidden();
  await expect(panel.locator(".pop-eyebrow")).toHaveText("Dauerzählstellen · Rad");
  await expect(page).toHaveURL(/t=rad\.menge/);
  await expect(panel.locator('[data-quelle="hamburg_rad"] .qz-details')).toBeVisible();

  // Kurzzeitzählungen: aus der Seitenleiste einer Stelle in Potsdam
  await neu(page, "");
  await page.evaluate(() => window.__app.oeffneStelle(window.__app.daten.stellen.find((s) => s.quelle === "potsdam" && s.lon != null)));
  await page.locator("#detail [data-quelle-link]").click();
  await expect(page.locator('#quellen-panel [data-quelle="potsdam"] .qz-details')).toBeVisible();
  expect(fehler).toEqual([]);
});

test("Leerer Ausschnitt: das Panel nennt die nächste Stelle und fliegt hin", async ({ page }) => {
  await dauerAusFixtures(page);
  const fehler = await oeffne(page, "#m=9.00/54.90000/4.50000&qp=1"); // Nordsee
  const panel = page.locator("#quellen-panel");
  await expect(panel.locator(".qz-leer")).toContainText("Im Ausschnitt nichts für Kfz (Kurzzeitzählungen).");
  await expect(page.locator("#quellen-einstieg")).toHaveText("Im Ausschnitt keine Quelle – alle Quellen ›");
  const weiter = panel.locator("[data-naechste]");
  await expect(weiter).toHaveText(/^Nächste Stelle: .+, [\d.]+ km ›$/);
  await weiter.click();
  await expect(panel.locator(".qz-zeile").first()).toBeVisible({ timeout: 15_000 });
  await expect(page.locator("#quellen-einstieg")).toHaveText(/^Im Ausschnitt: \d+ Quellen? · [\d.]+ Stellen? ›$/);
  expect(fehler).toEqual([]);
});

test("Handy: das Panel ist ein Sheet, die Legende klappt zu", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await dauerAusFixtures(page);
  await oeffne(page, `${BERLIN}&qp=1`);
  const panel = page.locator("#quellen-panel");
  await expect(panel).toBeVisible();
  await expect(page.locator("#legend")).toHaveClass(/collapsed/);
  const box = await panel.boundingBox();
  expect(box.y + box.height).toBeGreaterThan(830); // unten angedockt
  expect(box.width).toBeGreaterThan(380);
});

test("Quellen im Ausschnitt auf Englisch", async ({ page }) => {
  await dauerAusFixtures(page);
  await oeffne(page, `?lang=en${BERLIN}&qp=1`);
  const panel = page.locator("#quellen-panel");
  await expect(panel.locator(".detail-titel")).toHaveText("Sources in view");
  await expect(panel.locator(".pop-eyebrow")).toHaveText("Short-term counts · Motor vehicles");
  await expect(page.locator("#quellen-einstieg")).toHaveText(/^In view: 2 sources · [\d,]+ sites ›$/);
  await expect(panel.locator(".qz-gruppe")).toHaveText(["States and platforms"]);
  await expect(panel.locator(".qz-nur")).toHaveText("only in the map view");
  await expect(panel.locator("[data-familie-wechsel]")).toHaveText("Also here: 1 source with permanent counters ›");
  await panel.locator('[data-quelle="potsdam"] [data-zeile]').click();
  await expect(page.locator("#quellen-fokus")).toHaveText(/Only: Potsdam/);
});
