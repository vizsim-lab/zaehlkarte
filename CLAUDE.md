# CLAUDE.md — zaehlkarte

Karte der Verkehrszählungen je Stunde und Tag aus mehreren Quellen in zwei Familien mit Zählwerten –
Kurzzeitzählungen (Knotenpunkte, Querschnitte) und Dauerzählstellen (Stunden- und Tageswerte fest
eingebauter Zähler: Detektoren, Kameras, Rad-Zählstellen) – nur Zählwerte, je Verkehrsart (Kfz,
Schwerverkehr, Rad, Fuß; bei Dauerzählstellen die Klassen der Detektoren: Kfz, Lkw bzw.
Schwerverkehr laut Detektor, Rad, Fuß). Gesucht sind alle Zählungen mit Werten je Stunde (oder
feiner) oder je Tag an einer bestimmten Stelle, gleich, wer zählt – Kommune, Kreis, Land, Bund
(BASt) oder eine gemeinsame Plattform wie die VMZ Niedersachsen (Beschluss der Projektleitung,
14.11.2026; die frühere Einschränkung auf kommunale Zählstellen gilt nicht mehr) – auch an
Autobahnen und Bundesstraßen (Beschluss vom 07.12.2026: die BASt, zunächst 2023–2025; dieselbe
Zählstelle nie doppelt, `ohne_doppelte` in der Quelldatei). Dazu, getrennt davon, die dritte Familie
**Verkehrsmengen**: die Kennwerte der Quelle (DTV, DTVw, 24-h-Mittel) je Straßenabschnitt oder
Zählstelle aus den Verkehrsmengenkarten der Länder, der Straßenverkehrszählung der BASt und großer
Städte – übernommen aus `vizsim/svz` (Entwurf auf dem Branch `verkehrsmengen`, Dezember 2026).
Modellwerte gehören in keine Familie – einzige Ausnahme, deutlich als Modellwerte gekennzeichnet:
Hamburgs Verkehrsmengen 2019 (Beschluss der Projektleitung, 08.12.2026; unten, „Verkehrsmengen“).
Stil und
Aufbau des Frontends wie `vizsim/unfallkarte`,
ZDA-Leser aus `vizsim/berlin-traffic-counts_schulwege`, Quellenverwaltung wie `vizsim/svz`.
Auswertungen (etwa der Schulweg-Verdacht) gehören NICHT hierher, sondern in die Schulwege-Karte.
Überblick: `README.md` (schlank), Einzelheiten in `docs/` (QUELLEN, KARTE, ENTWICKLUNG, LOGO).
Quellenfinden und Sackgassen: `AGENTS.md`.
Diese Datei = die Regeln, die in jeder Session gelten.

## Repo-Layout
- **`pipeline/`** — uv-Paket `zaehlkarte` (Code `src/`, Config `config/`, Tests `tests/`,
  Rohdaten gitignored in `pipeline/data/`). CLI aus `pipeline/`: `uv run zaehlkarte fetch|build|site`.
- **`public/data/`** — die Kartendaten (manifest, index, details/NN, datenlage), erzeugt von
  `zaehlkarte site`, im Git. Vite kopiert `public/` unverändert nach `dist/`. Daneben
  `stroeme/<quelle>-<jahr>.json`: die Werte je Strom und die Arme mit Winkel, für Werkzeuge
  außerhalb der Karte (etwa matsim-counts-snapper); die Karte liest sie nicht.
