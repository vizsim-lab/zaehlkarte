#!/usr/bin/env bash
# Was ein Lauf des Werkzeug-Workflows tut – vor jedem Push anpassen. Läuft im Wurzelordner
# dieses Branches; Ergebnisse nach ergebnis/ (werden danach committet).
set -u

# Prüfung 14.11.2026: eine Dauer-Quelle mit dem Adapter eines App-Branches holen und lesen –
# Kennzahlen je Zählstelle, Jahresgrenzen, Zeitumstellung, Kartendaten nur dieser Quelle
# (tools/quelle_pruefen.py, ergebnis/<code>/). Erst VMZ Niedersachsen (vmz-rad), dann Dresden,
# dann Fuß (Augsburg, Bochum), dann Neuss RS5 und Würzburg Passanten (Branch neuss-wuerzburg), dann Augsburgs
# Radzählstationen mit Tageswerten der Quelle (Branch tageswerte), jetzt Hamburgs Tageswerte.
pruefe() {  # pruefe <branch> <code>
  local ziel="$GITHUB_WORKSPACE/ergebnis/$2"
  mkdir -p "$ziel"
  rm -rf app && git clone -q --depth 1 -b "$1" https://github.com/vizsim-lab/zaehlkarte app
  git -C app rev-parse HEAD > "$ziel/stand.txt"
  ( cd app/pipeline && uv sync --locked -q && timeout 40m uv run python "$GITHUB_WORKSPACE/tools/quelle_pruefen.py" "$2" "$ziel" ) 2>&1 | tail -80 > "$ziel/lauf.txt" || true
}
# Neuss RS5: geprüft (ergebnis/neuss_rad)
# Würzburg Passanten: geprüft (ergebnis/wuerzburg_fuss)
# Augsburgs Radzählstationen: geprüft (ergebnis/augsburg_rad)
# Hamburg, Layer „1-Tag“ (15.11.2026): erkundet (tools/hamburg_tage.py, ergebnis/hamburg_tage)
#
# Hamburg mit Tageswerten der Quelle (Branch hamburg-tageswerte): mit dem Gedächtnis der Stunden
# aus dem Release – wie der erste Lauf nach dem Merge (Stunden 14 Tage neu, Tageswerte ganz);
# Speicherbedarf mit /usr/bin/time; die Tagesdateien des Gedächtnisses nach ergebnis/<code>/.
pruefe_gd() {  # pruefe_gd <branch> <code> – mit dem Gedächtnis der Quelle aus dem Release
  local ziel="$GITHUB_WORKSPACE/ergebnis/$2"
  mkdir -p "$ziel/gedaechtnis"
  rm -rf app && git clone -q --depth 1 -b "$1" https://github.com/vizsim-lab/zaehlkarte app
  git -C app rev-parse HEAD > "$ziel/stand.txt"
  local roh="app/pipeline/data/raw/$2/gedaechtnis"
  local tmp="$RUNNER_TEMP/gd_$2"
  mkdir -p "$roh" "$tmp"
  local rid
  rid=$(gh api repos/vizsim-lab/zaehlkarte/releases/tags/dauerzaehlstellen -q .id)
  for name in $(gh api --paginate "repos/vizsim-lab/zaehlkarte/releases/$rid/assets?per_page=100" -q '.[].name' | grep "^$2__"); do
    gh release download dauerzaehlstellen -R vizsim-lab/zaehlkarte -p "$name" -D "$tmp" --clobber
    mv "$tmp/$name" "$roh/${name#"$2"__}"
  done
  ls -la "$roh" > "$ziel/gedaechtnis_vorher.txt"
  local zeit=""
  [ -x /usr/bin/time ] && zeit="/usr/bin/time -v"
  ( cd app/pipeline && uv sync --locked -q && $zeit timeout 50m uv run python "$GITHUB_WORKSPACE/tools/quelle_pruefen.py" "$2" "$ziel" ) > "$ziel/lauf_ganz.txt" 2>&1 || true
  tail -c 20000 "$ziel/lauf_ganz.txt" > "$ziel/lauf.txt" && rm -f "$ziel/lauf_ganz.txt"
  cp "$roh"/tage_*.csv.gz "$ziel/gedaechtnis/" 2>/dev/null || true
  ls -la "$roh" > "$ziel/gedaechtnis_nachher.txt"
}
# Datensatzbeschreibungen: geholt (ergebnis/hamburg_tage/portal_*.txt); zweiter Lauf mit dem
# Stand von #28 geprüft (gemergt 15.11.).
#
# Leipzig, Tageswerte „pro Tag der letzten 2 Jahre“ (15.11.2026): Format, Zeitraum, Lieferungen,
# Jahnallee, Lizenz beider Datensätze; Rohdateien gepackt für den Vergleich mit dem Gedächtnis
# erkundet (ergebnis/leipzig_tage), dazu die Seiten der Datensätze (die CKAN-API sperrt
# robots.txt; Lizenz nennen die Seiten nicht, die Metadaten je Ressource dl-de/by-2-0).
# Prüfung mit dem Stand des Branch leipzig-tageswerte: geprüft (ergebnis/leipzig_rad), PR #30.
#
# Würzburg, Passantenzählung (15.11.2026): die älteren Datensätze je Standort und die Tagesdaten –
# Felder, Zeitraum, Lizenz, Export (über die Abrufe der App, robots-Ausnahme von wuerzburg_fuss)
erkunde_ods() {  # erkunde_ods <branch> <code> <datensatz> …
  local ziel="$GITHUB_WORKSPACE/ergebnis/ods_$2"
  mkdir -p "$ziel"
  rm -rf app && git clone -q --depth 1 -b "$1" https://github.com/vizsim-lab/zaehlkarte app
  local b="$1" c="$2"
  shift 2
  ( cd app/pipeline && uv sync --locked -q && timeout 30m uv run python "$GITHUB_WORKSPACE/tools/ods_erkunden.py" "$c" "$ziel" "$@" ) > "$ziel/lauf.txt" 2>&1 || true
  echo "$b" > "$ziel/branch.txt"
}
# erkundet (ergebnis/ods_wuerzburg_fuss): Tagesdaten seit 2020 (Ortstage), die Datensätze je
# Standort nur 24 Stunden. Prüfung mit dem Stand des Branch wuerzburg-passanten-tage: geprüft
# (ergebnis/wuerzburg_fuss), PR #31.
#
# Gemeinde je Dauerzählstelle (15.11.2026, Branch gemeinden): VG250 des BKG – robots.txt,
# Verzeichnisse, Datei, Prüfsumme, Felder; dann die Stellen des Release-Assets und die
# Kurzzeit-Stellen mit zaehlkarte.gemeinden zuordnen (tools/vg250_erkunden.py, ergebnis/vg250).
vg250() {  # vg250 <branch>
  local ziel="$GITHUB_WORKSPACE/ergebnis/vg250"
  mkdir -p "$ziel"
  rm -rf app && git clone -q --depth 1 -b "$1" https://github.com/vizsim-lab/zaehlkarte app
  git -C app rev-parse HEAD > "$ziel/stand.txt"
  gh release download dauerzaehlstellen -R vizsim-lab/zaehlkarte -p dauer.tar.gz -D "$RUNNER_TEMP" --clobber
  tar -xzf "$RUNNER_TEMP/dauer.tar.gz" -C "$RUNNER_TEMP" dauer/index.json
  ( cd app/pipeline && uv sync --locked -q && timeout 40m uv run python "$GITHUB_WORKSPACE/tools/vg250_erkunden.py" "$ziel" "$RUNNER_TEMP/dauer/index.json" "$GITHUB_WORKSPACE/app/public/data/index.json" ) > "$ziel/lauf.txt" 2>&1 || true
  tail -c 20000 "$ziel/lauf.txt" > "$ziel/lauf_ende.txt"
}
# Erster Lauf: robots.txt 404 (alles erlaubt), 2026 kein geo84 – zweiter Lauf mit UTM 32:
# geprüft (ergebnis/vg250), PR #35.
#
# Moers, Fußgänger Steinstraße (15.11.2026): Datensätze auf offenesdatenportal.de finden
# (HTML-Suche), Ressourcen aus dem DCAT-Dokument, alle Dateien „nach Stunden“ und „nach
# Tagen“ gepackt nach ergebnis/moers_fuss/roh/ (tools/moers_fuss_erkunden.py, nur stdlib,
# robots.txt über tools/robots.py, Crawl-delay 10 s).
# geprüft (ergebnis/moers_fuss): 54 Monatsdateien je Datensatz, DCAT ohne Lizenz.
# mkdir -p ergebnis/moers_fuss
# timeout 60m python3 tools/moers_fuss_erkunden.py ergebnis/moers_fuss > ergebnis/moers_fuss/lauf.txt 2>&1 || true
#
# Moers, Fußgänger Steinstraße, zweiter Schritt (15.11.2026): Lizenz aus den HTML-Seiten der
# Datensätze und einer Ressource (das DCAT-Dokument nennt keine), Lage aus OpenStreetMap
# (tools/moers_fuss_lizenz.py).
# geprüft (ergebnis/moers_fuss_lizenz): dl-de/zero-2-0 auf beiden Datensatzseiten und je
# Ressource; Overpass über die Fläche „Moers“: Zeitgrenze bei allen drei Servern.
# mkdir -p ergebnis/moers_fuss_lizenz
# timeout 20m python3 tools/moers_fuss_lizenz.py ergebnis/moers_fuss_lizenz > ergebnis/moers_fuss_lizenz/lauf.txt 2>&1 || true
# Zweiter Versuch nur für die Lage, mit Ausschnitt: Overpass wieder Zeitgrenze (alle drei).
# mkdir -p ergebnis/moers_fuss_osm
# timeout 15m python3 tools/moers_fuss_lizenz.py ergebnis/moers_fuss_osm --nur-osm > ergebnis/moers_fuss_osm/lauf.txt 2>&1 || true
# Dritter Versuch: Nominatim (strukturierte Suche, Geometrie der Straße) und Overpass mit
# kleinerem Ausschnitt.
# geprüft (ergebnis/moers_fuss_osm2): Nominatim gesperrt (robots.txt), Overpass über
# private.coffee: Steinstraße = Weg 10955855 (Fußgängerzone, 304 m) – Lage in der Quelldatei.
# mkdir -p ergebnis/moers_fuss_osm2
# timeout 15m python3 tools/moers_fuss_lizenz.py ergebnis/moers_fuss_osm2 --nur-osm > ergebnis/moers_fuss_osm2/lauf.txt 2>&1 || true
#
# Moers, Fußgänger Steinstraße: Adapter des App-Branches `moers-fuss` gegen das Portal prüfen
# (holen über abruf mit Crawl-delay 10 s – 54 Monatsdateien, rund zehn Minuten; lesen, Kartendaten).
# geprüft (ergebnis/moers_fuss), PR gemergt.
# pruefe moers-fuss moers_fuss
#
# Saarbrücken, Passanten Bahnhofstraße (07.12.2026): Adapter des App-Branches
# `saarbruecken-fuss` gegen das Open-Data-Portal prüfen (CKAN-API, eine CSV; lesen,
# Kartendaten); die Rohdatei samt abruf.json nach ergebnis/saarbruecken_fuss/roh/. Lage der
# Fußgängerzone aus OpenStreetMap (tools/saarbruecken_osm.py, ergebnis/saarbruecken_osm/).
pruefe saarbruecken-fuss saarbruecken_fuss
mkdir -p ergebnis/saarbruecken_fuss/roh
cp app/pipeline/data/raw/saarbruecken_fuss/* ergebnis/saarbruecken_fuss/roh/ 2>/dev/null || true
mkdir -p ergebnis/saarbruecken_osm
timeout 10m python3 tools/saarbruecken_osm.py ergebnis/saarbruecken_osm > ergebnis/saarbruecken_osm/lauf.txt 2>&1 || true
