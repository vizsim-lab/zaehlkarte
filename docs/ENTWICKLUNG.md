# Entwicklung

Aufbau des Repositorys, Befehle für Pipeline und Karte, die Workflows. Die Regeln für jede
Änderung stehen in [CLAUDE.md](../CLAUDE.md), wie man Quellen findet in [AGENTS.md](../AGENTS.md).

## Aufbau

```
pipeline/            uv-Paket `zaehlkarte`: Rohdaten -> ein Zählungsschema -> Kartendaten
  config/              die einzige Quellenliste: je Quelle eine Datei, Datenlage je Land,
                       Rechtslage, robots-Ausnahmen, Ferien (Aufbau: config/README.md)
  src/zaehlkarte/adapters/  ein Adapter je Format (berlin_zda, mobidata_bw, muenster, moers_radar,
                            olpe_radar, konstanz_mobil, potsdam_pdf, xanten_pdf,
                            tuebingen_pdf, neubulach_pdf)
  src/zaehlkarte/dauer/     Familie Dauerzählstellen (berlin_viz, hamburg_sta, readi_urbanpulse,
                            bw_land, baysis_dauz, bast_stunden;
                            Rad: mobidata_eco, muenster_rad, aachen_rad, berlin_rad,
                            muenchen_rad, ods_eco, dortmund_rad, essen_rad, bochum_rad,
                            bonn_rad, duesseldorf_rad, leipzig_rad, rostock_rad), eigener Bau
  src/zaehlkarte/mengen/    Familie Verkehrsmengen (Adapter wfs, shape, tabelle, st, koeln,
                            kommunal_wfs; Kacheln mit manby), eigener Bau
  src/zaehlkarte/shapefile.py, projektion.py   Shapefile lesen, Gauß-Krüger/UTM nach Länge/Breite
                            (ohne GDAL; Gemeinden und Verkehrsmengen)
public/data/         die Kartendaten (erzeugt, im Git): manifest, index, details/NN, datenlage;
                     dazu stroeme/<quelle>-<jahr> (Werte je Strom und Arm, für andere Werkzeuge)
public/data/dauer/   Dauerzählstellen (erzeugt, NICHT im Git – Release-Asset, siehe unten)
public/data/mengen/  Verkehrsmengen: index.json und mengen.pmtiles (erzeugt, NICHT im Git –
                     Release-Asset, siehe unten)
public/logo/         Logo, Signet und kleines Zeichen (SVG); Favicons und App-Icon in public/
docs/                Quellen, was die Karte zeigt, Entwicklung, Logo; DATENLAGE.md (erzeugt)
index.html, main.js, js/, style.css   die Karte (Vite, MapLibre, Positron von OpenFreeMap)
  js/sprache/          Texte der Oberfläche DE/EN (texte.js) und der Umschalter
tests/               unit/ (node --test), web/ (Playwright gegen den Build)
```

```bash
# Pipeline (aus pipeline/)
uv sync
uv run zaehlkarte fetch      # Rohdaten nach pipeline/data/raw/
uv run zaehlkarte site       # Kartendaten nach public/data/
uv run zaehlkarte datenlage  # nur datenlage.json und docs/DATENLAGE.md (geänderte Datenlage-Texte)
uv run zaehlkarte dauer fetch && uv run zaehlkarte dauer site   # Dauerzählstellen
uv run zaehlkarte mengen fetch && uv run zaehlkarte mengen site # Verkehrsmengen (mengen.pmtiles)
uv run pytest && uvx ruff check

# Karte (aus der Wurzel)
npm ci
npm run dev                  # http://localhost:5173
npm run test:unit && npm run test:web
```

Eine neue Quelle: eine Datei in `pipeline/config/quellen/<familie>/` (Aufbau:
[pipeline/config/README.md](../pipeline/config/README.md)), Adapter in
`src/zaehlkarte/adapters/` (liefert `Zaehlung`-Objekte, siehe `modell.py`), Test mit einer
kleinen synthetischen Datei in `pipeline/tests/`. Wie man Quellen findet und was nicht
funktioniert hat: [AGENTS.md](../AGENTS.md).