- **`public/data/dauer/`** — Dauerzählstellen, erzeugt von `zaehlkarte dauer site`, NICHT im
  Git (gitignored): Workflow „Dauerzählstellen bauen“ legt sie als Release-Asset
  `dauerzaehlstellen/dauer.tar.gz` ab, die CI holt es vor dem Build. Im selben Release liegt
  das **Gedächtnis** der Quellen, die Stundenwerte nur kurz vorhalten (Hamburg: zwei Monate,
  Leipzig: 31 Tage; dazu die Tageswerte, `tage_JJJJ.csv.gz`, und die Stammdaten des letzten
  gelungenen Abrufs, `stammdaten.*` – mit ihnen baut der Lauf, wenn die Quelle nicht antwortet):
  Assets `<code>__<datei>` aus `pipeline/data/raw/<code>/gedaechtnis/`, geholt und abgelegt von
  `pipeline/werkzeuge/gedaechtnis.py` – nie löschen, nie mit weniger Werten ersetzen (sonst
  sind die Stunden verloren; Stammdaten: die jüngste Fassung, nie eine ohne Stelle). Eine
  zweite Kopie jeder Fassung liegt je Jahr im Release `gedaechtnis-kopie-JJJJ` (ebenso nie
  löschen); `zaehlkarte dauer frische` macht den Wochenlauf rot, wenn das Gedächtnis einer
  Quelle seit 10 Tagen nicht gewachsen ist. **Letzter Stand** (`dauer/letzter_stand.py`): Scheitert
  der Abruf einer Quelle, gilt ihr Stand von vorher; fehlt im Bau eine Quelle, die im
  veröffentlichten Stand Stellen hatte, legt der Lauf nichts ab („VERLUST“) – weglassen nur
  ausdrücklich mit `ohne` (auf main auf Beschluss der Projektleitung), nie als Folge einer
  Störung. Diesen Schutz nie umgehen.
- **`public/data/mengen/`** — Verkehrsmengen (`index.json` mit Quellen und Zählstellen,
  `mengen.pmtiles` mit den Abschnitten), erzeugt von
  `zaehlkarte mengen site`, NICHT im Git (gitignored): Workflow „Verkehrsmengen bauen“ legt sie
  als Release-Asset `verkehrsmengen/mengen.tar.gz` ab (auf einem Branch ins Vorab-Release
  `vorschau-<branch>`), die CI holt es vor dem Build. Letzter Stand wie bei den Dauerzählstellen
  (VERLUST, `ohne`).
- **Repo-Wurzel** — das Frontend (Vite): `index.html`, `main.js`, `js/`, `style.css`,
  `vite.config.js`. Build -> `dist/` (gitignored). Ungebaut läuft es nicht (nackte Imports).
- **`tests/`** — `unit/` (node --test, browserlos), `web/` (Playwright gegen den Build).

## Harte Regeln
- **`pipeline/config/` ist die einzige Quellenliste** – je Quelle eine Datei
  (`quellen/kurzzeit|dauer|mengen/<code>.yaml`, der Dateiname ist der Code), die Datenlage je Land
  (`kommunen/<LAND>.yaml`), Rechtslage, Anfragevorlage, robots-Ausnahmen, Ferien
  (`kalender/ferien/<LAND>.csv`); Aufbau in `pipeline/config/README.md`. `nr` legt die
  Reihenfolge der Quellen in den Kartendaten fest: eine neue Quelle bekommt die nächste Nummer,
  nie umnummerieren. Das Frontend bekommt alles über `manifest.json`/`datenlage.json`; nie im
  Frontend nachtragen. Rechtliche Aussagen in der Datenlage nur mit Beleg (Link).
- **Erzeugte Dateien nicht von Hand ändern:** `public/data/*`, `docs/DATENLAGE.md` (beide
  `uv run zaehlkarte site`; nur `datenlage.json` und `DATENLAGE.md` nach geänderten
  Datenlage-Texten: `uv run zaehlkarte datenlage`), `pipeline/geokodierung/berlin_ergaenzung.csv`
  (Workflow „Berlin geokodieren“), `pipeline/geokodierung/moers.csv`
  (`werkzeuge/geokodiere_moers.py`), `pipeline/abschriften/kevelaer.csv` (Abschrift der Bildseiten,
  `werkzeuge/abschrift_kevelaer.py`).
