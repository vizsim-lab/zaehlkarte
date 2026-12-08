// Legende: die drei Familien-Knöpfe nebeneinander, Chips ganz leicht blau, wo es im Ausschnitt
// Daten gibt, und die Datenlage je Kommune (anfangs aus). Dauerzählstellen und Verkehrsmengen aus den
// Fixtures (tests/web/fixtures/dauer/: Stellen in Berlin, Hamburg, Ettlingen; …/mengen/: vier
// erfundene Quellen in Berlin-Mitte).
import { expect, test } from "@playwright/test";
import { dauerAusFixtures, mengenAusFixtures, oeffne } from "./helpers.js";

/** Karte an einen Ort stellen und warten, bis sie fertig gezeichnet hat (dann hat main.js auch
 *  nachgesehen, was es dort gibt). */
async function geheZu(page, lon, lat, zoom) {
  await page.evaluate(async ([x, y, z]) => {
    const k = window.__app.karte;
    const ruhig = new Promise((ok) => k.once("idle", ok));
    k.jumpTo({ center: [x, y], zoom: z });
    k.triggerRepaint();
    await ruhig;
  }, [lon, lat, zoom]);
}

const familie = (page, f) => page.locator(`#familie-chips [data-familie="${f}"]`);
const thema = (page, th) => page.locator(`#thema-chips [data-thema="${th}"]`);

test("Familien: drei gleich breite Knöpfe in einer Reihe, Namen zweizeilig an der Fuge", async ({ page }) => {
  await dauerAusFixtures(page);
  await mengenAusFixtures(page);
  const fehler = await oeffne(page);
  await expect(familie(page, "v")).toBeEnabled();
  const boxen = async () => Promise.all(["k", "d", "v"].map((f) => familie(page, f).boundingBox()));
  const [k, d, v] = await boxen();
  // eine Reihe, gleich breit und gleich hoch
  expect(Math.abs(k.y - d.y)).toBeLessThan(1);
  expect(Math.abs(k.y - v.y)).toBeLessThan(1);
  expect(Math.abs(k.width - d.width)).toBeLessThan(1);
  expect(Math.abs(k.width - v.width)).toBeLessThan(1);
  expect(d.x).toBeGreaterThan(k.x + k.width);
  // in der schmalen Legende zwei Zeilen, getrennt an der Fuge („Kurzzeit-“ / „zählungen“)
  const zeilen = (f) => familie(page, f).locator(".chip-name").evaluate((el) => {
    const r = document.createRange();
    r.selectNodeContents(el);
    return new Set([...r.getClientRects()].map((x) => Math.round(x.top))).size;
  });
  for (const f of ["k", "d", "v"]) expect(await zeilen(f)).toBe(2);
  await expect(familie(page, "k")).toHaveText("Kurzzeit­zählungen");
  // umschalten (der gewählte Knopf ist fett): nichts springt
  await familie(page, "v").click();
  await expect(familie(page, "v")).toHaveClass(/is-active/);
  const danach = await boxen();
  expect(danach.map((b) => Math.round(b.height))).toEqual([k, d, v].map((b) => Math.round(b.height)));
  // wo die Reihe breit genug ist, einzeilig
  await page.addStyleTag({ content: ".legend { width: 500px !important; }" });
  for (const f of ["k", "d", "v"]) expect(await zeilen(f)).toBe(1);
  expect(fehler).toEqual([]);
});

test("Chips mit Daten im Ausschnitt sind ganz leicht blau – je Zählart und Verkehrsart", async ({ page }) => {
  await dauerAusFixtures(page);
  await mengenAusFixtures(page);
  const fehler = await oeffne(page);
  // Berlin-Mitte: Kurzzeitzählungen mit Kfz und die Verkehrsmengen der Fixture, keine Dauerzählstelle
  await geheZu(page, 13.40, 52.511, 13);
  await expect(familie(page, "v")).toHaveClass(/hat-daten/, { timeout: 15000 }); // im Hintergrund geladen
  await expect(familie(page, "k")).toHaveClass(/hat-daten/);
  await expect(familie(page, "d")).not.toHaveClass(/hat-daten/);
  await expect(thema(page, "kfz")).toHaveClass(/hat-daten/);
  await expect(familie(page, "v")).toHaveAttribute("title", /Im Kartenausschnitt vorhanden/);
  await expect(familie(page, "d")).not.toHaveAttribute("title", /Im Kartenausschnitt vorhanden/);
  // gewählt ist der Chip kräftig, der nur vorhandene ganz leicht blau
  const farben = await page.evaluate(() => ["k", "v", "d"].map((f) =>
    getComputedStyle(document.querySelector(`#familie-chips [data-familie="${f}"]`)).backgroundColor));
  expect(new Set(farben).size).toBe(3);
  // Ettlingen: eine Dauerzählstelle der Fixture
  await geheZu(page, 8.4035, 48.9402, 12);
  await expect(familie(page, "d")).toHaveClass(/hat-daten/);
  await expect(familie(page, "v")).not.toHaveClass(/hat-daten/);
  // auf der Nordsee: nichts
  await geheZu(page, 5.2, 54.9, 9);
  for (const f of ["k", "d", "v"]) await expect(familie(page, f)).not.toHaveClass(/hat-daten/);
  await expect(page.locator("#thema-chips .hat-daten")).toHaveCount(0);
  expect(fehler).toEqual([]);
});

