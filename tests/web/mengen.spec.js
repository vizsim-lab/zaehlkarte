// Familie Verkehrsmengen im Browser – mit einer kleinen Fixture (tests/web/fixtures/mengen/, erzeugt
// von pipeline/werkzeuge/mengen_fixture.py): vier erfundene Quellen in Berlin-Mitte, eine Linie mit
// Wert, eine ohne, eine Zählstelle (Bund, ohne Lizenz), ein Abschnitt einer Stadt (24-h-Mittel) und
// einer mit Modellwerten (Anteil des Schwerverkehrs an Werktagen).
// Die Kacheln liest MapLibre über pmtiles:// mit Range-Anfragen – die Route antwortet mit 206.
import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { oeffne, zahl } from "./helpers.js";

const FIXTURES = new URL("./fixtures/mengen/", import.meta.url);
const INDEX = readFileSync(new URL("index.json", FIXTURES));
const KACHELN = readFileSync(new URL("mengen.pmtiles", FIXTURES));

async function mitMengen(page) {
  await page.route(/\/data\/mengen\/index\.json$/, (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: INDEX }));
  await page.route(/\/data\/mengen\/mengen\.pmtiles$/, (route) => {
    const bereich = /bytes=(\d+)-(\d+)/.exec(route.request().headers().range ?? "");
    if (!bereich) return route.fulfill({ status: 200, body: KACHELN });
    const von = Number(bereich[1]);
    const bis = Math.min(Number(bereich[2]), KACHELN.length - 1);
    return route.fulfill({
      status: 206,
      body: KACHELN.subarray(von, bis + 1),
      headers: { "content-range": `bytes ${von}-${bis}/${KACHELN.length}`, "accept-ranges": "bytes",
        "content-type": "application/octet-stream" },
    });
  });
}

/** Bildschirmpunkt eines Orts, nachdem die Karte dort steht und fertig gezeichnet hat (steht sie
 *  schon still, käme „idle“ nie – darum neu zeichnen lassen). */
async function punktBei(page, lon, lat, zoom = 15) {
  return page.evaluate(async ([x, y, z]) => {
    const k = window.__app.karte;
    const ruhig = new Promise((ok) => k.once("idle", ok));
    k.jumpTo({ center: [x, y], zoom: z });
    k.triggerRepaint();
    await ruhig;
    const p = k.project([x, y]);
    return { x: p.x, y: p.y };
  }, [lon, lat, zoom]);
}