- **Datenlage** (`config/kommunen/<LAND>.yaml`, Aufbau in `pipeline/config/README.md`): je
  Kommune `ags` (amtlicher Gemeindeschlüssel, bei Kreisen der Kreisschlüssel – der Schlüssel der
  Kommune, das Land steckt darin), `name`, `lage`, und je Familie ein Block `kurzzeit:` bzw.
  `dauer:` mit `stand`, `quellen` (die Quellen der Familie, die die Kommune in die Karte bringen –
  kein Abgleich über Namen; Dauer-Quellen des Landes oder Bundes, `ebene` in der Quelldatei,
  gehören zu keiner Kommune), `was`, `situation`, `links`; bei den Kurzzeitzählungen dazu
  `empfehlung`, `weg`, `anfrage`. Eine Liste von Ständen für beide Familien (`datenlage.STAND`:
  in_karte, offen, geliefert, kandidat, ohne_lizenz, aggregiert, nur_karte, abgelehnt,
  nichts_offen). Kommunen, von denen nur Dauerzählstellen bekannt sind, haben keinen Block
  `kurzzeit:`. Die Karte zeigt alle Kommunen in beiden Ansichten, gefärbt nach dem besten Stand
  beider Familien (Ebene „Datenlage je Kommune“: anfangs aus, `dl=1` bzw. ein Steckbrief schaltet
  sie ein; bei den Verkehrsmengen nie); der Steckbrief (Klick, `js/ui/kommune.js`) zeigt je Familie und Verkehrsart,
  was in der Karte ist – welche Stellen zu einer Kommune gehören, regelt `js/data/kommune.js`. Kontakte nur als
  Funktionsadressen (keine Namen einzelner Beschäftigter), aus der FragDenStaat-Behördendatenbank;
  die Anfragevorlage (`anfrage_vorlage.yaml`) ist für alle gleich – nur die angefragte Stelle ist
  „Stadt {kommune}“ oder `anfrage.an` (etwa „Gemeinde Mühltal“); einen Anfragetext gibt es nur
  bei den Kurzzeitzählungen.
- **Frontend-Vertrag:** Feldnamen in `index.json` (`stellen.felder`, `zaehlungen.felder`,
  `gruppen`, `quellen`, `lieferungen`), Aufbau von `details/NN.json`, Dateinamen in
  `manifest.dateien`. Wer sie ändert, zieht `js/data/modell.js`, `js/ui/detail.js` und
  `tests/web/vertrag.spec.js` im selben Schritt mit. Der Aufbau von `stroeme/` (Kopf von
  `pipeline/src/zaehlkarte/site.py`, `STROEME_VERSION`) ist Vertrag mit fremden Werkzeugen:
  nur ergänzen, sonst die Version erhöhen; geprüft in `tests/web/vertrag.spec.js`. Datenlage: `datenlage.json` Version 2 (Kopf
  von `pipeline/src/zaehlkarte/datenlage.py`) – mitziehen: `js/map/ebenen.js`,
  `js/data/kommune.js`, `js/ui/kommune.js`, `main.js`,
  `tests/web/vertrag.spec.js` und die Fixture `tests/web/fixtures/datenlage.json` (die
  Browser-Tests lesen nur sie). Dauerzählstellen: Felder in
  `dauer/index.json` (`stellen.felder` samt `land` = Land der Stelle – eine Quelle des Bundes
  hat Stellen in allen Ländern und selbst kein `land` – und `ags` = Gemeinde der Stelle,
  `gruppen` = Bits von
  `g`, `dateien`, `kalender`, `standardtag`, `juengster`, `tageswerte_bis`, `gemeinden`,
  `quellen[].gruppen`/`zeitraeume`/`tageswerte`/`standardtag`/`lizenzen`), Aufbau von
  `dauer/tage/JJJJ_GRUPPE.json` und `dauer/NN.json` (Kopf von `pipeline/src/zaehlkarte/dauer/site.py`)
  – mitziehen: `js/data/dauer.js`, `js/ui/dauerdetail.js`, `tests/web/vertrag.spec.js` und die
  Fixtures `tests/web/fixtures/dauer/`, und die Vertragsversion erhöhen (`VERSION` in
  `dauer/site.py` = `DAUER_VERSION` in `js/data/dauer.js`): Bis „Dauerzählstellen bauen“ nach dem
  Merge neu gebaut hat, überspringt der Vertragstest das alte Asset im PR; auf `main` hält er die
  Auslieferung so lange an. Verkehrsmengen: `mengen/index.json` (samt der Zählstellen als
  Tabelle `punkte` und je Quelle `modell`, `svp_kennzahl` und in `lizenzen` ein Eintrag `netz`,
  wo die Lage aus einem anderen Datensatz kommt) und die Eigenschaften der Abschnitte in den Kacheln (`q`, `k`, `kfz`, `sv`,
  `svp`, `j`, `zr`, `kl`, `s`, `n`, `id`, `h`; Ebene `linien`; Kopf von
  `pipeline/src/zaehlkarte/mengen/site.py`) – mitziehen: `js/data/mengen.js`,
  `js/map/ebenen.js`, `js/ui/mengendetail.js`, `tests/web/vertrag.spec.js` und die Fixture
  `tests/web/fixtures/mengen/` (`pipeline/werkzeuge/mengen_fixture.py`); Version: `VERSION` in
  `mengen/site.py` = `MENGEN_VERSION` in `js/data/mengen.js`, wie bei den Dauerzählstellen.
