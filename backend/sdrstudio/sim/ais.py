"""Navios simulados transmitindo AIS (161,975 e 162,025 MHz).

Camada física (ITU-R M.1371): GMSK 9600 bit/s, BT 0,4, índice 0,5 (desvio de
±2400 Hz), codificação NRZI; quadro HDLC com sequência de treino, flags 0x7E,
bytes enviados do bit menos significativo para o mais, CRC-16 (FCS do HDLC) e
inserção de bit 0 após cinco 1 seguidos.

Mensagens: 1 (posição, classe A), 5 (dados estáticos e viagem), 18 e 24 A/B
(classe B) e 4 (estação costeira). Nomes, MMSI e indicativos são fictícios.
"""

from __future__ import annotations

import math
import random
import time
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from ..util import geo
from .emissores import Emissor

CANAL_A = 161_975_000
CANAL_B = 162_025_000
CENTRO = 162_000_000
TAXA_BITS = 9600
DESVIO_HZ = 2400.0
BT = 0.4

# Referência para os navios quando a estação não tem localização: Porto de Santos.
REFERENCIA_NAVIOS = (-24.02, -46.30)


# ==================================================================== codificação
class Bits:
    """Monta a mensagem campo a campo (bit mais significativo primeiro)."""

    def __init__(self) -> None:
        self.bits: list[int] = []

    def u(self, valor: int, n: int) -> Bits:
        valor &= (1 << n) - 1
        self.bits += [(valor >> (n - 1 - i)) & 1 for i in range(n)]
        return self

    def s(self, valor: int, n: int) -> Bits:
        return self.u(valor & ((1 << n) - 1), n)

    def texto(self, texto: str, caracteres: int) -> Bits:
        texto = (texto.upper() + "@" * caracteres)[:caracteres]
        for ch in texto:
            o = ord(ch)
            self.u(o - 64 if 64 <= o < 96 else (o if 32 <= o < 64 else 0), 6)
        return self


def _lon(lon: float) -> int:
    return int(round(lon * 600_000))


def _lat(lat: float) -> int:
    return int(round(lat * 600_000))


def msg1(
    mmsi: int, status: int, sog: float, lon: float, lat: float, cog: float, proa: int, segundo: int
) -> list[int]:
    b = Bits().u(1, 6).u(0, 2).u(mmsi, 30).u(status, 4).s(-128, 8)
    b.u(int(round(sog * 10)), 10).u(1, 1).s(_lon(lon), 28).s(_lat(lat), 27)
    b.u(int(round(cog * 10)) % 3600, 12).u(proa, 9).u(segundo, 6).u(0, 2).u(0, 3).u(0, 1)
    return b.u(0, 19).bits


def msg5(
    mmsi: int,
    imo: int,
    indicativo: str,
    nome: str,
    tipo: int,
    dimensoes: tuple[int, int, int, int],
    eta: tuple[int, int, int, int],
    calado_m: float,
    destino: str,
) -> list[int]:
    proa, popa, bombordo, boreste = dimensoes
    mes, dia, hora, minuto = eta
    b = Bits().u(5, 6).u(0, 2).u(mmsi, 30).u(0, 2).u(imo, 30).texto(indicativo, 7)
    b.texto(nome, 20).u(tipo, 8).u(proa, 9).u(popa, 9).u(bombordo, 6).u(boreste, 6).u(1, 4)
    b.u(mes, 4).u(dia, 5).u(hora, 5).u(minuto, 6).u(int(round(calado_m * 10)), 8)
    return b.texto(destino, 20).u(0, 1).u(0, 1).bits


def msg18(
    mmsi: int, sog: float, lon: float, lat: float, cog: float, proa: int, segundo: int
) -> list[int]:
    b = Bits().u(18, 6).u(0, 2).u(mmsi, 30).u(0, 8).u(int(round(sog * 10)), 10).u(0, 1)
    b.s(_lon(lon), 28).s(_lat(lat), 27).u(int(round(cog * 10)) % 3600, 12).u(proa, 9)
    b.u(segundo, 6).u(0, 2).u(1, 1).u(0, 1).u(1, 1).u(1, 1).u(0, 1).u(0, 1).u(0, 1)
    return b.u(0, 20).bits


