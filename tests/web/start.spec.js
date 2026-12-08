// Start der Karte: ohne Link mit den Dauerzählstellen (sie decken ganz Deutschland ab), Links ohne
// f= weiter mit den Kurzzeitzählungen (Permalink-Vertrag), ohne Dauerzählstellen still mit den
// Kurzzeitzählungen. Dauerzählstellen aus den Fixtures (tests/web/fixtures/dauer/).
import { expect, test } from "@playwright/test";
import { dauerAusFixtures, oeffne } from "./helpers.js";

const familie = (page, f) => page.locator(`#familie-chips [data-familie="${f}"]`);

test("Ohne Link beginnt die Karte mit den Dauerzählstellen – der Link trägt dann f=d", async ({ page }) => {
  await dauerAusFixtures(page);
  const fehler = await oeffne(page, "", { ohneLink: true });
  expect(await page.evaluate(() => window.__app.zustand.familie)).toBe("d");
  await expect(familie(page, "d")).toHaveClass(/is-active/);
  await expect(page.locator("#familie-hinweis")).toBeHidden();
  await expect(page).toHaveURL(/#.*f=d/);
  // neu laden: der Link bleibt bei den Dauerzählstellen; zurück zu den Kurzzeitzählungen und neu
  // laden: der Link (ohne f=) zeigt sie
  await page.reload();
  await page.waitForFunction(() => document.documentElement.dataset.bereit === "1");
  expect(await page.evaluate(() => window.__app.zustand.familie)).toBe("d");
  await familie(page, "k").click();
  await expect(page).not.toHaveURL(/f=d/);
  await page.reload();
  await page.waitForFunction(() => document.documentElement.dataset.bereit === "1");
  expect(await page.evaluate(() => window.__app.zustand.familie)).toBe("k");
  expect(fehler).toEqual([]);
});

test("Auch englisch ohne Link (?lang=en) mit den Dauerzählstellen", async ({ page }) => {
  await dauerAusFixtures(page);
  const fehler = await oeffne(page, "?lang=en", { ohneLink: true });
  expect(await page.evaluate(() => window.__app.zustand.familie)).toBe("d");
  await expect(familie(page, "d")).toHaveText("Permanent counters");
  await expect(page).toHaveURL(/\?lang=en#.*f=d/);
  expect(fehler).toEqual([]);
});

test("Ein alter Link ohne f= zeigt weiter die Kurzzeitzählungen", async ({ page }) => {
  await dauerAusFixtures(page);
  const fehler = await oeffne(page, "#m=10.00/52.50000/13.40000");
  expect(await page.evaluate(() => window.__app.zustand.familie)).toBe("k");
  await expect(familie(page, "k")).toHaveClass(/is-active/);
  expect(fehler).toEqual([]);
});

test("Ohne Dauerzählstellen beginnt die Karte still mit den Kurzzeitzählungen", async ({ page }) => {
  await dauerAusFixtures(page, { da: false });
  const fehler = await oeffne(page, "", { ohneLink: true });
  expect(await page.evaluate(() => window.__app.zustand.familie)).toBe("k");
  await expect(familie(page, "k")).toHaveClass(/is-active/);
  await expect(familie(page, "d")).toBeDisabled();
  await expect(page.locator("#familie-hinweis")).toBeHidden();
  expect(fehler).toEqual([]);
});