- **Nur Zählwerte, keine Einstufungen.** Je Verkehrsart Menge (und bei Schwerverkehr/Rad der
  Anteil). Kinder/Jugendliche nur als Zählkategorie (Tagesgang Fuß), keine Schwellen.
  Dauerzählstellen: eine Tagessumme nur aus allen Stunden des Tages (Zeitumstellung beachten),
  sonst „nicht vollständig gezählt“ – nie auffüllen, keine Mittel über Tage, kein DTV. Liefert
  eine Quelle nur Tageswerte je Stelle und Datum, gilt ihr Tageswert wie geliefert, mit dem
  Hinweis, dass sich die Vollständigkeit nicht prüfen lässt – nie aus Wochen-, Monats- oder
  Jahreswerten abgeleitet. Im Modell: `Messreihe.tageswerte`, nur an Tagen vor der ersten
  gezählten Stunde einer Stelle (ein Tag mit fehlender Stunde wird nie mit einem Tageswert
  gefüllt); in der Karte „Tageswert der Quelle“, im CSV eine eigene Spalte. Was die
  Quelle als rekonstruiert, unplausibel oder geändert kennzeichnet (Berlins Rad-Datei: Zellfarbe;
  Eco-Counter: Status 4, „modified“), gilt als nicht gezählt; kennzeichnet sie es nicht (MobiData
  BW), steht das als Hinweis an der Quelle. Zählt eine Stelle Rad und Fuß oder Pkw gemeinsam,
  kommt sie nicht als Rad in die Karte (`ohne` in der Quelldatei). Klassen
  der Detektoren nie zusammenzählen oder ineinander umrechnen: Berlins und Ettlingens „Lkw“ und
  Hamburgs „Schwerverkehr“ bleiben eigene Gruppen der Daten, keine ist der Schwerverkehr der
  Kurzzeitzählungen. Die Karte zeigt sie unter einem Chip „Lkw/Schwerverkehr“ – jede Stelle in
  ihrer Klasse und mit deren Namen, die Legende nennt, welche Stadt welche Klasse zählt.
  Standardansicht: je Stelle der jüngste vollständig gezählte Schultag (so stehen alle Quellen
  zugleich in der Karte; der Tag steht bei jedem Wert), ein gewählter Tag gilt für alle.
- **Verkehrsmengen: Kennwerte der Quelle, nie selbst gerechnet.** Nur in dieser Familie stehen
  Jahres- oder Mehrjahresmittel – wie die Quelle sie veröffentlicht, mit Kennzahl (`DTV`, `DTVw`,
  `24h`) und Jahr bzw. Zeitraum bei jedem Wert, in eigener Farbskala (Violett, nie die Blautöne der
  Zählwerte). Nie umrechnen (kein DTVw zu DTV, kein DTV aus Stunden der Dauerzählstellen, kein
  Mittel über Quellen oder Jahre), keine Modellwerte (Umlegungen eines Verkehrsmodells; im
  Zweifel `status: research`) – außer auf Beschluss der Projektleitung, und dann deutlich
  gekennzeichnet: `modell` in der Quelldatei (woraus das Modell schöpft), in der Karte
  „Modellwert“ an jedem Wert (Kärtchen, Seitenleiste mit dem Text der Quelle), die Marke
  „Modellwerte“ an der Quelle und eine Zeile in der Legende (bisher nur Hamburg 2019, Beschluss
  vom 08.12.2026). Bezieht sich ein Wert auf eine andere Kennzahl als die Kfz (Hamburgs Anteil des
  Schwerverkehrs: DTVw), steht sie dabei (`svp_kennzahl`). Eine 0 der Quelle bei Kfz heißt „keine
  Angabe“ (grau), nie 0.
  Mehrere Quellen am selben Ort stehen nebeneinander, keine ersetzt die andere. Kein CSV-Export.
