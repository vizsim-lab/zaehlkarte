// Vertrag Pipeline <-> Frontend: Felder in index.json, manifest.json und datenlage.json, die js/ lesen.
import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { DAUER_VERSION } from "../../js/data/dauer.js";
import { KENNZAHLEN, MENGEN_VERSION } from "../../js/data/mengen.js";

test("index.json und manifest.json haben die erwarteten Felder", async ({ request }) => {
  const manifest = await (await request.get("/data/manifest.json")).json();
  expect(manifest.version).toBe(1);
  // „stroeme“ (Werte je Strom für andere Werkzeuge) kommt mit dem nächsten Neubau der Daten
  expect(Object.keys(manifest.dateien).filter((k) => k !== "stroeme")).toEqual(["index", "details", "datenlage"]);
  const index = await (await request.get(`/data/${manifest.dateien.index}`)).json();
  expect(index.stellen.felder).toEqual(["id", "quelle", "name", "typ", "lon", "lat", "lage", "chunk"]);
  expect(index.zaehlungen.felder).toEqual(["stelle", "datum", "tag", "fenster", "g", "w", "w16", "w24", "sp", "l"]);
  expect(index.gruppen).toEqual(["kfz", "sv", "rad", "fuss", "kind"]);
  expect(index.quellen).toEqual(manifest.quellen.map((q) => q.code));
  const chunk = index.stellen.werte[0][7];
  const details = await (await request.get(`/data/${manifest.dateien.details.replace("{n}", chunk)}`)).json();
  expect(Object.keys(details.zaehlungen).length).toBeGreaterThan(0);
  for (let n = 0; n < manifest.details_anzahl; n += 1) {
    expect((await request.get(`/data/details/${n}.json`)).ok()).toBe(true);
  }
  // Spitzenstunden ohne Stundenreihe (Potsdam): von/bis in Minuten, Werte je Gruppe
  const potsdam = index.quellen.indexOf("potsdam");
  const stelle = index.stellen.werte.find((s) => s[1] === potsdam);
  if (stelle) {
    const d = await (await request.get(`/data/${manifest.dateien.details.replace("{n}", stelle[7])}`)).json();
    const mitSpitzen = Object.values(d.zaehlungen).find((z) => z.spitzen);
    expect(mitSpitzen.stunden).toBeUndefined();
    for (const s of mitSpitzen.spitzen) {
      expect(typeof s.von).toBe("number");
      expect(s.bis - s.von).toBe(60);
      expect(Object.keys(s.werte).length).toBeGreaterThan(0);
      expect(index.gruppen).toContain(s.nach);
    }
  }
  expect(manifest.kriterien).toBeUndefined();
  for (const q of manifest.quellen) {
    expect(q.lizenzen.length).toBeGreaterThan(0);
    for (const l of q.lizenzen) lizenzOderOhne(l);
  }
});

test("stroeme/{quelle}-{jahr}.json: Werte je Strom (liest nicht die Karte, sondern andere Werkzeuge)", async ({ request }) => {
  const manifest = await (await request.get("/data/manifest.json")).json();
  test.skip(!manifest.dateien.stroeme, "die Kartendaten sind noch ohne Ströme gebaut");
  expect(manifest.dateien.stroeme).toBe("stroeme/{quelle}-{jahr}.json");
  const index = await (await request.get(`/data/${manifest.dateien.index}`)).json();
  const ids = new Set(index.stellen.werte.map((s) => s[0]));
  for (const [quelle, jahre] of Object.entries(manifest.stroeme)) {
    expect(index.quellen).toContain(quelle);
    const jahr = jahre[jahre.length - 1];
    const datei = await (await request.get(`/data/${manifest.dateien.stroeme.replace("{quelle}", quelle).replace("{jahr}", jahr)}`)).json();
    expect(datei.version).toBe(1);
    expect(datei.quelle).toBe(quelle);
    const [kennung, z] = Object.entries(datei.zaehlungen)[0];
    expect(typeof kennung).toBe("string");
    expect(Object.keys(z)).toEqual(["stelle", "datum", "tag", "fenster", "intervall", "lieferung", "h0", "arme", "stroeme"]);
    expect(ids.has(z.stelle)).toBe(true);
    expect(z.datum.slice(0, 4)).toBe(String(jahr));
    for (const a of z.arme) {
      expect(Object.keys(a)).toEqual(["nr", "name", "winkel"]);
      if (a.winkel !== null) expect(a.winkel >= 0 && a.winkel < 360).toBe(true);
    }
    const nummern = new Set(z.arme.map((a) => a.nr));
    for (const s of z.stroeme) {
      expect(nummern.has(s.von) && nummern.has(s.nach)).toBe(true);
      for (const [g, werte] of Object.entries(s.stunden)) {
        expect(index.gruppen).toContain(g);
        expect(Array.isArray(werte)).toBe(true);
      }
    }
  }
});