def msg24a(mmsi: int, nome: str) -> list[int]:
    return Bits().u(24, 6).u(0, 2).u(mmsi, 30).u(0, 2).texto(nome, 20).u(0, 8).bits


def msg24b(
    mmsi: int, tipo: int, indicativo: str, dimensoes: tuple[int, int, int, int]
) -> list[int]:
    proa, popa, bombordo, boreste = dimensoes
    b = Bits().u(24, 6).u(0, 2).u(mmsi, 30).u(1, 2).u(tipo, 8).texto("SDR", 3).u(1, 4)
    b.u(12345, 20).texto(indicativo, 7).u(proa, 9).u(popa, 9).u(bombordo, 6).u(boreste, 6)
    return b.u(0, 6).bits


def msg4(mmsi: int, lon: float, lat: float, utc: time.struct_time) -> list[int]:
    b = Bits().u(4, 6).u(0, 2).u(mmsi, 30).u(utc.tm_year, 14).u(utc.tm_mon, 4)
    b.u(utc.tm_mday, 5).u(utc.tm_hour, 5).u(utc.tm_min, 6).u(utc.tm_sec, 6).u(1, 1)
    b.s(_lon(lon), 28).s(_lat(lat), 27).u(7, 4).u(0, 10).u(0, 1)
    return b.u(0, 19).bits


def fcs(bits_transmitidos: list[int]) -> list[int]:
    """CRC-16 do HDLC sobre os bits na ordem de transmissão; devolve os 16 bits do FCS."""
    reg = 0xFFFF
    for bit in bits_transmitidos:
        x = (reg ^ bit) & 1
        reg >>= 1
        if x:
            reg ^= 0x8408
    reg ^= 0xFFFF
    return [(reg >> i) & 1 for i in range(16)]


def quadro(mensagem: list[int]) -> list[int]:
    """Bits do quadro completo, já em NRZI (0 = troca de nível, 1 = mantém)."""
    pad = (-len(mensagem)) % 8
    mensagem = mensagem + [0] * pad
    dados: list[int] = []
    for k in range(0, len(mensagem), 8):
        dados += mensagem[k : k + 8][::-1]  # cada byte vai do bit menos significativo
    dados += fcs(dados)
    recheado: list[int] = []
    uns = 0
    for bit in dados:
        recheado.append(bit)
        uns = uns + 1 if bit else 0
        if uns == 5:
            recheado.append(0)
            uns = 0
    flag = [0, 1, 1, 1, 1, 1, 1, 0]
    treino = [0, 1] * 12
    bruto = [0] * 8 + treino + flag + recheado + flag + [0] * 8
    nivel = 1
    nrzi: list[int] = []
    for bit in bruto:
        if bit == 0:
            nivel ^= 1
        nrzi.append(nivel)
    return nrzi


def modular(nrzi: list[int], taxa: float) -> np.ndarray:
    """GMSK em banda base (envoltória constante) para os níveis NRZI."""
    sps = taxa / TAXA_BITS
    n = int(math.ceil(len(nrzi) * sps))
    simbolo = np.minimum((np.arange(n) / sps).astype(np.int64), len(nrzi) - 1)
    nrz = np.where(np.asarray(nrzi)[simbolo] > 0, 1.0, -1.0)
    sigma = math.sqrt(math.log(2.0)) / (2.0 * math.pi * BT) * sps
    meio = int(math.ceil(3 * sigma))
    janela = np.exp(-0.5 * (np.arange(-meio, meio + 1) / sigma) ** 2)
    janela /= janela.sum()
    freq = np.convolve(nrz, janela, mode="same") * DESVIO_HZ
    fase = np.cumsum(2 * math.pi * freq / taxa)
    rampa = np.minimum(1.0, np.minimum(np.arange(n), np.arange(n)[::-1]) / (sps * 2))
    return (np.exp(1j * fase) * rampa).astype(np.complex64)


