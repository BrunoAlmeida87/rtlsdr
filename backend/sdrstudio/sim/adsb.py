"""Aviões simulados transmitindo Mode S / ADS-B em 1090 MHz.

Os indicativos e endereços são fictícios (prefixos SIM/TST/SDR e endereços da
faixa brasileira E4xxxx). Cada avião voa em linha reta a partir de um ponto
aleatório perto da referência e é substituído ao sair de alcance.

Mensagens por avião (aproximadamente as taxas reais):
posição DF17 2/s (par e ímpar alternados), velocidade 2/s, identificação a cada
5 s, DF11 1/s, DF4 (altitude) 1/s, DF5 (squawk) 0,5/s; estado (TC 28) para o
avião em emergência.

O sinal: pulsos de 0,5 µs em PPM, integrados exatamente sobre cada amostra
(serve para qualquer taxa), com fase aleatória por mensagem e um pequeno desvio
de frequência por avião, como transponders de verdade.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from ..abas.avioes.modos import CARACTERES, crc, nl
from ..util import geo
from .emissores import Emissor

FREQUENCIA = 1_090_000_000
DURACAO_BIT_US = 1.0
ALCANCE_KM = 320.0


# ==================================================================== codificação
def _id13(squawk: str) -> int:
    a, b, c, d = (int(ch) for ch in squawk)
    ordem = (
        c & 1,
        a & 1,
        (c >> 1) & 1,
        (a >> 1) & 1,
        (c >> 2) & 1,
        (a >> 2) & 1,
        0,
        b & 1,
        d & 1,
        (b >> 1) & 1,
        (d >> 1) & 1,
        (b >> 2) & 1,
        (d >> 2) & 1,
    )
    v = 0
    for bit in ordem:
        v = (v << 1) | bit
    return v


def _ac13(altitude_ft: float) -> int:
    n = max(0, int(round((altitude_ft + 1000) / 25)))
    return ((n >> 5) << 7) | (((n >> 4) & 1) << 5) | (1 << 4) | (n & 0xF)


def _ac12(altitude_ft: float) -> int:
    n = max(0, int(round((altitude_ft + 1000) / 25)))
    return ((n >> 4) << 5) | (1 << 4) | (n & 0xF)


def _cpr(lat: float, lon: float, impar: bool) -> tuple[int, int]:
    i = 1 if impar else 0
    dlat = 360.0 / (60 - i)
    yz = math.floor((1 << 17) * ((lat % dlat) / dlat) + 0.5)
    rlat = dlat * (yz / (1 << 17) + math.floor(lat / dlat))
    n = max(nl(rlat) - i, 1)
    dlon = 360.0 / n
    xz = math.floor((1 << 17) * ((lon % dlon) / dlon) + 0.5)
    return yz & 0x1FFFF, xz & 0x1FFFF


def _com_paridade(corpo: int, nbits_corpo: int, sobrepor: int = 0) -> bytes:
    parid = crc(corpo, nbits_corpo) ^ sobrepor
    return ((corpo << 24) | parid).to_bytes((nbits_corpo + 24) // 8, "big")


def df17(icao: int, me: int, ca: int = 5) -> bytes:
    return _com_paridade((((17 << 3) | ca) << 80) | (icao << 56) | me, 88)


def me_identificacao(indicativo: str, categoria: int = 3) -> int:
    texto = (indicativo.upper() + " " * 8)[:8]
    v = (4 << 3) | categoria
    for ch in texto:
        v = (v << 6) | max(CARACTERES.find(ch), 32 if ch == " " else 0)
    return v


def me_posicao(lat: float, lon: float, altitude_ft: float, impar: bool) -> int:
    yz, xz = _cpr(lat, lon, impar)
    tc = 11
    return (tc << 51) | (_ac12(altitude_ft) << 36) | ((1 if impar else 0) << 34) | (yz << 17) | xz


def me_velocidade(velocidade_kt: float, rumo: float, razao_fpm: float) -> int:
    vx = velocidade_kt * math.sin(math.radians(rumo))
    vy = velocidade_kt * math.cos(math.radians(rumo))
    dew, vew = (1 if vx < 0 else 0), min(1023, int(round(abs(vx))) + 1)
    dns, vns = (1 if vy < 0 else 0), min(1023, int(round(abs(vy))) + 1)
    svr, vr = (1 if razao_fpm < 0 else 0), min(511, int(round(abs(razao_fpm) / 64)) + 1)
    v = (19 << 3) | 1  # TC 19, subtipo 1 (velocidade em relação ao solo)
    v = (v << 2) | 0  # IC, IFR
    v = (v << 3) | 0  # NUCv
    v = (v << 11) | (dew << 10) | vew
    v = (v << 11) | (dns << 10) | vns
    v = (v << 1) | 1  # fonte da razão: barométrica
    v = (v << 10) | (svr << 9) | vr
    v = (v << 10) | 0  # reservado + diferença GNSS/baro
    return v


def me_estado(squawk: str, emergencia: int) -> int:
    return (28 << 51) | (1 << 48) | (emergencia << 45) | (_id13(squawk) << 32)


def df11(icao: int) -> bytes:
    return _com_paridade((((11 << 3) | 5) << 24) | icao, 32)


def df4(icao: int, altitude_ft: float) -> bytes:
    return _com_paridade((4 << 27) | _ac13(altitude_ft), 32, sobrepor=icao)


def df5(icao: int, squawk: str) -> bytes:
    return _com_paridade((5 << 27) | _id13(squawk), 32, sobrepor=icao)


def pulsos(mensagem: bytes) -> np.ndarray:
    """Início (µs) de cada pulso de 0,5 µs: preâmbulo + PPM dos bits."""
    inicios = [0.0, 1.0, 3.5, 4.5]
    for k in range(len(mensagem) * 8):
        bit = (mensagem[k // 8] >> (7 - k % 8)) & 1
        inicios.append(8.0 + k * DURACAO_BIT_US + (0.0 if bit else 0.5))
    return np.array(inicios)


def renderizar(mensagem: bytes, taxa: float, deslocamento_amostras: float) -> np.ndarray:
    """Envoltória (0..1) da mensagem em amostras, começando em ``deslocamento`` (0 ≤ d < 1)."""
    ini = pulsos(mensagem)
    duracao_us = 8.0 + len(mensagem) * 8 + 1.0
    n = int(math.ceil(duracao_us * taxa / 1e6 + deslocamento_amostras)) + 1
    t0 = (np.arange(n) - deslocamento_amostras) * (1e6 / taxa)  # µs
    t1 = t0 + 1e6 / taxa
    sobre = np.clip(
        np.minimum(t1[:, None], ini[None, :] + 0.5) - np.maximum(t0[:, None], ini[None, :]),
        0.0,
        None,
    )
    return (sobre.sum(axis=1) * (taxa / 1e6)).astype(np.float32)


# ==================================================================== frota
@dataclass
class AviaoSimulado:
    icao: int
    indicativo: str
    squawk: str
    lat: float
    lon: float
    altitude_ft: float
    velocidade_kt: float
    rumo: float
    razao_fpm: float
    desvio_hz: float
    emergencia: int = 0
    impar: bool = False

    def avancar(self, dt: float) -> None:
        distancia = self.velocidade_kt * 1.852 * dt / 3600.0
        self.lat, self.lon = geo.destino(self.lat, self.lon, self.rumo, distancia)
        self.altitude_ft = max(500.0, min(43_000.0, self.altitude_ft + self.razao_fpm * dt / 60))
        if self.altitude_ft in (500.0, 43_000.0):
            self.razao_fpm = 0.0


PREFIXOS = ("SIM", "TST", "SDR")


class EmissorADSB(Emissor):
    """Todos os aviões simulados num emissor só (1090 MHz, banda de ~2 MHz)."""

    def __init__(
        self,
        referencia: Callable[[], tuple[float, float]] | None = None,
        quantidade: int = 14,
        nivel_db: float = -4.0,
        semente: int = 7,
    ) -> None:
        super().__init__("ADS-B simulado", FREQUENCIA, nivel_db, largura_hz=1_000_000.0)
        self.taxa_minima = 2_000_000.0
        self._referencia = referencia or (lambda: geo.REFERENCIA_PADRAO)
        self._rnd = random.Random(semente)
        self._quantidade = quantidade
        self.avioes: list[AviaoSimulado] = []
        self._agenda: list[tuple[float, int, int]] = []  # (instante, índice do avião, tipo)
        self._relogio = 0.0
        self._pendente = np.zeros(0, dtype=np.complex64)
        self._ref_atual: tuple[float, float] | None = None

    # ---------------------------------------------------------------- frota
    def _novo_aviao(self, indice: int, perto: bool) -> AviaoSimulado:
        rnd = self._rnd
        lat0, lon0 = self._ref_atual or geo.REFERENCIA_PADRAO
        distancia = rnd.uniform(5, 120) if perto else rnd.uniform(150, 280)
        lat, lon = geo.destino(lat0, lon0, rnd.uniform(0, 360), distancia)
        # Voa mais ou menos atravessando a região da estação.
        rumo = (geo.rumo_graus(lat, lon, lat0, lon0) + rnd.uniform(-50, 50)) % 360
        emergencia = indice == 3
        return AviaoSimulado(
            icao=0xE40000 + rnd.randrange(0x3FFFF),
            indicativo=f"{rnd.choice(PREFIXOS)}{rnd.randrange(100, 9999)}",
            squawk="7700"
            if emergencia
            else f"{rnd.randrange(8)}{rnd.randrange(8)}{rnd.randrange(8)}{rnd.randrange(8)}",
            lat=lat,
            lon=lon,
            altitude_ft=rnd.choice((3000, 8000, 15000, 24000, 33000, 36000, 39000)),
            velocidade_kt=rnd.uniform(220, 480),
            rumo=rumo,
            razao_fpm=rnd.choice((0, 0, 0, 1200, -900)),
            desvio_hz=rnd.uniform(-60_000, 60_000),
            emergencia=1 if emergencia else 0,
        )

    def _preparar(self) -> None:
        ref = self._referencia()
        if ref != self._ref_atual:
            self._ref_atual = ref
            self.avioes = [self._novo_aviao(i, perto=True) for i in range(self._quantidade)]
            self._agenda = []
            for i in range(len(self.avioes)):
                self._agendar_todos(i, self._relogio)

    def _agendar_todos(self, i: int, agora: float) -> None:
        # tipos: 0 posição, 1 velocidade, 2 identificação, 3 DF11, 4 DF4, 5 DF5, 6 estado
        periodos = {0: 0.5, 1: 0.5, 2: 5.0, 3: 1.0, 4: 1.0, 5: 2.0}
        if self.avioes[i].emergencia:
            periodos[6] = 1.0
        for tipo, periodo in periodos.items():
            self._agenda.append((agora + self._rnd.uniform(0, periodo), i, tipo))

    def _mensagem(self, aviao: AviaoSimulado, tipo: int) -> bytes:
        if tipo == 0:
            aviao.impar = not aviao.impar
            return df17(
                aviao.icao, me_posicao(aviao.lat, aviao.lon, aviao.altitude_ft, aviao.impar)
            )
        if tipo == 1:
            return df17(aviao.icao, me_velocidade(aviao.velocidade_kt, aviao.rumo, aviao.razao_fpm))
        if tipo == 2:
            return df17(aviao.icao, me_identificacao(aviao.indicativo))
        if tipo == 3:
            return df11(aviao.icao)
        if tipo == 4:
            return df4(aviao.icao, aviao.altitude_ft)
        if tipo == 5:
            return df5(aviao.icao, aviao.squawk)
        return df17(aviao.icao, me_estado(aviao.squawk, aviao.emergencia))

    def _periodo(self, tipo: int) -> float:
        return {0: 0.5, 1: 0.5, 2: 5.0, 3: 1.0, 4: 1.0, 5: 2.0, 6: 1.0}[tipo]

    def _amplitude(self, aviao: AviaoSimulado) -> float:
        lat0, lon0 = self._ref_atual or geo.REFERENCIA_PADRAO
        d = max(geo.distancia_km(lat0, lon0, aviao.lat, aviao.lon), 10.0)
        # 0 dB a 10 km, caindo com 1/d² (−20 dB por década).
        return float(10 ** (-20.0 * math.log10(d / 10.0) / 20.0))

    # ---------------------------------------------------------------- sinal
    def gerar(self, n: int, taxa: float) -> np.ndarray:
        self._preparar()
        saida = np.zeros(n, dtype=np.complex64)
        if len(self._pendente):
            k = min(n, len(self._pendente))
            saida[:k] += self._pendente[:k]
            self._pendente = self._pendente[k:]
        inicio = self._relogio
        fim = inicio + n / taxa
        extra = np.zeros(0, dtype=np.complex64)
        restantes = []
        for item in sorted(self._agenda):
            instante, i, tipo = item
            if instante >= fim:
                restantes.append(item)
                continue
            aviao = self.avioes[i]
            restantes.append(
                (instante + self._periodo(tipo) * self._rnd.uniform(0.9, 1.1), i, tipo)
            )
            amplitude = self._amplitude(aviao)
            if amplitude < 0.02:  # fora de alcance
                continue
            posicao = (instante - inicio) * taxa
            k0 = int(math.floor(posicao))
            env = renderizar(self._mensagem(aviao, tipo), taxa, posicao - k0)
            t = np.arange(len(env)) / taxa
            fase = self._rnd.uniform(0, 2 * math.pi)
            sinal = (
                env * amplitude * np.exp(1j * (2 * math.pi * aviao.desvio_hz * t + fase))
            ).astype(np.complex64)
            fim_k = k0 + len(sinal)
            if fim_k <= n:
                saida[k0:fim_k] += sinal
            else:
                cabe = n - k0
                saida[k0:] += sinal[:cabe]
                resto = sinal[cabe:]
                if len(resto) > len(extra):
                    extra = np.concatenate((extra, np.zeros(len(resto) - len(extra), np.complex64)))
                extra[: len(resto)] += resto
        self._agenda = restantes
        if len(extra):
            if len(self._pendente) < len(extra):
                self._pendente = np.concatenate(
                    (self._pendente, np.zeros(len(extra) - len(self._pendente), np.complex64))
                )
            self._pendente[: len(extra)] += extra
        dt = n / taxa
        self._relogio = fim
        lat0, lon0 = self._ref_atual or geo.REFERENCIA_PADRAO
        for i, aviao in enumerate(self.avioes):
            aviao.avancar(dt)
            if geo.distancia_km(lat0, lon0, aviao.lat, aviao.lon) > ALCANCE_KM:
                self.avioes[i] = self._novo_aviao(i, perto=False)
        return saida
