"""Demodulador Mode S (1090 MHz) a 2 MS/s, vetorizado com numpy.

A 2 MS/s cada amostra dura 0,5 µs, o tamanho de um pulso:

- preâmbulo: pulsos em 0; 1,0; 3,5 e 4,5 µs (amostras 0, 2, 7 e 9);
- dados a partir de 8 µs (amostra 16): cada bit ocupa 1 µs (2 amostras), com o
  pulso na 1ª metade para "1" e na 2ª para "0" (PPM).

O processo: magnitude (tabela de 64 K entradas para os pares de bytes I/Q) →
busca de preâmbulos com comparações vetorizadas → leitura dos 112 bits dos
candidatos de uma vez → CRC por multiplicação de matrizes em GF(2). Só as
mensagens que passam no CRC (ou que têm 1 bit corrigível, ou cujo endereço é
conhecido) chegam ao Python "lento".
"""

from __future__ import annotations

import numpy as np

from .modos import DF_LONGOS, ERRO_UNICO_112, sindromes

TAXA = 2_000_000
TAMANHO_MAX = 16 + 2 * 112  # amostras de preâmbulo + mensagem longa
LIMIAR_PADRAO_DB = 6.0
_ACEITAR_ERRO_UNICO = np.array(sorted(ERRO_UNICO_112), dtype=np.int64)


def _tabela_magnitude() -> np.ndarray:
    indice = np.arange(65536, dtype=np.uint32)
    i = (indice & 0xFF).astype(np.float32) - 127.4
    q = (indice >> 8).astype(np.float32) - 127.4
    return (np.sqrt(i * i + q * q) / 128.0).astype(np.float32)


TABELA_MAG = _tabela_magnitude()


def magnitude(iq: np.ndarray) -> np.ndarray:
    """|IQ| normalizado (≈1 = escala cheia) a partir de bytes uint8 intercalados."""
    if len(iq) % 2:
        iq = iq[:-1]
    return TABELA_MAG[np.ascontiguousarray(iq).view(np.uint16)]


class DemoduladorModoS:
    def __init__(self, limiar_db: float = LIMIAR_PADRAO_DB) -> None:
        self.limiar = float(10 ** (limiar_db / 20.0))
        self._cauda = np.zeros(0, dtype=np.float32)
        self.amostras = 0  # amostras já processadas (relógio de 2 MHz)
        self.candidatos = 0
        self.aceitas = 0

    def processar(
        self, iq: np.ndarray, conhecidos: np.ndarray | None = None
    ) -> list[tuple[bytes, float, int]]:
        """Devolve ``(mensagem, nível em dBFS, posição em amostras de 2 MHz)``."""
        mag = magnitude(iq)
        base = self.amostras - len(self._cauda)
        m = np.concatenate((self._cauda, mag)) if len(self._cauda) else mag
        self.amostras += len(mag)
        n = len(m) - TAMANHO_MAX
        if n <= 0:
            self._cauda = m.copy()
            return []
        self._cauda = m[n:].copy()

        p = [m[k : k + n] for k in range(15)]
        cand = (
            (p[0] > p[1])
            & (p[1] < p[2])
            & (p[2] > p[3])
            & (p[3] < p[0])
            & (p[4] < p[0])
            & (p[5] < p[0])
            & (p[6] < p[0])
            & (p[7] > p[8])
            & (p[8] < p[9])
            & (p[9] > p[6])
        )
        idx = np.flatnonzero(cand)
        if len(idx) == 0:
            return []
        alto = (m[idx] + m[idx + 2] + m[idx + 7] + m[idx + 9]) * 0.25
        ruido = float(np.median(m)) + 1e-6
        corte = alto * (2.0 / 3.0)
        bons = alto > ruido * self.limiar
        for k in (4, 5, 11, 12, 13, 14):
            bons &= m[idx + k] < corte
        idx = idx[bons]
        alto = alto[bons]
        self.candidatos += len(idx)
        if len(idx) == 0:
            return []

        pos = idx[:, None] + 16 + 2 * np.arange(112)[None, :]
        bits = (m[pos] > m[pos + 1]).astype(np.uint8)
        df = bits[:, :5] @ np.array([16, 8, 4, 2, 1], dtype=np.uint8)
        longo = np.isin(df, list(DF_LONGOS))
        sind = np.empty(len(idx), dtype=np.int64)
        if longo.any():
            sind[longo] = sindromes(bits[longo])
        if (~longo).any():
            sind[~longo] = sindromes(bits[~longo, :56])
        aceita = np.zeros(len(idx), dtype=bool)
        df17 = (df == 17) | (df == 18)
        aceita |= df17 & ((sind == 0) | np.isin(sind, _ACEITAR_ERRO_UNICO))
        aceita |= (df == 11) & (sind < 0x80)
        if conhecidos is not None and len(conhecidos):
            ap = np.isin(df, (0, 4, 5, 16, 20, 21))
            aceita |= ap & np.isin(sind, conhecidos)

        saida: list[tuple[bytes, float, int]] = []
        fim_ultima = -1
        for k in (int(i) for i in np.flatnonzero(aceita)):
            inicio = int(idx[k])
            if inicio < fim_ultima:
                continue  # mesma mensagem vista de novo, ou sobreposição
            nbits = 112 if longo[k] else 56
            fim_ultima = inicio + 16 + 2 * nbits
            mensagem = np.packbits(bits[k, :nbits]).tobytes()
            nivel = 20.0 * float(np.log10(max(float(alto[k]), 1e-6)))
            saida.append((mensagem, nivel, base + inicio))
        self.aceitas += len(saida)
        return saida