/** Eine Lizenz – oder ohne Lizenz (CLAUDE.md): wie herausgegeben, Tag der Prüfung, keine daneben. */
function lizenzOderOhne(l) {
  if (!l.ohne_lizenz) {
    expect(l.lizenz).toBeTruthy();
    return;
  }
  expect(l.lizenz).toBeNull();
  expect(l.ohne_lizenz.herausgegeben).toMatch(/\S/);
  expect(l.ohne_lizenz.geprueft).toMatch(/^\d{4}-\d{2}-\d{2}$/);
}

// Datenlage (Version 2, pipeline/src/zaehlkarte/datenlage.py): die echte Datei und die Fixture der
// Browser-Tests (tests/web/fixtures/datenlage.json) – so kann die Fixture nicht vom Vertrag abweichen.
test("datenlage.json hat die erwarteten Felder, die Fixture ebenso", async ({ request }) => {
  const echt = await (await request.get("/data/datenlage.json")).json();
  const fixture = JSON.parse(readFileSync(new URL("./fixtures/datenlage.json", import.meta.url)));
  const KURZZEIT = ["stand", "quellen", "zaehlungen", "was", "situation", "empfehlung", "weg", "anfrage", "links"];
  const DAUER = ["stand", "quellen", "was", "situation", "links"];
  for (const dl of [echt, fixture]) {
    expect(dl.version).toBe(2);
    const staende = Object.keys(dl.stand.kurzzeit);
    for (const namen of [dl.stand.dauer, dl.stand_en.kurzzeit, dl.stand_en.dauer]) expect(Object.keys(namen)).toEqual(staende);
    for (const { geometry, properties: p } of dl.features) {
      expect(geometry.coordinates).toHaveLength(2);
      expect(p.ags).toMatch(/^(\d{5}|\d{8})$/);
      for (const k of ["name", "land", "recht", "kontakt", "kurzzeit", "dauer"]) expect(p).toHaveProperty(k);
      expect(p.kurzzeit || p.dauer).toBeTruthy();
      // der Stand flach, nur wo die Familie einen Eintrag hat (Filter der Ebene: "has")
      expect("stand_k" in p).toBe(!!p.kurzzeit);
      expect("stand_d" in p).toBe(!!p.dauer);
      if (p.kurzzeit) {
        expect(Object.keys(p.kurzzeit)).toEqual(KURZZEIT);
        expect([p.stand_k, staende.includes(p.kurzzeit.stand)]).toEqual([p.kurzzeit.stand, true]);
      }
      if (p.dauer) {
        expect(Object.keys(p.dauer)).toEqual(DAUER);
        expect([p.stand_d, staende.includes(p.dauer.stand)]).toEqual([p.dauer.stand, true]);
      }
    }
  }
  expect(fixture.stand).toEqual(echt.stand);
  expect(fixture.stand_en).toEqual(echt.stand_en);
});