## Daten erneuern

Die Daten erneuert der Workflow „Kartendaten neu bauen“ (monatlich und von Hand) als Pull
Request; scheitert der Abruf einer Quelle, endet er rot ohne PR und nennt sie. Die
Dauerzählstellen baut der Workflow „Dauerzählstellen bauen“ (wöchentlich, von Hand und bei
Änderungen an `pipeline/src/zaehlkarte/dauer/` oder der Konfiguration) und legt sie als
Release-Asset `dauerzaehlstellen/dauer.tar.gz` ab – Daten, die sich laufend ändern, gehören
nicht ins Git. Eine Quelle, die scheitert, hält die anderen nicht auf; sie steht als Warnung am
Lauf und kommt mit ihrem letzten Stand in die Karte: Die Rohdaten jeder Quelle liegen zwischen
den Läufen im Actions-Cache (bei Hamburg und Leipzig nur die Stammdaten, ihre Werte im
Gedächtnis, siehe unten). Hamburgs und Leipzigs Stammdaten liegen zusätzlich im Gedächtnis –
fehlt der Rückfall im Cache, baut der Lauf mit ihnen. Die CI holt das Asset vor dem Build;
fehlt es auf einem Branch, zeigt die Karte nur die Kurzzeitzählungen.

Manche Quellen holt der Wochenlauf nur einmal im Monat (`abruftakt: monatlich` in der Quelldatei,
`pipeline/src/zaehlkarte/dauer/takt.py`; Beschluss der Projektleitung vom 08.12.2026: so wenig
Last bei den Quellen wie möglich):

- solche, die bei jedem Abruf alles neu liefern: Rostock (rund 200 MB), Ettlingen, Berlin Rad,
  Bonn;
- solche, die nur dank einer Ausnahme von robots.txt gehen: Würzburg, Rhein-Kreis Neuss, Neuss,
  Dortmund, Rostock, Bochum.

Zwischen zwei Abrufen baut der Lauf mit ihrem Stand aus dem Actions-Cache. Scheitert ein Abruf,
versucht es schon der nächste Wochenlauf wieder. Hamburg und Leipzig holt jeder Lauf: Sie halten
ihre Stunden nur kurz vor.

Nichts Altes geht verloren, bevor das Neue da ist (`pipeline/src/zaehlkarte/dauer/letzter_stand.py`):

- **Erst laden, dann ersetzen:** Vor dem Abruf einer Quelle sichert der Lauf ihren Ordner
  (`raw/_vor_dem_abruf/<code>/`). Scheitert der Abruf, gilt wieder genau dieser Stand – auch wenn
  der Adapter schon Dateien gelöscht oder ersetzt hatte (Münster leert seinen Ordner vor dem
  Entpacken). Das Gedächtnis bleibt, wie der Abruf es hinterlassen hat: Es wächst nur.
- **Keine Quelle verschwindet still:** Der Bau vergleicht den neuen Stand mit dem
  veröffentlichten (`index.json` im Asset desselben Release, `zaehlkarte dauer site --vorher`).
  Fehlt eine Quelle, die dort Stellen hatte, hat sie keine mehr oder fehlen die Gemeinden je
  Stelle, schreibt er nichts: Der Lauf wird rot („VERLUST“), legt kein Asset ab, und die Karte
  bleibt beim alten Stand – bis die Quelle wieder antwortet oder die Projektleitung beschließt,
  sie wegzulassen (Eingabe `ohne`). Eine Quelle, die noch nie in der Karte war, fehlt weiter, ohne
  den Lauf aufzuhalten; eine, die nicht mehr `status: live` ist, darf fehlen (entfernen auf Bitte
  der Rechteinhaber). Verliert eine Quelle mehr als ein Fünftel ihrer Stellen, warnt der Lauf
  nur. Ohne veröffentlichten Stand (erste Vorschau) muss jede Quelle gebaut werden.
