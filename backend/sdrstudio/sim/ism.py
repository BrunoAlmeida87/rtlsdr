"""Sensores sem fio simulados na faixa ISM de 433,92 MHz.

Protocolos escolhidos por serem simples e decodificados pelo rtl_433:

- **Nexus-TH** (termômetro/higrômetro, OOK PPM): pulso de ~500 µs seguido de
  intervalo de ~1000 µs (bit 0) ou ~2000 µs (bit 1); intervalo de ~4000 µs
  entre as 12 repetições de 36 bits: ID (8), bateria/teste/canal (4),
  temperatura ×10 com sinal (12), 1111 (4) e umidade (8).
- **TPMS tipo Citroën/Peugeot** (pressão de pneu, FSK 19,2 kbit/s): preâmbulo
  55 55 55 56 e 10 bytes em Manchester; pressão em passos de 1,364 kPa,
  temperatura +50 °C, último byte = XOR dos bytes 1 a 8.

Os valores variam devagar ao longo do tempo para os gráficos terem o que mostrar.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

import numpy as np

from .emissores import Emissor

CENTRO = 433_920_000


def _bits(valor: int, n: int) -> list[int]:
    return [(valor >> (n - 1 - i)) & 1 for i in range(n)]


# ==================================================================== Nexus-TH
def nexus_bits(
    id_: int, canal: int, temperatura_c: float, umidade: int, bateria_ok: bool = True
) -> list[int]:
    temp = int(round(temperatura_c * 10)) & 0xFFF
    flags = (0x8 if bateria_ok else 0) | ((canal - 1) & 0x3)
    return _bits(id_, 8) + _bits(flags, 4) + _bits(temp, 12) + _bits(0xF, 4) + _bits(umidade, 8)


def nexus_envoltoria(bits: list[int], taxa: float, repeticoes: int = 12) -> np.ndarray:
    """Liga/desliga (0/1) em amostras."""
    trechos: list[tuple[bool, float]] = []
    for _ in range(repeticoes):
        for bit in bits:
            trechos += [(True, 500e-6), (False, 2000e-6 if bit else 1000e-6)]
        trechos += [(True, 500e-6), (False, 4000e-6)]
    return _ook(trechos, taxa)


def _ook(trechos: list[tuple[bool, float]], taxa: float) -> np.ndarray:
    total = sum(d for _, d in trechos)
    env = np.zeros(int(math.ceil(total * taxa)) + 2, dtype=np.float32)
    t = 0.0
    for ligado, duracao in trechos:
        if ligado:
            env[int(round(t * taxa)) : int(round((t + duracao) * taxa))] = 1.0
        t += duracao
    # Bordas suaves (~8 µs), como um transmissor de verdade.
    k = max(1, int(8e-6 * taxa))
    return np.convolve(env, np.ones(k, dtype=np.float32) / k, mode="same")


# ==================================================================== TPMS
def tpms_bytes(id_: int, pressao_kpa: float, temperatura_c: float, repeticao: int) -> bytes:
    b = bytearray(10)
    b[0] = 0x00
    b[1:5] = id_.to_bytes(4, "big")
    b[5] = (0x0 << 4) | (repeticao & 0x0F)
    b[6] = max(1, min(255, int(round(pressao_kpa / 1.364))))
    b[7] = max(1, min(255, int(round(temperatura_c + 50))))
    b[8] = 0x35
    x = 0
    for v in b[1:9]:
        x ^= v
    b[9] = x
    return bytes(b)


def tpms_chips(dados: bytes) -> list[int]:
    """Bits no ar: preâmbulo, Manchester (1 → 10, 0 → 01) e fecho."""
    chips = _bits(0x55555556, 32)
    for byte in dados:
        for bit in _bits(byte, 8):
            chips += [1, 0] if bit else [0, 1]
    return chips + _bits(0x7E, 8) + [0, 0, 0, 0]


def fsk(chips: list[int], taxa: float, duracao_chip: float, desvio_hz: float) -> np.ndarray:
    sps = taxa * duracao_chip
    n = int(math.ceil(len(chips) * sps))
    idx = np.minimum((np.arange(n) / sps).astype(np.int64), len(chips) - 1)
    freq = np.where(np.asarray(chips)[idx] > 0, desvio_hz, -desvio_hz)
    fase = np.cumsum(2 * math.pi * freq / taxa)
    return np.exp(1j * fase).astype(np.complex64)


# ==================================================================== emissor
@dataclass
class _Termometro:
    id: int
    canal: int
    desvio: float
    base: float
    umid: int
    periodo: float


@dataclass
class _Agendado:
    instante: float
    tipo: str
    indice: int


class EmissorSensores433(Emissor):
    """Dois termômetros Nexus e os quatro pneus (TPMS) de um carro."""

    def __init__(self, nivel_db: float = -5.0, semente: int = 21) -> None:
        super().__init__("Sensores 433 simulados", CENTRO, nivel_db, largura_hz=120_000.0)
        self._rnd = random.Random(semente)
        self.termometros = [
            _Termometro(0x5A, 1, 30_000.0, 24.0, 62, 30.0),
            _Termometro(0xB3, 2, -40_000.0, 17.0, 80, 35.0),
        ]
        self.pneus = [0x1A2B3C01, 0x1A2B3C02, 0x1A2B3C03, 0x1A2B3C04]
        self._agenda = [_Agendado(self._rnd.uniform(0.5, 4.0), "nexus", i) for i in range(2)]
        self._agenda += [_Agendado(self._rnd.uniform(1.0, 8.0), "tpms", i) for i in range(4)]
        self._relogio = 0.0
        self._pendente = np.zeros(0, dtype=np.complex64)

    def _sinal(self, item: _Agendado, taxa: float) -> np.ndarray:
        t = self._relogio
        if item.tipo == "nexus":
            s = self.termometros[item.indice]
            temp = s.base + 3.0 * math.sin(2 * math.pi * t / 1800.0) + self._rnd.uniform(-0.1, 0.1)
            umid = int(s.umid + 8 * math.sin(2 * math.pi * t / 2400.0))
            env = nexus_envoltoria(nexus_bits(s.id, s.canal, temp, umid), taxa)
            k = np.arange(len(env)) / taxa
            return (env * np.exp(2j * math.pi * s.desvio * k)).astype(np.complex64)
        pressao = 230.0 + 4 * item.indice + 3.0 * math.sin(2 * math.pi * t / 900.0)
        temperatura = 28.0 + 2 * item.indice + 4.0 * math.sin(2 * math.pi * t / 1200.0)
        partes = []
        silencio = np.zeros(int(0.012 * taxa), dtype=np.complex64)
        for repeticao in range(3):
            dados = tpms_bytes(self.pneus[item.indice], pressao, temperatura, repeticao)
            partes += [fsk(tpms_chips(dados), taxa, 52e-6, 35_000.0), silencio]
        sinal = np.concatenate(partes)
        k = np.arange(len(sinal)) / taxa
        return (sinal * np.exp(2j * math.pi * 5_000.0 * k)).astype(np.complex64)

    def gerar(self, n: int, taxa: float) -> np.ndarray:
        saida = np.zeros(n, dtype=np.complex64)
        if len(self._pendente):
            k = min(n, len(self._pendente))
            saida[:k] += self._pendente[:k]
            self._pendente = self._pendente[k:]
        inicio, fim = self._relogio, self._relogio + n / taxa
        for item in self._agenda:
            if item.instante >= fim:
                continue
            k0 = max(0, int((item.instante - inicio) * taxa))
            sinal = self._sinal(item, taxa)
            if item.tipo == "nexus":
                periodo = self.termometros[item.indice].periodo * self._rnd.uniform(0.95, 1.05)
            else:
                periodo = 60.0 * self._rnd.uniform(0.9, 1.1)
            item.instante = max(item.instante + periodo, fim)
            cabe = min(len(sinal), n - k0)
            saida[k0 : k0 + cabe] += sinal[:cabe]
            resto = sinal[cabe:]
            if len(resto):
                if len(self._pendente) < len(resto):
                    self._pendente = np.concatenate(
                        (self._pendente, np.zeros(len(resto) - len(self._pendente), np.complex64))
                    )
                self._pendente[: len(resto)] += resto
        self._relogio = fim
        return saida
