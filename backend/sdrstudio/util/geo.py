"""Cálculos geográficos simples (esfera de raio médio; erro < 0,5 % — suficiente aqui)."""

from __future__ import annotations

import math

RAIO_TERRA_KM = 6371.0088
KM_POR_MILHA_NAUTICA = 1.852

# Ponto de referência quando a estação não tem localização configurada:
# região de São Paulo (usado só pelo simulador).
REFERENCIA_PADRAO = (-23.5505, -46.6333)


def distancia_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distância pelo círculo máximo (haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * RAIO_TERRA_KM * math.asin(min(1.0, math.sqrt(a)))


def rumo_graus(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Rumo inicial de 1 para 2, em graus a partir do norte verdadeiro (0–360)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360.0) % 360.0


def destino(lat: float, lon: float, rumo: float, distancia: float) -> tuple[float, float]:
    """Ponto a ``distancia`` km de (lat, lon) no ``rumo`` (graus)."""
    d = distancia / RAIO_TERRA_KM
    t = math.radians(rumo)
    p1, l1 = math.radians(lat), math.radians(lon)
    p2 = math.asin(math.sin(p1) * math.cos(d) + math.cos(p1) * math.sin(d) * math.cos(t))
    l2 = l1 + math.atan2(
        math.sin(t) * math.sin(d) * math.cos(p1), math.cos(d) - math.sin(p1) * math.sin(p2)
    )
    return math.degrees(p2), (math.degrees(l2) + 540.0) % 360.0 - 180.0


def coordenadas_validas(lat: float | None, lon: float | None) -> bool:
    return (
        lat is not None
        and lon is not None
        and -90.0 <= lat <= 90.0
        and -180.0 <= lon <= 180.0
        and not (lat == 0.0 and lon == 0.0)
    )