- **Kein Deploy ohne die Dauerzählstellen:** GitHub Pages ersetzt bei jedem Deploy die ganze
  Seite. Holt die CI auf `main` das Asset nicht (etwa eine Störung beim Download), endet sie rot,
  ohne auszuliefern – die Seite bleibt beim alten Stand, statt die Dauerzählstellen zu verlieren.

Jede Dauerzählstelle bekommt beim Bau den Schlüssel der Gemeinde, in der sie liegt (`ags`, aus
den Gemeindegrenzen VG250 des BKG, `pipeline/config/gemeinden.yaml`; einmal je Fassung geladen,
im Actions-Cache). Fehlen die Grenzen, baut der Lauf ohne Gemeinde je Stelle – abgelegt wird
das nur, wenn auch der veröffentlichte Stand keine hatte.

Die Verkehrsmengen baut der Workflow „Verkehrsmengen bauen“ (monatlich, von Hand und bei Änderungen
an `pipeline/src/zaehlkarte/mengen/` oder `pipeline/config/quellen/mengen/`) als Release-Asset
`verkehrsmengen/mengen.tar.gz` (rund 40 MB, darin `mengen/index.json` mit den Quellen und den
Zählstellen als Tabelle und `mengen/mengen.pmtiles` mit den Abschnitten). Die CI holt es wie das
der Dauerzählstellen. Gibt es noch keins, bleibt der Umschalter „Verkehrsmengen“ aus; auf `main`
liefert sie ohne das Asset nicht aus, sobald das Release existiert. Die Quellen ändern sich selten
(meist alle fünf Jahre mit der Straßenverkehrszählung). Scheitert eine, bauen die anderen, und die
Rohdaten liegen im Actions-Cache. Es gilt derselbe Schutz wie bei den Dauerzählstellen (letzter
Stand): Ein gescheiterter Abruf lässt den alten Stand der Quelle stehen. Fehlt eine
veröffentlichte Quelle, legt der Lauf nichts ab (VERLUST); weglassen geht nur mit `ohne`. Gibt es
noch keinen veröffentlichten Stand, baut der Lauf ohne Vergleich. Auf einem Branch legt er das
Asset ins Vorab-Release `vorschau-<branch>`. Solange der Workflow nicht auf `main` liegt, startet
ihn auf dem Branch die CI (`gh workflow run ci.yml --ref verkehrsmengen`, Job „Verkehrsmengen
bauen (Vorschau)“). Die Kacheln der Linien baut
[manby](https://pypi.org/project/manby/) (Rust, als Python-Paket ohne weitere Abhängigkeiten; Punkte
brauchen keine Kacheln) – ohne tippecanoe, GDAL und geopandas: Shapefile, GML, GeoJSON, CSV und
Excel liest die Pipeline selbst, Gauß-Krüger und UTM rechnet `projektion.py` (Krüger-Reihe, DHDN
nach ETRS89 mit den Parametern der .prj bzw. EPSG:1777; gegen PROJ unter 1 mm). Eine kleine Fixture
für die Browser-Tests (`tests/web/fixtures/mengen/`) erzeugt `pipeline/werkzeuge/mengen_fixture.py`.

## Gedächtnis

