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
  src/zaehlkarte/dauer/     Familie Dauerzählstellen (berlin_viz, hamburg_sta, readi_urbanpulse;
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
Gedächtnis, siehe unten). Die CI holt das Asset vor dem Build; fehlt es, zeigt die Karte nur
die Kurzzeitzählungen.
Jede Dauerzählstelle bekommt beim Bau den Schlüssel der Gemeinde, in der sie liegt (`ags`, aus
den Gemeindegrenzen VG250 des BKG, `pipeline/config/gemeinden.yaml`; einmal je Fassung geladen,
im Actions-Cache). Fehlen die Grenzen, baut der Lauf trotzdem – ohne Gemeinde je Stelle.

Die Verkehrsmengen baut der Workflow „Verkehrsmengen bauen“ (monatlich, von Hand und bei Änderungen
an `pipeline/src/zaehlkarte/mengen/` oder `pipeline/config/quellen/mengen/`) als Release-Asset
`verkehrsmengen/mengen.tar.gz` (rund 40 MB, darin `mengen/index.json` mit den Quellen und den
Zählstellen als Tabelle und `mengen/mengen.pmtiles` mit den Abschnitten); die CI holt es wie das der
Dauerzählstellen, fehlt es, bleibt der Umschalter „Verkehrsmengen“ aus. Die Quellen ändern sich
selten (meist alle fünf Jahre mit der Straßenverkehrszählung); scheitert eine, bauen die anderen,
und die Rohdaten liegen im Actions-Cache. Die Kacheln der Linien baut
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
(`pipeline/werkzeuge/gedaechtnis.py`). Wer diese Assets löscht, verliert die Stunden, die die
Quelle nicht mehr hat. Darum liegt jede Fassung zusätzlich im Release
`gedaechtnis-kopie-JJJJ` (eins je Jahr, nie überschrieben). Ist die jüngste Stunde einer Quelle
älter als 10 Tage, wird der Wochenlauf rot (`zaehlkarte dauer frische`): Dann scheitert ihr Abruf
seit mindestens einer Woche, und Leipzig etwa bleiben noch gut zwei Wochen bis zum Verlust.
Ebenso, wenn die Schulferien eines Landes in drei Monaten enden (`zaehlkarte kalender`): Ferien
und Feiertage gibt es für alle 16 Länder, aus den KMK-Ferienkalendern bis 2027/28.

## Auslieferung

Jeder Push auf `main` wird nach grünen Tests nach GitHub Pages ausgeliefert.
