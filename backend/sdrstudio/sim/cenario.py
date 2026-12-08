"""Cenário completo do simulador: estações das faixas de teste + ADS-B, AIS e sensores 433."""

from __future__ import annotations

from collections.abc import Callable

from ..util import geo
from .adsb import EmissorADSB
from .ais import EmissorAIS
from .emissores import Emissor, cenario_padrao
from .ism import EmissorSensores433

Referencia = Callable[[], tuple[float, float] | None]


def cenario_completo(referencia: Referencia | None = None) -> list[Emissor]:
    """``referencia`` devolve a localização da estação (ou None, se não configurada)."""
    ref: Referencia = referencia or (lambda: None)
    return [
        *cenario_padrao(),
        EmissorADSB(lambda: ref() or geo.REFERENCIA_PADRAO),
        EmissorAIS(ref),
        EmissorSensores433(),
    ]