Hamburg hält Stundenwerte nur zwei Monate vor, Leipzig 31 Tage (Tageswerte:
Hamburg laut Beschreibung das laufende und das letzte Jahr, Leipzig zwei Jahre). Was die
Zählkarte davon aufhebt (Monatsdateien je Quelle, `<code>__stunden_JJJJ-MM.csv.gz`, die
Tageswerte je Jahr `<code>__tage_JJJJ.csv.gz` und für Hamburg die Straßennamen
`<code>__strassen.json`), liegt im selben Release. Der Workflow holt es
vor dem Abruf und legt danach ab, was sich geändert hat – nie mit weniger Werten
(`pipeline/werkzeuge/gedaechtnis.py`). Dazu die Stammdaten des letzten gelungenen Abrufs
(`<code>__stammdaten.json` bzw. `.csv`): Mit ihnen baut der Lauf, wenn die Quelle nicht
antwortet und ihr Rückfall im Actions-Cache fehlt (Hamburg, 07.12.2026). Für sie gilt die
jüngste Fassung, auch mit weniger Stellen – nie aber eine ohne Stelle. Wer diese Assets
löscht, verliert die Stunden, die die Quelle nicht mehr hat. Darum liegt jede Fassung
zusätzlich im Release `gedaechtnis-kopie-JJJJ` (eins je Jahr, nie überschrieben). Ist die
jüngste Stunde einer Quelle
älter als 10 Tage, wird der Wochenlauf rot (`zaehlkarte dauer frische`): Dann scheitert ihr Abruf
seit mindestens einer Woche, und Leipzig etwa bleiben noch gut zwei Wochen bis zum Verlust.
Ebenso, wenn die Schulferien eines Landes in drei Monaten enden (`zaehlkarte kalender`): Ferien
und Feiertage gibt es für alle 16 Länder, aus den KMK-Ferienkalendern bis 2027/28.

## Auslieferung

Jeder Push auf `main` wird nach grünen Tests nach GitHub Pages ausgeliefert.

## Vorschau

Einen Branch ansehen, ohne die Produktivseite anzufassen: Das Repo
[vizsim-lab/zaehlkarte-preview](https://github.com/vizsim-lab/zaehlkarte-preview) liefert die Branches
aus seiner `zweige.txt` unter `vizsim-lab.github.io/zaehlkarte-preview/<branch>/` aus, mit
`noindex`, einem Band „Vorschau · <branch>“ und einer Übersicht. Es baut keine Daten und schreibt
nichts in dieses Repo. Gebaut wird dort nur das Frontend des Branches; die Kurzzeitzählungen bringt
er im Git mit, Dauerzählstellen und Verkehrsmengen kommen als Release-Assets von hier – zuerst aus
dem Vorab-Release `vorschau-<branch>`, sonst aus dem Release der Produktivseite. Passt ein Asset
nicht zum Vertrag des Branches (`DAUER_VERSION`, `MENGEN_VERSION`), fehlt die Familie in seiner
Vorschau. Die Vorschau prüft alle 15 Minuten und liefert nur neu aus, wenn sich ein Branch
oder seine Daten geändert haben; sofort geht es mit „Run workflow“ im Vorschau-Repo.

Eigene Dauerzählstellen für einen Branch: „Dauerzählstellen bauen“ von Hand auf dem Branch
starten. Auf einem anderen Branch als `main` liest der Lauf das Gedächtnis nur, legt das Asset
ins Vorab-Release `vorschau-<branch>` statt ins Release `dauerzaehlstellen`, liefert die Seite
nicht neu aus und prüft weder Frische noch Kalender; er hat eine eigene Concurrency-Gruppe. Die
Eingabe `ohne` (Codes, durch Komma getrennt) lässt Quellen weg, etwa eine, die gerade nicht
antwortet – der Bericht im Release (`bericht.txt`, „WEGGELASSEN“) nennt sie. Auf `main` nur auf
Beschluss der Projektleitung: Antwortet eine Quelle nicht und hat sie keine Stammdaten im
Gedächtnis, bricht der Bau sonst ab, und alle Dauerzählstellen bleiben auf dem alten Stand
(Hamburg, 07./08.12.2026). Die Quelle fehlt dann in der Karte, bis ein Lauf ohne `ohne` sie wieder
baut; ihr Gedächtnis bleibt, weil der Abruf weiterläuft und `ablegen` nie mit weniger ersetzt. Die CI
eines Branches testet gegen seine Vorschau, wenn es sie gibt. Ist der Branch gemergt oder
verworfen, das Vorab-Release löschen (es ist nur eine Kopie; das Gedächtnis liegt nie darin).