// Dauerzählstellen (eigener Bau, Release-Asset): Vertrag prüfen, wenn sie im Build liegen.
// Ändert ein Branch den Vertrag (VERSION in dauer/site.py, DAUER_VERSION in js/data/dauer.js), hat
// das Release-Asset bis nach dem Merge noch den alten: im PR und lokal wird der Test dann
// übersprungen; auf main hält er die Auslieferung an, bis „Dauerzählstellen bauen“ das Asset neu
// gebaut und die CI neu gestartet hat (der Workflow läuft nach jedem Push auf src/zaehlkarte/dauer/).
test("dauer/index.json, Jahres- und Detaildateien haben die erwarteten Felder", async ({ request }) => {
  const r = await request.get("/data/dauer/index.json");
  test.skip(!r.ok(), "keine Dauerzählstellen im Build (Release-Asset fehlt)");
  const d = await r.json();
  // vor dem Merge: im PR, lokal und auf jedem anderen Branch als main (Läufe von Hand)
  const vorMerge = process.env.GITHUB_EVENT_NAME === "pull_request" || !process.env.CI
    || (process.env.GITHUB_REF ?? "refs/heads/main") !== "refs/heads/main";
  test.skip(vorMerge && d.version < DAUER_VERSION,
    `Release-Asset mit Vertrag ${d.version}, dieser Stand erwartet ${DAUER_VERSION} – nach dem Merge baut „Dauerzählstellen bauen“ es neu`);
  expect(d.version, "Vertrag des Release-Assets (neu bauen: Workflow „Dauerzählstellen bauen“)").toBe(DAUER_VERSION);
  expect(d.stellen.felder).toEqual(["id", "quelle", "name", "abschnitt", "richtung", "lon", "lat", "von", "bis", "g", "land", "ags", "chunk"]);
  // Land je Stelle (Vertrag 6): für jede Stelle ein Kalender; Quellen des Bundes ohne eigenes Land
  const iLand = d.stellen.felder.indexOf("land");
  const tageGesamt = Math.round((Date.parse(d.bis) - Date.parse(d.von)) / 86_400_000) + 1;
  expect(d.stellen.werte.every((w) => d.kalender[w[iLand]]?.length === tageGesamt)).toBe(true);
  // Gemeinde je Stelle (Vertrag 5): Gemeindeschlüssel aus VG250 oder null; die Grenzen als Quelle
  const iAgs = d.stellen.felder.indexOf("ags");
  expect(d.stellen.werte.every((w) => w[iAgs] === null || /^\d{8}$/.test(w[iAgs]))).toBe(true);
  if (d.gemeinden !== null) {
    expect(d.stellen.werte.some((w) => w[iAgs] !== null)).toBe(true);
    for (const k of ["titel", "herausgeber", "lizenz", "lizenz_url", "herkunft_url", "quellenvermerk"]) expect(d.gemeinden[k]).toMatch(/\S/);
    expect(d.gemeinden.stand).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  }
  expect(Object.keys(d.dateien)).toEqual(["tage", "details"]);
  const bekannt = ["kfz", "lkw", "sv", "rad", "fuss"];
  expect(d.gruppen.length).toBeGreaterThan(0);
  expect(d.gruppen.every((g) => bekannt.includes(g))).toBe(true);
  expect(d.standardtag >= d.von && d.standardtag <= d.bis).toBe(true);
  for (const q of d.quellen) {
    expect(q.lizenzen.length).toBeGreaterThan(0);
    for (const l of q.lizenzen) lizenzOderOhne(l);
    if (q.land !== null) expect(d.kalender[q.land].length).toBe(tageGesamt);
    expect(q.gruppen.length).toBeGreaterThan(0);
    expect(q.gruppen.every((g) => d.gruppen.includes(g))).toBe(true);
    expect(q.standardtag >= q.von && q.standardtag <= q.bis).toBe(true);
    for (const [g, [von, bis]] of Object.entries(q.zeitraeume)) {
      expect(q.gruppen).toContain(g);
      expect(von >= q.von && von <= bis && bis <= q.bis).toBe(true);
    }
    // Tageswerte der Quelle (Vertrag 4): erster und letzter Tag je Gruppe, im Zeitraum der Gruppe
    for (const [g, [von, bis]] of Object.entries(q.tageswerte)) {
      expect(q.gruppen).toContain(g);
      expect(von >= q.zeitraeume[g][0] && von <= bis && bis <= q.zeitraeume[g][1]).toBe(true);
    }
  }
  // je Gruppe mit Tageswerten und Stelle der letzte Tag, dessen Wert der Tageswert der Quelle ist
  for (const [g, liste] of Object.entries(d.tageswerte_bis)) {
    expect(d.gruppen).toContain(g);
    expect(liste.length).toBe(d.stellen.werte.length);
    expect(liste.every((x) => x === null || (x >= d.von && x <= d.bis))).toBe(true);
  }
  // je Jahr und Gruppe eine Datei (Vertrag 6), `tage_gruppen` nennt sie
  const jahrBis = d.bis.slice(0, 4);
  expect(d.dateien.tage).toBe("dauer/tage/{jahr}_{gruppe}.json");
  expect(Object.keys(d.tage_gruppen).sort()).toEqual(d.jahre.map(String).sort());
  expect(d.tage_gruppen[jahrBis].length).toBeGreaterThan(0);
  let ersteZeile = null;
  for (const g of d.tage_gruppen[jahrBis]) {
    expect(d.gruppen).toContain(g);
    const jahr = await (await request.get(`/data/${d.dateien.tage.replace("{jahr}", jahrBis).replace("{gruppe}", g)}`)).json();
    expect(jahr.gruppe).toBe(g);
    expect(jahr.werte.length).toBe(d.stellen.werte.length);
    const zeile = jahr.werte.find((x) => x);
    expect(zeile.length).toBe(jahr.tage);
    expect(zeile.every((v) => v == null || (Number.isInteger(v) && v >= 0))).toBe(true);
    ersteZeile ??= zeile;
  }
  // nie 0 für „nicht vollständig“ – Stichprobe wie bisher an der ersten Zeile mit Werten (Gruppen in
  // der Reihenfolge von d.gruppen). Nicht in jeder Gruppe: eine gezählte 0 der Quelle bleibt 0
  // (Bochum, Fuß an der Springorumtrasse, 08.07.2026).
  expect(ersteZeile.every((v) => v == null || v > 0)).toBe(true);

  // jüngster vollständig gezählter Schultag je Gruppe und Stelle: [Tag, Tagessumme] oder null –
  // im Zeitraum der Stelle, ein Schultag im Land der Stelle (Vertrag 6; eine Quelle des Bundes hat
  // kein eigenes Land), die Gruppe im Bit der Stelle
  expect(Object.keys(d.juengster).sort()).toEqual([...d.gruppen].sort());
  const felder = d.stellen.felder;
  const tagIndex = (iso) => Math.round((Date.parse(iso) - Date.parse(d.von)) / 86_400_000);
  const falsch = [];
  let gefunden = null;
  d.gruppen.forEach((g, b) => {
    expect(d.juengster[g].length).toBe(d.stellen.werte.length);
    d.juengster[g].forEach((x, i) => {
      if (x === null) return;
      const s = Object.fromEntries(felder.map((k, j) => [k, d.stellen.werte[i][j]]));
      const [tag, wert] = x;
      const ok = Number.isInteger(wert) && wert >= 0 && tag >= s.von && tag <= s.bis && (s.g & (1 << b)) !== 0
        && d.kalender[s.land]?.[tagIndex(tag)] === "s";
      if (!ok) falsch.push(`${g} ${s.id}: ${JSON.stringify(x)}`);
      if (!gefunden && tag.slice(0, 4) === d.bis.slice(0, 4)) gefunden = { g, i, tag, wert };
    });
  });
  expect(falsch.slice(0, 5)).toEqual([]);
  // dieselbe Tagessumme wie in der Jahresdatei der Gruppe
  if (gefunden) {
    const { g, i, tag, wert } = gefunden;
    const datei = d.dateien.tage.replace("{jahr}", tag.slice(0, 4)).replace("{gruppe}", g);
    const jahr = await (await request.get(`/data/${datei}`)).json();
    expect(jahr.werte[i][Math.round((Date.parse(tag) - Date.parse(`${tag.slice(0, 4)}-01-01`)) / 86_400_000)]).toBe(wert);
  }
  const { id, von, g: maske, chunk } = Object.fromEntries(felder.map((k, j) => [k, d.stellen.werte[0][j]]));
  const gruppe = d.gruppen.find((_, i) => (maske & (1 << i)) !== 0);
  const details = await (await request.get(`/data/${d.dateien.details.replace("{n}", chunk)}`)).json();
  const s = details.stellen[id];
  expect(s.von).toBe(von);
  expect(s.tage[gruppe].length).toBe(s.n[gruppe].length); // gezählte Stunden je Gruppe und Tag
  expect(s.stunden[gruppe].every((t) => t === null || t.length === 24)).toBe(true);
  for (let n = 0; n < d.details_anzahl; n += 1) {
    expect((await request.get(`/data/${d.dateien.details.replace("{n}", n)}`)).ok()).toBe(true);
  }
});