# ==================================================================== frota
@dataclass
class NavioSimulado:
    mmsi: int
    nome: str
    indicativo: str
    tipo: int
    classe: str  # "A" | "B" | "base"
    lat: float
    lon: float
    sog: float
    cog: float
    destino: str = ""
    imo: int = 0
    dimensoes: tuple[int, int, int, int] = (10, 10, 3, 3)
    calado: float = 0.0
    status: int = 0

    def avancar(self, dt: float) -> None:
        if self.sog <= 0:
            return
        self.lat, self.lon = geo.destino(
            self.lat, self.lon, self.cog, self.sog * geo.KM_POR_MILHA_NAUTICA * dt / 3600
        )


class EmissorAIS(Emissor):
    """Todos os navios simulados num emissor (canais A e B, ±25 kHz de 162 MHz)."""

    def __init__(
        self,
        referencia: Callable[[], tuple[float, float] | None] | None = None,
        nivel_db: float = -22.0,
        semente: int = 11,
    ) -> None:
        super().__init__("AIS simulado", CENTRO, nivel_db, largura_hz=70_000.0)
        self._referencia = referencia or (lambda: None)
        self._rnd = random.Random(semente)
        self._ref_atual: tuple[float, float] | None = None
        self.navios: list[NavioSimulado] = []
        self._agenda: list[tuple[float, int, int]] = []
        self._relogio = 0.0
        self._pendente = np.zeros(0, dtype=np.complex64)
        self._canal = 0

    def _frota(self, lat0: float, lon0: float) -> list[NavioSimulado]:
        rnd = self._rnd

        def ponto(dmin: float, dmax: float) -> tuple[float, float]:
            return geo.destino(lat0, lon0, rnd.uniform(90, 200), rnd.uniform(dmin, dmax))

        dados = [
            ("SIMULADOR UM", "PSIM1", 70, "SANTOS", 9_999_001, (150, 40, 16, 16), 10.5, 12.0),
            ("NAVIO TESTE", "PSIM2", 80, "RIO GRANDE", 9_999_002, (180, 50, 20, 20), 12.1, 11.0),
            ("SDR STUDIO", "PSIM3", 60, "ILHABELA", 9_999_003, (40, 20, 6, 6), 3.2, 18.0),
            ("ESTRELA DO MAR SIM", "PSIM4", 30, "GUARUJA", 0, (12, 6, 3, 3), 2.0, 7.0),
            ("REBOCADOR SIM", "PSIM5", 52, "SANTOS", 0, (20, 10, 5, 5), 4.0, 0.0),
        ]
        frota = []
        for k, (nome, ind, tipo, destino, imo, dim, calado, sog) in enumerate(dados):
            lat, lon = ponto(3, 35)
            frota.append(
                NavioSimulado(
                    mmsi=710_999_101 + k,
                    nome=nome,
                    indicativo=ind,
                    tipo=tipo,
                    classe="A",
                    lat=lat,
                    lon=lon,
                    sog=sog,
                    cog=rnd.uniform(0, 360),
                    destino=destino,
                    imo=imo,
                    dimensoes=dim,
                    calado=calado,
                    status=5 if sog == 0 else 0,
                )
            )
        for k, nome in enumerate(("VELEIRO SIM", "LANCHA TESTE")):
            lat, lon = ponto(2, 20)
            frota.append(
                NavioSimulado(
                    mmsi=710_999_201 + k,
                    nome=nome,
                    indicativo=f"PSIMB{k + 1}",
                    tipo=36 if k == 0 else 37,
                    classe="B",
                    lat=lat,
                    lon=lon,
                    sog=rnd.uniform(4, 9),
                    cog=rnd.uniform(0, 360),
                    dimensoes=(8, 4, 2, 2),
                )
            )
        lat, lon = geo.destino(lat0, lon0, 300, 4)
        frota.append(
            NavioSimulado(
                mmsi=7_109_991,
                nome="ESTACAO COSTEIRA SIM",
                indicativo="",
                tipo=0,
                classe="base",
                lat=lat,
                lon=lon,
                sog=0,
                cog=0,
            )
        )
        return frota

    def _preparar(self) -> None:
        ref = self._referencia() or REFERENCIA_NAVIOS
        if ref != self._ref_atual:
            self._ref_atual = ref
            self.navios = self._frota(*ref)
            self._agenda = []
            for i, navio in enumerate(self.navios):
                tipos = {"A": (0, 1), "B": (2, 3, 4), "base": (5,)}[navio.classe]
                for tipo in tipos:
                    self._agenda.append((self._relogio + self._rnd.uniform(0, 3), i, tipo))

    @staticmethod
    def _periodo(tipo: int) -> float:
        # 0: msg 1 · 1: msg 5 · 2: msg 18 · 3: msg 24A · 4: msg 24B · 5: msg 4
        return {0: 4.0, 1: 30.0, 2: 15.0, 3: 60.0, 4: 60.0, 5: 10.0}[tipo]

    def _bits(self, navio: NavioSimulado, tipo: int) -> list[int]:
        agora = time.gmtime()
        proa = int(round(navio.cog)) % 360 if navio.sog > 0 else 511
        if tipo == 0:
            return msg1(
                navio.mmsi,
                navio.status,
                navio.sog,
                navio.lon,
                navio.lat,
                navio.cog,
                proa,
                agora.tm_sec,
            )
        if tipo == 1:
            eta = time.gmtime(time.time() + 86400 * 2)
            return msg5(
                navio.mmsi,
                navio.imo,
                navio.indicativo,
                navio.nome,
                navio.tipo,
                navio.dimensoes,
                (eta.tm_mon, eta.tm_mday, 14, 30),
                navio.calado,
                navio.destino,
            )
        if tipo == 2:
            return msg18(navio.mmsi, navio.sog, navio.lon, navio.lat, navio.cog, proa, agora.tm_sec)
        if tipo == 3:
            return msg24a(navio.mmsi, navio.nome)
        if tipo == 4:
            return msg24b(navio.mmsi, navio.tipo, navio.indicativo, navio.dimensoes)
        return msg4(navio.mmsi, navio.lon, navio.lat, agora)

    def gerar(self, n: int, taxa: float) -> np.ndarray:
        self._preparar()
        saida = np.zeros(n, dtype=np.complex64)
        if len(self._pendente):
            k = min(n, len(self._pendente))
            saida[:k] += self._pendente[:k]
            self._pendente = self._pendente[k:]
        inicio, fim = self._relogio, self._relogio + n / taxa
        restantes = []
        for item in sorted(self._agenda):
            instante, i, tipo = item
            if instante >= fim:
                restantes.append(item)
                continue
            restantes.append(
                (instante + self._periodo(tipo) * self._rnd.uniform(0.95, 1.05), i, tipo)
            )
            navio = self.navios[i]
            sinal = modular(quadro(self._bits(navio, tipo)), taxa)
            self._canal ^= 1
            desvio = (CANAL_A if self._canal else CANAL_B) - CENTRO
            t = np.arange(len(sinal)) / taxa
            sinal = (sinal * np.exp(2j * math.pi * desvio * t)).astype(np.complex64)
            k0 = int((instante - inicio) * taxa)
            cabe = min(len(sinal), n - k0)
            saida[k0 : k0 + cabe] += sinal[:cabe]
            resto = sinal[cabe:]
            if len(resto):
                if len(self._pendente) < len(resto):
                    self._pendente = np.concatenate(
                        (self._pendente, np.zeros(len(resto) - len(self._pendente), np.complex64))
                    )
                self._pendente[: len(resto)] += resto
        self._agenda = restantes
        dt = n / taxa
        self._relogio = fim
        for navio in self.navios:
            navio.avancar(dt)
        return saida
