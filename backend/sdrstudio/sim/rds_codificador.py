"""Gerador de RDS para o simulador: grupos 0A (PS), 2A (RadioText) e 4A (relógio)."""

from __future__ import annotations

import datetime as dt

import numpy as np

from ..dsp.demod.rds_tabelas import codificar_texto, data_para_mjd, montar_bloco
from ..dsp.filtros import FiltroFIR, projetar_passa_baixa

TAXA_BITS = 1187.5


def grupo_0a(pi: int, pty: int, ps: list[int], endereco: int, tp: bool = True) -> list[int]:
    b = (0 << 12) | (0 << 11) | (int(tp) << 10) | (pty << 5) | (1 << 3) | (endereco & 3)
    c = (0xE0 << 8) | 0xCD  # "sem frequências alternativas"
    d = (ps[2 * endereco] << 8) | ps[2 * endereco + 1]
    return [montar_bloco(pi, "A"), montar_bloco(b, "B"), montar_bloco(c, "C"), montar_bloco(d, "D")]


def grupo_2a(
    pi: int, pty: int, rt: list[int], endereco: int, ab: int, tp: bool = True
) -> list[int]:
    b = (2 << 12) | (0 << 11) | (int(tp) << 10) | (pty << 5) | (ab << 4) | (endereco & 0xF)
    i = 4 * endereco
    c = (rt[i] << 8) | rt[i + 1]
    d = (rt[i + 2] << 8) | rt[i + 3]
    return [montar_bloco(pi, "A"), montar_bloco(b, "B"), montar_bloco(c, "C"), montar_bloco(d, "D")]


def grupo_4a(pi: int, pty: int, quando: dt.datetime, tp: bool = True) -> list[int]:
    utc = quando.astimezone(dt.UTC)
    deslocamento = quando.utcoffset() or dt.timedelta(0)
    meias_horas = int(abs(deslocamento.total_seconds()) // 1800)
    sinal = 1 if deslocamento.total_seconds() < 0 else 0
    mjd = data_para_mjd(utc.year, utc.month, utc.day)
    b = (4 << 12) | (int(tp) << 10) | (pty << 5) | ((mjd >> 15) & 0x3)
    c = ((mjd & 0x7FFF) << 1) | (utc.hour >> 4)
    d = ((utc.hour & 0xF) << 12) | (utc.minute << 6) | (sinal << 5) | (meias_horas & 0x1F)
    return [montar_bloco(pi, "A"), montar_bloco(b, "B"), montar_bloco(c, "C"), montar_bloco(d, "D")]


def bits_de_grupo(blocos: list[int]) -> list[int]:
    bits: list[int] = []
    for bloco in blocos:
        bits.extend((bloco >> (25 - i)) & 1 for i in range(26))
    return bits


class FonteBitsRDS:
    """Sequência infinita de bits RDS: PS e RadioText intercalados, relógio a cada minuto."""

    def __init__(self, pi: int, pty: int, ps: str, rt: str, relogio: bool = True) -> None:
        self.pi = pi
        self.pty = pty
        self.ps = codificar_texto(ps, 8)
        texto = rt[:64]
        codigos = codificar_texto(texto, len(texto))
        if len(codigos) < 64:
            codigos.append(0x0D)  # fim do texto
        segmentos = -(-len(codigos) // 4)
        self.rt = codigos + [0x20] * (segmentos * 4 - len(codigos))
        self.segmentos_rt = segmentos
        self.relogio = relogio
        self._fila: list[int] = []
        self._passo = 0
        self._minuto_enviado: int | None = None

    def _proximo_grupo(self) -> list[int]:
        agora = dt.datetime.now().astimezone()
        if self.relogio and self._minuto_enviado != agora.minute:
            self._minuto_enviado = agora.minute
            return grupo_4a(self.pi, self.pty, agora.replace(second=0, microsecond=0))
        k = self._passo
        self._passo += 1
        # Padrão: 4 grupos de PS, depois 4 de RadioText.
        if (k // 4) % 2 == 0:
            return grupo_0a(self.pi, self.pty, self.ps, k % 4)
        seg = (k // 8 * 4 + k % 4) % self.segmentos_rt
        return grupo_2a(self.pi, self.pty, self.rt, seg, ab=0)

    def bits(self, quantidade: int) -> list[int]:
        while len(self._fila) < quantidade:
            self._fila.extend(bits_de_grupo(self._proximo_grupo()))
        saida, self._fila = self._fila[:quantidade], self._fila[quantidade:]
        return saida


class GeradorRDS:
    """Forma de onda RDS em banda base (bifásica, diferencial, filtrada) na taxa pedida."""

    def __init__(self, fonte: FonteBitsRDS) -> None:
        self.fonte = fonte
        self._amostra = 0
        self._base_bit = 0
        self._simbolos = np.zeros(0, dtype=np.float32)
        self._ultimo_codificado = 0
        self._filtro: FiltroFIR | None = None
        self._taxa: float | None = None

    def gerar(self, n: int, taxa: float) -> np.ndarray:
        if self._taxa != taxa:
            self._filtro = FiltroFIR(projetar_passa_baixa(taxa, 2_400.0, 1_500.0, 50.0))
            self._taxa = taxa
        assert self._filtro is not None
        pos = (self._amostra + np.arange(n, dtype=np.float64)) * TAXA_BITS / taxa
        k = np.floor(pos).astype(np.int64)
        meia = (pos - k) >= 0.5
        precisa = int(k[-1]) + 1 - self._base_bit
        faltam = precisa - len(self._simbolos)
        if faltam > 0:
            novos = np.empty(faltam, dtype=np.float32)
            e = self._ultimo_codificado
            for i, bit in enumerate(self.fonte.bits(faltam)):
                e ^= bit  # codificação diferencial
                novos[i] = 1.0 if e else -1.0
            self._ultimo_codificado = e
            self._simbolos = np.concatenate((self._simbolos, novos))
        valores = self._simbolos[k - self._base_bit]
        onda = np.where(meia, -valores, valores).astype(np.float32)
        descarte = int(k[-1]) - self._base_bit
        if descarte > 0:
            self._simbolos = self._simbolos[descarte:]
            self._base_bit += descarte
        self._amostra += n
        return self._filtro.processar(onda)