// Verkehrsmengen (eigener Bau, Release-Asset „verkehrsmengen“): Vertrag prüfen, wenn sie im Build
// liegen – wie bei den Dauerzählstellen im PR und lokal übersprungen, solange das Asset einen
// älteren Vertrag hat.
test("mengen/index.json und die Kacheln haben die erwarteten Felder", async ({ request }) => {
  const r = await request.get("/data/mengen/index.json");
  test.skip(!r.ok(), "keine Verkehrsmengen im Build (Release-Asset fehlt)");
  const m = await r.json();
  const vorMerge = process.env.GITHUB_EVENT_NAME === "pull_request" || !process.env.CI;
  test.skip(vorMerge && m.version < MENGEN_VERSION,
    `Release-Asset mit Vertrag ${m.version}, dieser Stand erwartet ${MENGEN_VERSION} – nach dem Merge baut „Verkehrsmengen bauen“ es neu`);
  expect(m.version, "Vertrag des Release-Assets (neu bauen: Workflow „Verkehrsmengen bauen“)").toBe(MENGEN_VERSION);
  for (const k of ["erzeugt", "datei", "ebenen", "minzoom", "maxzoom", "leiter", "hinweise", "anzahl", "bbox", "quellen"]) {
    expect(m).toHaveProperty(k);
  }
  expect(m.ebenen).toEqual(["linien"]);
  expect(m.quellen.length).toBeGreaterThan(0);
  // Zählstellen als Tabelle: Felder fest, je Zeile so viele Werte wie Felder, Quelle bekannt
  expect(m.punkte.felder).toEqual(["q", "lon", "lat", "z", "kfz", "sv", "svp", "j", "zr", "kl", "s", "n", "id", "h"]);
  expect(m.punkte.werte.length).toBe(m.anzahl.punkte);
  for (const z of m.punkte.werte.slice(0, 500)) {
    expect(z.length).toBe(m.punkte.felder.length);
    expect(m.quellen[z[0]]).toBeTruthy();
    expect(z[4] === null || z[4] > 0).toBe(true); // nie 0
  }
  for (const q of m.quellen) {
    expect(["bund", "land", "kommune"]).toContain(q.ebene);
    expect(KENNZAHLEN).toContain(q.kennzahl);
    // Modellwerte nur mit Text (seit Vertrag 2); der Anteil des Schwerverkehrs nennt seine Kennzahl
    expect(q.modell === null || (typeof q.modell === "string" && q.modell.length > 20)).toBe(true);
    expect(q.svp_kennzahl === null || KENNZAHLEN.includes(q.svp_kennzahl)).toBe(true);
    // die Werte, dazu bei Lage aus einem anderen Datensatz das Netz mit eigener Lizenz (`netz`)
    expect(q.lizenzen.length).toBeGreaterThanOrEqual(1);
    for (const l of q.lizenzen) {
      expect(Boolean(l.lizenz && l.lizenz_url) || Boolean(l.ohne_lizenz && l.herkunft_url)).toBe(true);
    }
    expect(q.lizenzen.slice(1).every((l) => l.code === "netz" && l.lizenz && l.herkunft_url)).toBe(true);
  }
  // die Kacheln: PMTiles Version 3, über Range-Anfragen lesbar
  const k = await request.get(`/data/mengen/${m.datei}`, { headers: { range: "bytes=0-126" } });
  expect([200, 206]).toContain(k.status());
  const kopf = await k.body();
  expect(kopf.subarray(0, 7).toString()).toBe("PMTiles");
  expect(kopf[7]).toBe(3);
});