- **Wording:** Quellkategorien Jugend, Kinder, Schüler heißen „Kinder/Jugendliche“.
  `-1`/fehlend heißt „nicht gezählt“, nie 0. Werte aus verschiedenen Zählfenstern nie
  ineinander umrechnen (keine Hochrechnung 7–19 -> 24 h); die Kennzahl-Art steht immer dabei.
- **Rohdaten bleiben unverändert**; Berlin-Archive und Geokodierung sind auf Commits gepinnt,
  Münster-ZIP und -Positionen, die Konstanzer CSVs und die PDFs aus Xanten, Tübingen,
  Neubulach, Nürnberg und Kevelaer über ihre Prüfsumme
  (sha256 in der Quelldatei). Offenbare Tippfehler einer Quelle (etwa eine Koordinate) korrigiert
  die Quelldatei mit Vermerk (`lage`, Hinweis an der Quelle), nie die Rohdatei.
- **Gemeinde je Dauerzählstelle:** `ags` aus den Gemeindegrenzen VG250 des BKG
  (`config/gemeinden.yaml`, über sha256 gepinnt, dl-de/by-2-0 mit Quellenvermerk in der Karte;
  `zaehlkarte.gemeinden`, ohne Geo-Bibliothek). Die Lage entscheidet nur bei Bündeln und Quellen
  des Landes oder Bundes, zu welcher Kommune eine Stelle gehört – die eigenen Quellen einer Kommune
  (`dauer.quellen`) gehören ganz zu ihr, auch Stellen jenseits der Grenze (Hamburg zählt auch in
  Norderstedt).
- **Abrufe der Pipeline nur über `zaehlkarte.abruf`** (robots.txt nach RFC 9309 für die Kennung
  `zaehlkarte-pipeline`, Crawl-delay, Weiterleitungen), nie `requests` direkt; CKAN-Portale ohne
  ihre API über `zaehlkarte.ckan`. Was robots.txt sperrt, holt die Pipeline nur mit einer
  Ausnahme in `pipeline/config/robots.yaml` (URL-Anfänge, Quellen, Grund, seit, Anfrage beim
  Betreiber) – eine neue Ausnahme beschließt die Projektleitung (AGENTS.md, „robots.txt und die
  Pipeline“). Dauer-Quellen mit Ausnahme holt der Wochenlauf nur einmal im Monat
  (`abruftakt: monatlich`, `dauer/takt.py`).
- **Keyless:** Hintergrund OpenFreeMap (Positron, lokale `public/style.json` ohne Sprite),
  Relief Mapterhorn, Suche Photon. Keine API-Keys, keine Secrets im Repo.
- **MapLibre (ESM, v6):** nur über `js/lib/maplibre.js` importieren; wird NICHT gebündelt
  (versionierte Kopie + Importmap, `vite.config.js`). `appType: "mpa"` nicht entfernen.
  Die Karte wartet auf `style.load`, nicht auf `load` – sonst bliebe sie leer, wenn
  OpenFreeMap nicht erreichbar ist. Kacheln der Verkehrsmengen über `pmtiles://` (npm-Paket
  `pmtiles`, gepinnt; das Protokoll registriert `js/map/ebenen.js` einmal).
- **`data-tip` nur an Hinweis-Zeichen (ⓘ), nie an Knöpfen oder Links:** der Tooltip fängt
  Klicks darauf ab (Touch). Bedienelemente bekommen `title`/`aria-label`.