test("Verkehrsmengen gewählt: die Verkehrsarten aus den geladenen Kacheln", async ({ page }) => {
  await dauerAusFixtures(page);
  await mengenAusFixtures(page);
  const fehler = await oeffne(page, "#f=v");
  await page.waitForFunction(() => window.__app.zustand.familie === "v");
  await geheZu(page, 13.405, 52.511, 14);
  // Kfz ist gewählt; Schwerverkehr gibt es hier (B 2, Teststraße)
  await expect(thema(page, "kfz")).toHaveClass(/is-active/);
  await expect(thema(page, "sv")).toHaveClass(/hat-daten/);
  await expect(familie(page, "k")).toHaveClass(/hat-daten/);
  await geheZu(page, 5.2, 54.9, 9);
  await expect(thema(page, "sv")).not.toHaveClass(/hat-daten/);
  expect(fehler).toEqual([]);
});

test("Datenlage je Kommune: anfangs aus und eine Zeile, eingeschaltet mit Ständen; nie bei den Verkehrsmengen", async ({ page }) => {
  await mengenAusFixtures(page);
  const fehler = await oeffne(page);
  const sichtbar = () => page.evaluate(() => window.__app.karte.getLayoutProperty("datenlage-kreis", "visibility"));
  await expect(page.locator("#toggle-datenlage")).not.toBeChecked();
  await expect(page.locator("#datenlage-legende")).toBeHidden();
  await expect(page.locator("#datenlage-hinweis")).toBeHidden();
  expect(await sichtbar()).toBe("none");
  await expect(page).not.toHaveURL(/dl=/);
  // einschalten: Stände mit Zählern, Ebene an, im Link dl=1
  await page.locator("#toggle-datenlage").check();
  await expect(page.locator("#datenlage-legende")).toBeVisible();
  await expect(page.locator("#datenlage-legende")).toContainText("Zählungen in der Karte");
  await expect(page.locator("#datenlage-hinweis")).toBeVisible();
  expect(await sichtbar()).toBe("visible");
  await expect(page).toHaveURL(/dl=1/);
  // Verkehrsmengen: die Datenlage kennt sie nicht – Abschnitt und Ebene weg, danach wieder da
  await familie(page, "v").click();
  await expect(page.locator('[data-section="datenlage"]')).toBeHidden();
  await expect.poll(sichtbar).toBe("none");
  await familie(page, "k").click();
  await expect(page.locator('[data-section="datenlage"]')).toBeVisible();
  await expect.poll(sichtbar).toBe("visible");
  expect(fehler).toEqual([]);
});

test("Datenlage auch bei den Dauerzählstellen ein- und ausschalten", async ({ page }) => {
  await dauerAusFixtures(page);
  const fehler = await oeffne(page, "#f=d");
  await page.waitForFunction(() => window.__app.zustand.familie === "d");
  await page.locator("#toggle-datenlage").check();
  await expect(page.locator("#datenlage-legende")).toBeVisible();
  await expect(page.locator("#datenlage-hinweis")).toBeVisible();
  await page.locator("#toggle-datenlage").uncheck();
  await expect(page.locator("#datenlage-legende")).toBeHidden();
  await expect(page).not.toHaveURL(/dl=/);
  expect(fehler).toEqual([]);
});

test("Ein Steckbrief aus dem Link schaltet die Datenlage ein", async ({ page }) => {
  const fehler = await oeffne(page, "#k=05170052");
  await expect(page.locator("#kommune-detail")).toBeVisible();
  await expect(page.locator("#toggle-datenlage")).toBeChecked();
  await expect(page.locator("#datenlage-legende")).toBeVisible();
  await expect.poll(() => page.evaluate(() => window.__app.karte.getLayoutProperty("datenlage-kreis", "visibility"))).toBe("visible");
  await expect(page).toHaveURL(/dl=1/);
  expect(fehler).toEqual([]);
});
