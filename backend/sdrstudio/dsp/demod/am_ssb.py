"""Demodulação AM (envelope), SSB (USB/LSB) e CW.

Cada demodulador tem duas etapas: ``filtrar`` (seleciona o canal; o resultado
serve também para medir o nível do sinal) e ``demodular``.
"""

from __future__ import annotations

import numpy as np

from ..filtros import (
    BloqueioDC,
    FiltroFIR,
    Misturador,
    projetar_passa_baixa,
    projetar_passa_faixa_complexo,
)


class DemodAM:
    def __init__(self, taxa: float, largura_hz: float) -> None:
        self.taxa = taxa
        self._dc = BloqueioDC(taxa, 40.0)
        self.definir_largura(largura_hz)

    def definir_largura(self, largura_hz: float) -> None:
        h = projetar_passa_baixa(self.taxa, largura_hz / 2.0, max(largura_hz * 0.15, 800.0), 60.0)
        self._filtro = FiltroFIR(h)

    def filtrar(self, iq: np.ndarray) -> np.ndarray:
        return self._filtro.processar(iq)

    def demodular(self, filtrado: np.ndarray) -> np.ndarray:
        envelope = np.abs(filtrado).astype(np.float32)
        return self._dc.processar(envelope)


class DemodSSB:
    """USB: passa de +150 Hz a +(150+largura); LSB: o espelho em frequências negativas."""

    def __init__(
        self, taxa: float, lado: str, largura_hz: float, corte_baixo_hz: float = 150.0
    ) -> None:
        self.taxa = taxa
        self.lado = lado
        self.corte_baixo = corte_baixo_hz
        self.definir_largura(largura_hz)

    def definir_largura(self, largura_hz: float) -> None:
        alto = self.corte_baixo + largura_hz
        centro = (self.corte_baixo + alto) / 2.0
        if self.lado == "LSB":
            centro = -centro
        h = projetar_passa_faixa_complexo(self.taxa, centro, largura_hz, 300.0, 60.0)
        self._filtro = FiltroFIR(h)

    def filtrar(self, iq: np.ndarray) -> np.ndarray:
        return self._filtro.processar(iq)

    def demodular(self, filtrado: np.ndarray) -> np.ndarray:
        return (filtrado.real * np.float32(1.41)).astype(np.float32)


class DemodCW:
    """Desloca o sinal para o tom do BFO (ex.: 700 Hz) e filtra estreito em volta dele."""

    def __init__(self, taxa: float, largura_hz: float, tom_hz: float = 700.0) -> None:
        self.taxa = taxa
        self.tom = float(tom_hz)
        self._largura = float(largura_hz)
        self._bfo = Misturador(taxa, -self.tom)
        self._montar()

    def _montar(self) -> None:
        h = projetar_passa_faixa_complexo(
            self.taxa, self.tom, self._largura, max(self._largura * 0.5, 100.0), 60.0
        )
        self._filtro = FiltroFIR(h)

    def definir_largura(self, largura_hz: float) -> None:
        self._largura = float(largura_hz)
        self._montar()

    def definir_tom(self, tom_hz: float) -> None:
        self.tom = float(tom_hz)
        self._bfo.definir(-self.tom)
        self._montar()

    def filtrar(self, iq: np.ndarray) -> np.ndarray:
        return self._filtro.processar(self._bfo.processar(iq))

    def demodular(self, filtrado: np.ndarray) -> np.ndarray:
        return (filtrado.real * np.float32(1.41)).astype(np.float32)