- **REIN halten** (kein DOM, kein window): `js/data/modell.js`, `js/data/dauer.js`, `js/data/kommune.js`,
  `js/data/mengen.js`, `js/data/quellen.js`,
  `js/ui/diagramme.js`, `js/utils/permalinkFormat.js`, `js/utils/platzRechnung.js`,
  `js/sprache/texte.js` – browserlos getestet.
  Permalink-Kürzel sind Vertrag mit geteilten Links: nie umdeuten, nur ergänzen (die Sprache
  steht nicht im #-Teil, sondern in `?lang=`).
- **Fremde Texte** (Namen, Bemerkungen aus den Daten) nur escaped ins HTML (`esc()`).
- **Lizenzen mit Einschränkung** (Ettlingen: CC BY-NC 4.0, nur nicht kommerziell; Bochum:
  dl-de/by-2-0, aber nicht für Produkte im Wettbewerb zu Eco-Counter) nur mit Hinweis an der
  Quelle (`hinweise` in der Quelldatei); die Lizenz – samt Einschränkung – steht in der
  Seitenleiste und in jeder Zeile des CSV-Exports.
- **Quellen ohne Lizenz** (Beschluss der Projektleitung, 14.11.2026; Abwägung in AGENTS.md,
  „Rechtliches“): Zählwerte, die eine öffentliche Stelle (Kommune, Kreis, Land, auch über eine
  gemeinsame Plattform wie die VMZ Niedersachsen) ohne Lizenz veröffentlicht oder auf Anfrage
  herausgegeben hat, kommen nur so in die Karte: Block `ohne_lizenz` statt `lizenz` in der
  Quelldatei (wie herausgegeben, Tag der Prüfung), Link zum Original (`portal` bzw.
  `herkunft_url`), in der Karte „ohne Lizenz“ mit Hinweis und Link „Entfernen lassen“, nie im
  CSV-Export; die Kommunen, deren Zählstellen so in die Karte kommen, stehen in der Datenlage auf
  `ohne_lizenz`. Nur die Zahlen übernehmen, keine Berichte, Grafiken oder Karten spiegeln. Nie,
  wenn die Stelle Bedingungen gestellt hat (Nutzungserklärung wie Amberg, Entgelt für die
  Weitergabe wie Magdeburg) oder die Veröffentlichung untersagt; auf Bitte der Rechteinhaber
  sofort entfernen. Ein allgemeiner Vermerk im Impressum ihrer Website (Sachsen-Anhalt: private
  Nutzung frei, öffentliche „des Angebots“ nur mit Zustimmung) ist keine solche Bedingung
  (Beschluss der Projektleitung, 08.12.2026) – ein Vermerk in der Datei selbst schon; den
  Vermerk im Impressum nennt die Quelldatei. Jede andere Quelle braucht eine Lizenzangabe – auch jede, die nicht von einer
  öffentlichen Stelle kommt (Vereine, Firmen).
- **Lizenz:** AGPL-3.0-or-later. Aus dem Schulwege-Projekt (MIT) übernommene Dateien tragen
  einen Herkunftsvermerk.

## Konventionen
- **uv**, nie `pip install`. Lint `uvx ruff check`, Tests `uv run pytest` (aus `pipeline/`).
  Die harten Regeln zur Konfiguration prüft `tests/test_konfiguration.py` an der echten
  Konfiguration (Ordner, Lizenzen, Land mit Ferien und Feiertagen, robots-Ausnahmen,
  Datenlage-Felder, jede Kommune in der Datei ihres Landes),
  `tests/test_abruf.py`, dass kein Modul das Netz an `abruf` vorbei ruft – eine neue Regel
  bekommt dort ihre Prüfung.
- **Sprache:** Deutsch in Doku, Kommentaren und Bezeichnern. Die UI ist zweisprachig
  (Deutsch Standard, Englisch per Umschalter): jeder neue UI-Text als Schlüssel in
  `js/sprache/texte.js`, in beiden Sprachen (Unit-Test prüft gleiche Schlüssel und
  Platzhalter); statisches HTML über `data-i18n`/`data-i18n-attr`. Inhalte aus den Daten
  (Hinweise, Quellenbeschreibungen, Datenlage- und Anfragetexte) bleiben deutsch und tragen
  `lang="de"`; die Namen der Stände (DE/EN, je Familie) kommen mit `datenlage.json` aus
  `datenlage.py`. CSV-Exporte bleiben in beiden Sprachen gleich (deutsche Spalten und Werte).
- **Neue Quelle:** eine Datei `pipeline/config/quellen/<familie>/<code>.yaml` mit der nächsten `nr`
  (`status: research` bis der Adapter steht), Adapter mit `lese(quelle, pfade, bericht)` und
  `Bericht`, Test mit synthetischer Datei. Mehrere Kommunen mit gleichem Format teilen sich einen
  Adapter (`adapter:`). Kurzzeit: der Abruf des Formats steht in `fetch.ABRUF`. Verkehrsmengen:
  Adapter in `src/zaehlkarte/mengen/` mit `hole(quelle, pfade)` und `lese(quelle, pfade, bericht)`,
  eingetragen in `bau.ADAPTER`; Geodaten liest die Pipeline selbst (`shapefile.py`, `projektion.py`,
  `mengen/formate.py`), Kacheln baut manby – kein GDAL, geopandas oder tippecanoe. Ferien und
  Feiertage gibt es für alle 16 Länder; das Land der Quelle wählt den Kalender
  (`config/kalender/ferien/<LAND>.csv`). Meldet `zaehlkarte kalender`, dass Ferien bald enden:
  nächsten KMK-Kalender mit `werkzeuge/kmk_ferien.py` aus dem PDF nachtragen.
- **Frontend:** `npm run dev`; vor jedem Push `npm run test:unit` und `npm run test:web`
  (Playwright sperrt das Netz außer dem Testserver – die Karte muss ohne Hintergrund laufen).
  Neues Verhalten = neuer Test in `tests/web/`. Platz der schwebenden Panels regelt
  `js/ui/platz.js` (docs/KARTE.md, „Platz für die Karte“): nie zwei Panels übereinander, die
  Knopfleiste unten links rückt nie; eine neue Seitenleiste ist ein `.detail-panel`. Die Grenze
  des Handy-Layouts (760 px, `MOBIL_BIS`) steht auch in `index.html` und `style.css`.
- **Abrufe der Werkzeuge** (Branches `werkzeug/*`): nur, was robots.txt erlaubt – für die eigene
  Kennung, für `*` und für die Kennungen von Claude; prüfen mit `tools/robots.py` (RFC 9309 samt
  `*` und `$`, Crawl-delay), nicht mit `urllib.robotparser`. FragDenStaat und GovData sperren
  Werkzeuge ganz (AGENTS.md, „Wo suchen“).
- **Daten neu bauen:** Workflow „Kartendaten neu bauen“ (`.github/workflows/daten.yml`) oder
  lokal `fetch` + `site`. Das Ergebnis kommt als PR. MobiData BW, nuernberg.de und die Portale
  von Münster, Konstanz, Potsdam und Olpe sind aus manchen Entwicklungsumgebungen nicht
  erreichbar – dann den Workflow nutzen. Dauerzählstellen: Workflow „Dauerzählstellen bauen“
  (`.github/workflows/dauer.yml`, wöchentlich; Quellen, die bei jedem Abruf alles neu liefern
  oder nur dank robots-Ausnahme gehen, nur monatlich – `abruftakt: monatlich`, nie bei Quellen mit
  Gedächtnis) – Ergebnis als Release-Asset, kein PR; danach
  startet er die CI auf `main` neu. Verkehrsmengen: Workflow „Verkehrsmengen bauen“
  (`.github/workflows/mengen.yml`, monatlich) – ebenso Release-Asset, kein PR. Das Berliner
  Archiv, `iot.hamburg.de`,
  `opendata.readi.de` (Ettlingen) und die Rad-Quellen (MobiData BW, berlin.de, Open.NRW, die
  Portale von Münster, Aachen, München, Würzburg, Neuss, Dortmund, Leipzig, Rostock, Bonn und
  Düsseldorf, Bochums GitLab, die VMZ Niedersachsen, Dresdens OGC-API, planegg.de und
  offenesdatenportal.de für Moers) sind aus der Sandbox ebenfalls nicht erreichbar
  (Werkzeug-Branch `werkzeug/dauer`, `tools/lauf.sh`); GitHub geht (Münsters Repository).
- Push auf `main` = Produktiv-Deploy nach GitHub Pages (nach grünen Frontend-Tests). Größere
  Umbauten auf einem Branch mit PR. Ansehen lässt sich ein Branch in der Vorschau
  (`vizsim-lab/zaehlkarte-preview`, docs/ENTWICKLUNG.md, „Vorschau“); eigene Dauerzählstellen
  dafür baut „Dauerzählstellen bauen“ von Hand auf dem Branch – nie in das Release
  `dauerzaehlstellen`, nie ins Gedächtnis.
