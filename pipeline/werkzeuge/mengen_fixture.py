"""Fixture der Verkehrsmengen für die Browser-Tests (tests/web/fixtures/mengen/): index.json (mit
der Zählstelle) und mengen.pmtiles (Abschnitte) aus vier erfundenen Quellen in Berlin-Mitte – eine
davon mit Modellwerten (`modell`, Anteil des Schwerverkehrs an Werktagen) –
gebaut wie die echten Kartendaten (zaehlkarte.mengen.site, Kacheln mit manby). Neu erzeugen, wenn
sich der Vertrag ändert:

    uv run python werkzeuge/mengen_fixture.py   (aus pipeline/)
"""

from __future__ import annotations

import shutil
import tempfile
from datetime import date
from pathlib import Path

import numpy as np

from zaehlkarte.config import Pfade
from zaehlkarte.mengen import site
from zaehlkarte.mengen.modell import Abschnitt

ZIEL = Path(__file__).resolve().parents[2] / "tests" / "web" / "fixtures" / "mengen"
CC = {"lizenz": "CC BY 4.0", "lizenz_url": "https://creativecommons.org/licenses/by/4.0/"}


def quellen() -> list[tuple[dict, list[Abschnitt]]]:
    land = {"code": "vm_test_land", "name": "Testland (SVZ 2021)", "ebene": "land", "land": "BE",
            "kennzahl": "DTV", "portal": "https://example.org/land", "titel": "SVZ 2021 Testland",
            "herausgeber": "Landesbetrieb Test", "art": "Zählstellenbereiche (Linien)",
            "weg": "offen im WFS", "hinweise": ["DTV 2021 aus Zählungen hochgerechnet."], **CC,
            # die Lage aus einem anderen Datensatz mit eigener Lizenz (wie Sachsen-Anhalt)
            "netz": {"titel": "Straßennetz Testland (WFS)", "herausgeber": "© Testland Straßenbau",
                     "lizenz": "dl-de/by-2-0", "lizenz_url": "https://www.govdata.de/dl-de/by-2-0",
                     "herkunft_url": "https://example.org/netz"}}
    bund = {"code": "vm_test_bund", "name": "Bundesfernstraßen (SVZ 2021, Test)", "ebene": "bund",
            "kennzahl": "DTV", "portal": "https://example.org/bund", "art": "Zählstellen (Punkte)",
            "ohne_lizenz": {"herausgegeben": "als Excel-Tabelle, ohne Lizenzangabe",
                            "geprueft": date(2026, 12, 7)}}
    stadt = {"code": "vm_test_stadt", "name": "Teststadt (24-h-Mittel)", "ebene": "kommune",
             "land": "BE", "ags": "11000000", "kennzahl": "24h", "sv_name": "Lkw",
             "portal": "https://example.org/stadt", "art": "Abschnitte (Linien)", **CC}
    modell = {"code": "vm_test_modell", "name": "Modellstadt (Verkehrsmengen 2019)",
              "ebene": "land", "land": "BE", "kennzahl": "DTV", "svp_kennzahl": "DTVw",
              "modell": "Modellwerte aus dem Verkehrsmodell der Modellstadt, dem unter anderem "
                        "Zählungen bis 2019 zugrunde liegen – keine gezählten Werte je Abschnitt.",
              "portal": "https://example.org/modell", "art": "Hauptverkehrsstraßen (Linien)", **CC}
    linie = lambda x0, y0, x1, y1: [np.array([[x0, y0], [x1, y1]])]  # noqa: E731
    return [
        (land, [Abschnitt(linie(13.395, 52.520, 13.415, 52.520), False, 25000, sv=2000,
                          jahr=2021, klasse="B", strasse="B 2", kennung="36470001"),
                Abschnitt(linie(13.395, 52.514, 13.415, 52.514), False, None, jahr=2021,
                          klasse="L", strasse="L 1")]),
        (bund, [Abschnitt([np.array([[13.388, 52.517]])], True, 61000, sv=9000, jahr=2021,
                          klasse="A", strasse="A 100", kennung="36460002")]),
        (stadt, [Abschnitt(linie(13.395, 52.508, 13.415, 52.508), False, 12000, sv=300,
                           jahr=2022, klasse="G", name="Teststraße", zeitraum="2019–2023",
                           hinweis="eine_richtung")]),
        (modell, [Abschnitt(linie(13.395, 52.502, 13.415, 52.502), False, 30000, svp=7.5,
                            jahr=2019, klasse="G", name="Modellallee")]),
    ]


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        pfade = Pfade(pipeline=Path(tmp) / "pipeline", repo=Path(tmp))
        site.schreibe(quellen(), pfade, date(2026, 12, 7))
        ZIEL.mkdir(parents=True, exist_ok=True)
        for name in ("index.json", site.DATEI):
            shutil.copy(pfade.karte / "mengen" / name, ZIEL / name)
            print(f"{ZIEL / name}: {(ZIEL / name).stat().st_size} Bytes")


if __name__ == "__main__":
    main()