test("Verkehrsmengen: umschalten, Legende, Klick auf einen Abschnitt, Permalink", async ({ page }) => {
  await mitMengen(page);
  const fehler = await oeffne(page);
  const chip = page.locator('#familie-chips [data-familie="v"]');
  await expect(chip).toBeEnabled();
  await chip.click();
  await page.waitForFunction(() => window.__app.zustand.familie === "v" && window.__app.mengen());

  // Legende: eigener Titel, der Hinweis auf die Kennwerte, die Stufen und „keine Angabe“
  const legende = page.locator("#klassen-legende");
  await expect(legende).toContainText("Kfz je Tag – Kennwert der Quelle");
  await expect(legende).toContainText("Kennwerte der Quellen, keine gezählten Tage");
  await expect(legende).toContainText("Andere Kennzahl: 24-h-Mittel: Teststadt (24-h-Mittel)");
  await expect(legende.locator(".linie")).toHaveCount(6);
  await expect(page.locator("#export-csv")).toBeHidden();
  await expect(page.locator("#fc-zaehlungen-stat")).toBeHidden();
  expect(await zahl(page.locator("#fc-stellen"))).toBe(5);
  await expect(page.locator("#quellen-mengen")).toContainText("Bundesfernstraßen (SVZ 2021, Test)");
  await expect(page.locator("#quellen-mengen")).toContainText("ohne Lizenz");
  // die Zählkarte zeigt jetzt nur die Ebenen der Verkehrsmengen
  const sichtbar = await page.evaluate(() => ["stellen-kreis", "dauer-kreis", "mengen-linien", "mengen-punkte"]
    .map((id) => window.__app.karte.getLayoutProperty(id, "visibility")));
  expect(sichtbar).toEqual(["none", "none", "visible", "visible"]);

  // Klick auf den Abschnitt mit Wert: Seitenleiste mit Wert, Kennzahl und Jahr, Quelle und Lizenz
  const p = await punktBei(page, 13.405, 52.52);
  await page.mouse.click(p.x, p.y);
  const detail = page.locator("#mengen-detail");
  await expect(detail).toBeVisible();
  // bei Zoom 15 ist alles zu sehen: kein Hinweis „nur das Hauptnetz“
  await expect(page.locator("#mengen-zoom-hinweis")).toBeHidden();
  await expect(detail.locator(".detail-titel")).toHaveText("B 2");
  // gewählt: die Linie markiert, kein Ring an ihren Knicken
  await expect.poll(() => page.evaluate(() => {
    const k = window.__app.karte;
    return [k.queryRenderedFeatures({ layers: ["auswahl-linie"] }).length > 0, k.queryRenderedFeatures({ layers: ["auswahl-ring"] }).length];
  })).toEqual([true, 0]);
  await expect(detail.locator(".pop-hero")).toHaveText("25.000 je Tag");
  await expect(detail).toContainText("DTV 2021");
  await expect(detail).toContainText("Schwerverkehr");
  await expect(detail).toContainText("2.000 je Tag");
  await expect(detail).toContainText("CC BY 4.0");
  // die Lage aus einem anderen Datensatz (`netz`): dessen Lizenz als zweiter Eintrag
  const lizenzen = detail.locator(".mengen-lizenz li");
  await expect(lizenzen).toHaveCount(2);
  await expect(lizenzen.nth(1)).toHaveText("Straßennetz Testland (WFS), © Testland Straßenbau – dl-de/by-2-0");
  await expect(lizenzen.nth(1).locator("a").first()).toHaveAttribute("href", "https://example.org/netz");
  await expect(page).toHaveURL(/f=v/);

  // Schwerverkehr: Titel der Legende; der Abschnitt einer Stadt nennt seinen Lkw und den Hinweis
  await page.locator('#thema-chips [data-thema="sv"]').click();
  await expect(legende).toContainText("Schwerverkehr je Tag – Kennwert der Quelle");
  const q = await punktBei(page, 13.405, 52.508);
  await page.mouse.click(q.x, q.y);
  await expect(detail.locator(".detail-titel")).toHaveText("Teststraße");
  await expect(detail).toContainText("24-h-Mittel 2019–2023");
  await expect(detail).toContainText("Lkw");
  await expect(detail).toContainText("Wert nur einer Fahrtrichtung");
  await expect(page).toHaveURL(/t=sv\.menge/);

  // ohne Wert: „keine Angabe“, nie 0
  const o = await punktBei(page, 13.405, 52.514);
  await page.mouse.click(o.x, o.y);
  await expect(detail.locator(".pop-hero")).toHaveText("keine Angabe");

  // Zählstelle (aus der Tabelle in index.json, nicht aus den Kacheln): Bund, ohne Lizenz
  await page.locator('#thema-chips [data-thema="kfz"]').click();
  const z = await punktBei(page, 13.388, 52.517);
  await page.mouse.click(z.x, z.y);
  await expect(detail.locator(".detail-titel")).toHaveText("A 100");
  await expect(detail.locator(".pop-hero")).toHaveText("61.000 je Tag");
  await expect(detail).toContainText("DTV 2021");
  await expect(detail).toContainText("ohne Lizenz");
  // bei kleinem Maßstab nur das Hauptnetz: die Zählstelle (61.000) ab Zoom 5 sichtbar
  const sichtbarBei5 = await page.evaluate(async () => {
    const k = window.__app.karte;
    const ruhig = new Promise((ok) => k.once("idle", ok));
    k.jumpTo({ center: [13.388, 52.517], zoom: 5.5 });
    k.triggerRepaint();
    await ruhig;
    return k.queryRenderedFeatures({ layers: ["mengen-punkte"] }).length;
  });
  expect(sichtbarBei5).toBe(1);
  await expect(page.locator("#mengen-zoom-hinweis")).toBeVisible();
  expect(fehler).toEqual([]);
});

test("Verkehrsmengen: Permalink f=v&t=sv.menge öffnet Familie und Thema", async ({ page }) => {
  await mitMengen(page);
  await oeffne(page, "#f=v&t=sv.menge");
  await page.waitForFunction(() => window.__app.zustand.familie === "v" && window.__app.mengen());
  await expect(page.locator('#familie-chips [data-familie="v"]')).toHaveAttribute("aria-checked", "true");
  await expect(page.locator('#thema-chips [data-thema="sv"]')).toHaveAttribute("aria-checked", "true");
  // Kurzzeit-Chips wie Rad gibt es hier nicht
  await expect(page.locator('#thema-chips [data-thema="rad"]')).toBeHidden();
});

