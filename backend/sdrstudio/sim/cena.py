"""Monta o sinal que o dongle simulado "recebe": emissores + ruído + saturação do ADC."""

from __future__ import annotations

import numpy as np

from ..dsp.filtros import Interpolador, Misturador, complexo_para_bytes
from .emissores import Emissor, cenario_padrao

GANHO_REFERENCIA_DB = 30.0
TAMANHO_TABELA_RUIDO = 1 << 20
MAX_BLOCO = 1 << 17


class _EstadoEmissor:
    def __init__(self, fator: int, taxa: float, deslocamento: float) -> None:
        self.fator = fator
        self.taxa = taxa
        self.deslocamento = deslocamento
        self.interp = Interpolador(fator, taps_por_fase=12)
        self.mist = Misturador(taxa, -deslocamento)  # leva 0 Hz para +deslocamento


class GeradorCena:
    def __init__(
        self, emissores: list[Emissor] | None = None, ruido_dbfs: float = -35.0, semente: int = 1
    ) -> None:
        self.emissores = emissores if emissores is not None else cenario_padrao()
        self.ruido_dbfs = ruido_dbfs
        self._rng = np.random.default_rng(semente)
        tabela = self._rng.standard_normal(2 * (TAMANHO_TABELA_RUIDO + MAX_BLOCO)).astype(
            np.float32
        )
        self._ruido = (tabela * np.float32(np.sqrt(0.5))).view(np.complex64)
        self._estados: dict[int, _EstadoEmissor] = {}

    def gerar(self, centro_hz: float, taxa: float, ganho_db: float | None, n: int) -> np.ndarray:
        """Devolve ``n`` amostras IQ como bytes uint8 intercalados (formato do RTL-SDR)."""
        ganho = 35.0 if ganho_db is None else ganho_db
        escala_ganho = ganho - GANHO_REFERENCIA_DB
        inicio = int(self._rng.integers(0, TAMANHO_TABELA_RUIDO))
        amp_ruido = np.float32(10 ** ((self.ruido_dbfs + escala_ganho) / 20.0))
        x = self._ruido[inicio : inicio + n] * amp_ruido
        # Pequeno nível DC, como em dongles reais.
        x = x + np.complex64(0.002 + 0.0015j)

        meia_banda = taxa / 2.0
        ativos: set[int] = set()
        for e in self.emissores:
            deslocamento = e.frequencia_hz - centro_hz
            if abs(deslocamento) + e.largura_hz / 2.0 > meia_banda * 0.98:
                continue
            chave = id(e)
            ativos.add(chave)
            # Gera cada emissor na menor taxa que ainda comporta o sinal dele e interpola.
            minima = max(250_000.0, e.taxa_minima)
            fator = 1
            while taxa / (fator * 2) >= minima and fator < 16:
                fator *= 2
            taxa_baixa = taxa / fator
            estado = self._estados.get(chave)
            if (
                estado is None
                or estado.fator != fator
                or estado.taxa != taxa
                or estado.deslocamento != deslocamento
            ):
                estado = _EstadoEmissor(fator, taxa, deslocamento)
                self._estados[chave] = estado
            banda_base = e.gerar(n // fator, taxa_baixa)
            amp = np.float32(10 ** ((e.nivel_db + escala_ganho) / 20.0))
            sinal = estado.mist.processar(estado.interp.processar(banda_base))
            x = x + sinal * amp
        for chave in list(self._estados):
            if chave not in ativos:
                del self._estados[chave]
        return complexo_para_bytes(x)
