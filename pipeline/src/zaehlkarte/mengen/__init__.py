"""Verkehrsmengen: die dritte Familie der Zählkarte (Konzept: docs/KARTE.md, „Verkehrsmengen“).

Ein Kennwert je Abschnitt oder Zählstelle, so wie die Quelle ihn veröffentlicht – DTV (Mittel
aller Tage), DTVw (Mittel der Werktage) oder das Mittel einzelner 24-Stunden-Zählungen –, meist aus
wenigen gezählten Tagen hochgerechnet. Quellen: die Straßenverkehrszählung (SVZ) von Bund (BASt)
und Ländern und Kommunen, die nur solche Mittelwerte veröffentlichen (übernommen aus vizsim/svz).
Die Zählkarte rechnet nichts davon selbst; Zählungen mit Zeitverlauf (Stunden, Tage) stehen in den
anderen beiden Familien.

Ablauf: je Quelle aus config/quellen/mengen/ der Adapter (`hole` -> pipeline/data/raw/<code>/,
`lese` -> Abschnitte), dann site.schreibe -> public/data/mengen/ (index.json und die Kacheln
mengen.pmtiles, gebaut mit manby – ohne tippecanoe, GDAL oder geopandas).
"""
