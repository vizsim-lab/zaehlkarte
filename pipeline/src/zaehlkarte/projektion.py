"""Koordinaten ohne Geo-Bibliothek: Transversale Mercator (UTM, Gauß-Krüger) hin und zurück und der
Übergang vom Datum DHDN (Bessel) nach ETRS89.

Wozu: Die Gemeindegrenzen (VG250, `zaehlkarte.gemeinden`) liegen in UTM; die Verkehrsmengen
(`zaehlkarte.mengen`) kommen als Shapefile oder GML in UTM (EPSG:25832, 25833) oder – Köln – in
Gauß-Krüger auf dem Bessel-Ellipsoid (EPSG:31466 bis 31469). Die Karte braucht Länge und Breite.

- **Transversale Mercator:** Krüger-Reihe bis n³ nach Karney (2011), „Transverse Mercator with an
  accuracy of a few nanometers“ – hin (`Projektion.__call__`) und zurück (`Projektion.zurueck`).
  Bis n³ ist sie in Deutschland auf unter einen Millimeter genau, auch mit erweitertem Ostwert
  (ganz Deutschland in Zone 32, wie bei der BASt).
- **Datum:** ETRS89 gilt hier als WGS84 (Unterschied unter einem Meter). Gauß-Krüger rechnet
  `Projektion.zurueck` erst auf dem Bessel-Ellipsoid zurück und verschiebt dann mit den sieben
  Parametern aus `TOWGS84` der .prj (Helmert, Drehungen wie bei PROJ `+towgs84`: Position Vector,
  EPSG-Methode 9606) – genau so rechnet GDAL, wenn die .prj sie nennt. Ohne `TOWGS84` gelten die
  bundesweiten Parameter `DHDN_ETRS89` (EPSG:1777, rund 3 Meter genau – für die Karte genug).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np

GRS80 = (6378137.0, 1 / 298.257222101)
BESSEL = (6377397.155, 1 / 299.1528128)
# DHDN -> WGS 84 bundesweit („DHDN to WGS 84 (2)“, EPSG:1777, Position Vector, rund 3 m genau):
# dx, dy, dz in m, rx, ry, rz in Bogensekunden, Maßstab in ppm – so rechnet PROJ diese Operation
DHDN_ETRS89 = (598.1, 73.7, 418.2, 0.202, 0.045, -2.455, 6.7)


@dataclass(frozen=True)
class Projektion:
    """Transversale Mercator (UTM und ähnliche) auf einem Ellipsoid – Parameter aus der .prj.
    `helmert`: Verschiebung vom Datum des Ellipsoids nach ETRS89 (sieben Parameter wie `TOWGS84`),
    None bei ETRS89 selbst."""

    meridian: float  # Mittelmeridian in Grad
    faktor: float  # Maßstab am Mittelmeridian
    rechts: float  # False Easting (UTM: 500000, mit Zonenkennziffer 32500000)
    hoch: float  # False Northing
    a: float  # große Halbachse
    f: float  # Abplattung
    helmert: tuple[float, ...] | None = field(default=None)

    def __call__(self, lon: float, lat: float) -> tuple[float, float]:
        """Länge/Breite -> Rechts-/Hochwert (Krüger-Reihe bis n³, nach Karney 2011)."""
        n = self.f / (2 - self.f)
        a_ = self.a / (1 + n) * (1 + n * n / 4 + n ** 4 / 64)
        alpha = (n / 2 - 2 * n * n / 3 + 5 * n ** 3 / 16, 13 * n * n / 48 - 3 * n ** 3 / 5,
                 61 * n ** 3 / 240)
        e = 2 * math.sqrt(n) / (1 + n)
        phi, lam = math.radians(lat), math.radians(lon - self.meridian)
        t = math.sinh(math.atanh(math.sin(phi)) - e * math.atanh(e * math.sin(phi)))
        xi, eta = math.atan2(t, math.cos(lam)), math.atanh(math.sin(lam) / math.sqrt(1 + t * t))
        x = eta + sum(al * math.cos(2 * j * xi) * math.sinh(2 * j * eta)
                      for j, al in enumerate(alpha, start=1))
        y = xi + sum(al * math.sin(2 * j * xi) * math.cosh(2 * j * eta)
                     for j, al in enumerate(alpha, start=1))
        return self.rechts + self.faktor * a_ * x, self.hoch + self.faktor * a_ * y

    def zurueck(self, x, y) -> tuple[np.ndarray, np.ndarray]:
        """Rechts-/Hochwert -> Länge/Breite in ETRS89 (Arrays oder Zahlen; Krüger-Reihe bis n³ und
        die Reihe der konformen Breite, nach Karney 2011; bei anderem Datum dazu `helmert`)."""
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        n = self.f / (2 - self.f)
        a_ = self.a / (1 + n) * (1 + n * n / 4 + n ** 4 / 64)
        beta = (n / 2 - 2 * n * n / 3 + 37 * n ** 3 / 96, n * n / 48 + n ** 3 / 15,
                17 * n ** 3 / 480)
        delta = (2 * n - 2 * n * n / 3 - 2 * n ** 3, 7 * n * n / 3 - 8 * n ** 3 / 5,
                 56 * n ** 3 / 15)
        xi = (y - self.hoch) / (self.faktor * a_)
        eta = (x - self.rechts) / (self.faktor * a_)
        xi_, eta_ = xi.copy(), eta.copy()
        for j, b in enumerate(beta, start=1):
            xi_ -= b * np.sin(2 * j * xi) * np.cosh(2 * j * eta)
            eta_ -= b * np.cos(2 * j * xi) * np.sinh(2 * j * eta)
        chi = np.arcsin(np.sin(xi_) / np.cosh(eta_))
        phi = chi + sum(d * np.sin(2 * j * chi) for j, d in enumerate(delta, start=1))
        lam = np.radians(self.meridian) + np.arctan2(np.sinh(eta_), np.cos(xi_))
        if self.helmert is None:
            return np.degrees(lam), np.degrees(phi)
        return _nach_etrs89(phi, lam, (self.a, self.f), self.helmert)


def _nach_etrs89(phi, lam, ellipsoid, p) -> tuple[np.ndarray, np.ndarray]:
    """Breite/Länge (Bogenmaß) auf `ellipsoid` -> Länge/Breite in Grad auf GRS 80, über
    geozentrische Koordinaten und eine Helmert-Transformation (Position Vector, wie PROJ
    `+towgs84`; Höhe 0)."""
    a, f = ellipsoid
    e2 = f * (2 - f)
    nu = a / np.sqrt(1 - e2 * np.sin(phi) ** 2)
    x0 = nu * np.cos(phi) * np.cos(lam)
    y0 = nu * np.cos(phi) * np.sin(lam)
    z0 = nu * (1 - e2) * np.sin(phi)
    dx, dy, dz, rx, ry, rz, s = p
    rx, ry, rz = (math.radians(r / 3600) for r in (rx, ry, rz))
    m = 1 + s * 1e-6
    x1 = dx + m * (x0 - rz * y0 + ry * z0)
    y1 = dy + m * (rz * x0 + y0 - rx * z0)
    z1 = dz + m * (-ry * x0 + rx * y0 + z0)
    a2, f2 = GRS80
    e22 = f2 * (2 - f2)
    b2 = a2 * (1 - f2)
    ep2 = (a2 * a2 - b2 * b2) / (b2 * b2)
    p_ = np.hypot(x1, y1)
    th = np.arctan2(z1 * a2, p_ * b2)  # Bowring – in Bodennähe auf Bruchteile eines Millimeters
    breite = np.arctan2(z1 + ep2 * b2 * np.sin(th) ** 3, p_ - e22 * a2 * np.cos(th) ** 3)
    return np.degrees(np.arctan2(y1, x1)), np.degrees(breite)


def _zahl(wkt: str, name: str) -> float:
    m = re.search(rf'PARAMETER\["{name}",\s*([-+0-9.eE]+)\]', wkt, re.IGNORECASE)
    if not m:
        raise ValueError(f".prj ohne Parameter {name}")
    return float(m[1])


def aus_prj(prj: str, *, nur_etrs89: bool = False) -> Projektion | None:
    """Projektion aus dem WKT einer .prj; None bei geografischen Koordinaten (Länge/Breite).
    Nur Transversale Mercator, auf GRS 80 (ETRS89) oder – außer mit `nur_etrs89` – auf Bessel
    (DHDN, Gauß-Krüger; Verschiebung aus `TOWGS84`, sonst `DHDN_ETRS89`). Sonst ValueError."""
    if "PROJCS" not in prj:
        return None
    if not re.search(r'PROJECTION\["(Transverse_Mercator|Gauss_Kruger)"\]', prj, re.IGNORECASE):
        raise ValueError(f"Projektion nicht unterstützt: {prj[:120]}")
    m = re.search(r'SPHEROID\["[^"]*",\s*([0-9.]+),\s*([0-9.]+)', prj)
    if not m:
        raise ValueError(f".prj ohne Ellipsoid: {prj[:120]}")
    a, kehr = float(m[1]), float(m[2])
    if abs(_zahl(prj, "Latitude_Of_Origin")) > 1e-9:
        raise ValueError(".prj: Breite des Ursprungs ungleich 0")
    if abs(a - GRS80[0]) <= 0.5 and abs(kehr - 1 / GRS80[1]) <= 1e-3:
        helmert = None
    elif abs(a - BESSEL[0]) <= 0.5 and abs(kehr - 1 / BESSEL[1]) <= 1e-3 and not nur_etrs89:
        t = re.search(r"TOWGS84\[([^\]]+)\]", prj)
        helmert = tuple(float(v) for v in t[1].split(",")) if t else DHDN_ETRS89
        if len(helmert) == 3:
            helmert = (*helmert, 0.0, 0.0, 0.0, 0.0)
        if len(helmert) != 7:
            raise ValueError(f".prj: TOWGS84 mit {len(helmert)} Werten")
    else:
        erwartet = "GRS 80 (Datum ETRS89)" if nur_etrs89 else "GRS 80 oder Bessel"
        raise ValueError(f"Ellipsoid nicht unterstützt ({erwartet} erwartet): {prj[:120]}")
    return Projektion(_zahl(prj, "Central_Meridian"), _zahl(prj, "Scale_Factor"),
                      _zahl(prj, "False_Easting"), _zahl(prj, "False_Northing"), a, 1 / kehr,
                      helmert)


def aus_epsg(code: int | str) -> Projektion | None:
    """Projektion zu einem EPSG-Code der deutschen Dienste: 4326/4258 (Länge/Breite: None),
    25831–25833 (UTM auf ETRS89), 31466–31469 (Gauß-Krüger auf DHDN, bundesweite Verschiebung)."""
    c = int(str(code).rsplit(":", 1)[-1])
    if c in (4326, 4258):
        return None
    if 25831 <= c <= 25833:
        zone = c - 25800
        return Projektion(6 * zone - 183, 0.9996, 500000.0, 0.0, *GRS80)
    if 31466 <= c <= 31469:
        streifen = c - 31464
        return Projektion(3 * streifen, 1.0, streifen * 1_000_000 + 500000.0, 0.0, *BESSEL,
                          DHDN_ETRS89)
    raise ValueError(f"EPSG:{c} nicht unterstützt")