test("Verkehrsmengen fehlen: Chip aus, f=v fällt auf die Kurzzeitzählungen zurück", async ({ page }) => {
  await page.route(/\/data\/mengen\//, (route) => route.fulfill({ status: 404, body: "" }));
  await oeffne(page, "#f=v");
  await expect(page.locator('#familie-chips [data-familie="v"]')).toBeDisabled();
  expect(await page.evaluate(() => window.__app.zustand.familie)).toBe("k");
  await expect(page.locator("#familie-hinweis")).toContainText("Verkehrsmengen sind gerade nicht verfügbar");
});

test("Verkehrsmengen: kein Panel „Quellen im Ausschnitt“ – die Legende nennt die Quellen", async ({ page }) => {
  await mitMengen(page);
  const fehler = await oeffne(page, "#m=10.50/52.51000/13.40000");
  await expect(page.locator("#quellen-einstieg")).toBeVisible();
  await page.locator("#quellen-einstieg").click();
  await expect(page.locator("#quellen-panel")).toBeVisible();
  // zu den Verkehrsmengen: das offene Panel geht zu, der Einstieg verschwindet
  await page.locator('#familie-chips [data-familie="v"]').click();
  await page.waitForFunction(() => window.__app.zustand.familie === "v" && window.__app.mengen());
  await expect(page.locator("#quellen-panel")).toBeHidden();
  await expect(page.locator("#quellen-einstieg")).toBeHidden();
  await expect(page.locator("#quellen-mengen")).toContainText("Teststadt");
  await expect(page).not.toHaveURL(/qp=1/);
  // ein Link mit qp und qf öffnet bei den Verkehrsmengen nichts davon
  await page.goto("about:blank");
  await oeffne(page, "#f=v&qf=berlin&qp=1");
  await page.waitForFunction(() => window.__app.zustand.familie === "v" && window.__app.mengen());
  await expect(page.locator("#quellen-panel")).toBeHidden();
  await expect(page.locator("#quellen-fokus")).toBeHidden();
  expect(await page.evaluate(() => window.__app.zustand.fokus)).toBeNull();
  // zurück zu den Kurzzeitzählungen: der Einstieg ist wieder da
  await page.locator('#familie-chips [data-familie="k"]').click();
  await expect(page.locator("#quellen-einstieg")).toBeVisible();
  expect(fehler).toEqual([]);
});

test("Verkehrsmengen: Modellwerte deutlich gekennzeichnet – Legende, Quelle, Kärtchen, Seitenleiste", async ({ page }) => {
  await mitMengen(page);
  const fehler = await oeffne(page, "#f=v");
  await page.waitForFunction(() => window.__app.zustand.familie === "v" && window.__app.mengen());
  // Legende: welche Quellen Modellwerte liefern, mit Erklärung
  const legende = page.locator("#klassen-legende");
  await expect(legende.locator(".mengen-modell")).toHaveText(
    "Modellwerte, keine gezählten Werte je Abschnitt: Modellstadt (Verkehrsmengen 2019) i");
  await expect(legende.locator(".mengen-modell .info-icon")).toHaveAttribute("data-tip", /Verkehrsmodell/);
  // Quellen & Lizenzen: Marke und Text an der Quelle, die anderen ohne
  const quellen = page.locator("#quellen-mengen");
  await expect(quellen.locator(".modell-marke")).toHaveCount(1);
  await expect(quellen.locator(".quelle-eintrag", { hasText: "Modellstadt" }).locator(".modell-marke")).toHaveText("Modellwerte");
  await expect(quellen).toContainText("Modellwerte aus dem Verkehrsmodell der Modellstadt");

  // Kärtchen beim Überfahren und Seitenleiste beim Klick: „Modellwert“ an jedem Wert
  const p = await punktBei(page, 13.405, 52.502);
  await page.mouse.move(p.x, p.y);
  await expect(page.locator(".maplibregl-popup")).toContainText("DTV 2019 · Modellwert");
  await page.mouse.click(p.x, p.y);
  const detail = page.locator("#mengen-detail");
  await expect(detail.locator(".detail-titel")).toHaveText("Modellallee");
  await expect(detail.locator(".pop-hero")).toHaveText("30.000 je Tag");
  await expect(detail.locator(".mengen-hero")).toContainText("DTV 2019 · Modellwert");
  await expect(detail.locator(".mengen-modell-hinweis")).toContainText("Modellwert, kein gezählter Wert");
  await expect(detail.locator(".mengen-modell-hinweis")).toContainText("Zählungen bis 2019");
  // nicht „aus wenigen Zähltagen hochgerechnet“ wie bei den gezählten Kennwerten
  await expect(detail.locator(".mengen-hinweis")).toHaveText(
    "Kennwert aus einem Verkehrsmodell, kein gezählter Tag. Darum eine eigene Farbskala.");
  // der Anteil des Schwerverkehrs nennt, worauf er sich bezieht
  await expect(detail).toContainText("Schwerverkehrsanteil (DTVw)");
  await expect(detail).toContainText("7,5 %");
  // ein gezählter Wert trägt keine solche Kennzeichnung
  const g = await punktBei(page, 13.405, 52.52);
  await page.mouse.click(g.x, g.y);
  await expect(detail.locator(".detail-titel")).toHaveText("B 2");
  await expect(detail.locator(".mengen-modell-hinweis")).toHaveCount(0);
  await expect(detail.locator(".mengen-hinweis")).toContainText("hochgerechnet");
  await expect(detail).not.toContainText("Modellwert");
  expect(fehler).toEqual([]);
});
