"""Estado de cada avião visto: junta as mensagens, calcula a posição (CPR) e o rastro."""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ...util import geo
from .modos import SQUAWKS_ESPECIAIS, Mensagem, cpr_global, cpr_local
from .paises import pais

SEGUNDOS_PAR_CPR = 10.0
SEGUNDOS_POSICAO_VALIDA = 60.0
SEGUNDOS_ESQUECER = 180.0
SEGUNDOS_CONHECIDO = 120.0
INTERVALO_RASTRO = 4.0
VELOCIDADE_MAX_KMH = 2000.0
ALCANCE_MAX_KM = 600.0
SETORES = 36  # 10° cada


@dataclass
class Aviao:
    icao: int
    primeiro: float
    ultimo: float
    mensagens: int = 0
    indicativo: str | None = None
    categoria: str | None = None
    squawk: str | None = None
    emergencia: str | None = None
    altitude_ft: int | None = None
    altitude_gnss_ft: int | None = None
    velocidade_kt: float | None = None
    rumo: float | None = None
    proa: float | None = None
    velocidade_ar_kt: int | None = None
    razao_fpm: int | None = None
    no_solo: bool | None = None
    lat: float | None = None
    lon: float | None = None
    instante_posicao: float | None = None
    nivel_db: float | None = None
    adsb: bool = False
    pais: str | None = None
    distancia_km: float | None = None
    rumo_estacao: float | None = None
    _cpr: dict[tuple[str, int], tuple[int, int, float]] = field(default_factory=dict)
    rastro: deque[tuple[float, float, float, int | None]] = field(
        default_factory=lambda: deque(maxlen=2700)
    )
    _niveis: deque[float] = field(default_factory=lambda: deque(maxlen=8))
    mudou_historico: bool = True

    @property
    def icao_hex(self) -> str:
        return f"{self.icao:06X}"

    def como_dict(self, agora: float, com_rastro: bool = False) -> dict[str, Any]:
        d: dict[str, Any] = {
            "icao": self.icao_hex,
            "indicativo": self.indicativo,
            "categoria": self.categoria,
            "squawk": self.squawk,
            "emergencia": self.emergencia or SQUAWKS_ESPECIAIS.get(self.squawk or ""),
            "altitude_ft": self.altitude_ft,
            "altitude_gnss_ft": self.altitude_gnss_ft,
            "velocidade_kt": self.velocidade_kt,
            "rumo": self.rumo,
            "proa": self.proa,
            "velocidade_ar_kt": self.velocidade_ar_kt,
            "razao_fpm": self.razao_fpm,
            "no_solo": self.no_solo,
            "lat": None if self.lat is None else round(self.lat, 5),
            "lon": None if self.lon is None else round(self.lon, 5),
            "idade_posicao": (
                None if self.instante_posicao is None else round(agora - self.instante_posicao, 1)
            ),
            "distancia_km": None if self.distancia_km is None else round(self.distancia_km, 1),
            "rumo_estacao": None if self.rumo_estacao is None else round(self.rumo_estacao),
            "nivel_db": None if self.nivel_db is None else round(self.nivel_db, 1),
            "mensagens": self.mensagens,
            "visto_ha": round(agora - self.ultimo, 1),
            "primeiro": self.primeiro,
            "adsb": self.adsb,
            "pais": self.pais,
        }
        if com_rastro:
            d["rastro"] = [[round(la, 5), round(lo, 5), alt] for _, la, lo, alt in self.rastro]
        return d


class Rastreador:
    def __init__(self, estacao: Callable[[], tuple[float, float] | None]) -> None:
        self._estacao = estacao
        self.avioes: dict[int, Aviao] = {}
        self._trava = threading.RLock()
        self.total_mensagens = 0
        self._recentes: deque[float] = deque()
        self.alcance = [0.0] * SETORES  # máximo por setor (km) desde que a aba ligou
        self.ao_novo_alcance: Callable[[int, float, Aviao], None] | None = None
        self.rastro_segundos = 15 * 60.0

    # ================================================================ entrada
    def conhecidos(self) -> np.ndarray:
        """Endereços vistos com CRC válido há pouco (para aceitar DF4/5/20/21)."""
        agora = time.time()
        with self._trava:
            return np.array(
                [a.icao for a in self.avioes.values() if agora - a.ultimo < SEGUNDOS_CONHECIDO],
                dtype=np.int64,
            )

    def conhecidos_set(self) -> set[int]:
        return {int(i) for i in self.conhecidos()}

    def processar(self, msg: Mensagem) -> Aviao | None:
        agora = msg.instante or time.time()
        with self._trava:
            self.total_mensagens += 1
            self._recentes.append(agora)
            aviao = self.avioes.get(msg.icao)
            if aviao is None:
                if msg.df not in (11, 17, 18):
                    return None
                aviao = Aviao(icao=msg.icao, primeiro=agora, ultimo=agora, pais=pais(msg.icao))
                self.avioes[msg.icao] = aviao
            aviao.ultimo = agora
            aviao.mensagens += 1
            if msg.nivel_db is not None:
                aviao._niveis.append(msg.nivel_db)
                aviao.nivel_db = 10 * math.log10(
                    sum(10 ** (n / 10) for n in aviao._niveis) / len(aviao._niveis)
                )
            if msg.df in (17, 18):
                aviao.adsb = True
            c = msg.campos
            for chave in (
                "indicativo",
                "categoria",
                "squawk",
                "altitude_ft",
                "altitude_gnss_ft",
                "velocidade_kt",
                "rumo",
                "proa",
                "velocidade_ar_kt",
                "no_solo",
            ):
                valor = c.get(chave)
                if valor is not None:
                    if chave == "indicativo" and valor != aviao.indicativo:
                        aviao.mudou_historico = True
                    setattr(aviao, chave, valor)
            if "razao_subida_fpm" in c:
                aviao.razao_fpm = c["razao_subida_fpm"]
            if msg.df in (17, 18) and msg.tc == 28:
                aviao.emergencia = c.get("emergencia")
            if "cpr" in c:
                self._posicao(aviao, c["cpr"], agora)
            return aviao

    def aplicar_posicao(self, aviao: Aviao, lat: float, lon: float, agora: float) -> None:
        """Posição já pronta (ex.: SBS de outro receptor)."""
        with self._trava:
            self._definir_posicao(aviao, lat, lon, agora)

    def aviao(self, icao: int, agora: float) -> Aviao:
        with self._trava:
            aviao = self.avioes.get(icao)
            if aviao is None:
                aviao = Aviao(icao=icao, primeiro=agora, ultimo=agora, pais=pais(icao))
                self.avioes[icao] = aviao
            return aviao

    # ================================================================ posição
    def _posicao(self, aviao: Aviao, cpr: tuple[str, int, int, int], agora: float) -> None:
        tipo, impar, lat_cpr, lon_cpr = cpr
        aviao._cpr[(tipo, impar)] = (lat_cpr, lon_cpr, agora)
        superficie = tipo == "solo"
        estacao = self._estacao()
        resultado: tuple[float, float] | None = None
        recente = (
            aviao.lat is not None
            and aviao.instante_posicao is not None
            and agora - aviao.instante_posicao < SEGUNDOS_POSICAO_VALIDA
        )
        if recente:
            assert aviao.lat is not None and aviao.lon is not None
            resultado = cpr_local(lat_cpr, lon_cpr, bool(impar), aviao.lat, aviao.lon, superficie)
        elif superficie:
            if estacao is not None:
                resultado = cpr_local(lat_cpr, lon_cpr, bool(impar), *estacao, superficie=True)
        else:
            par = aviao._cpr.get(("ar", 0))
            imp = aviao._cpr.get(("ar", 1))
            if par and imp and abs(par[2] - imp[2]) <= SEGUNDOS_PAR_CPR:
                resultado = cpr_global(
                    par[0], par[1], imp[0], imp[1], mais_recente_impar=bool(impar)
                )
        if resultado is None:
            return
        lat, lon = resultado
        if not self._plausivel(aviao, lat, lon, agora, estacao):
            if recente:  # descarta a referência e espera um par novo
                aviao.instante_posicao = None
            return
        self._definir_posicao(aviao, lat, lon, agora)

    def _plausivel(
        self,
        aviao: Aviao,
        lat: float,
        lon: float,
        agora: float,
        estacao: tuple[float, float] | None,
    ) -> bool:
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return False
        if estacao is not None and geo.distancia_km(*estacao, lat, lon) > ALCANCE_MAX_KM:
            return False
        if aviao.lat is not None and aviao.lon is not None and aviao.instante_posicao:
            dt = max(agora - aviao.instante_posicao, 0.5)
            salto = geo.distancia_km(aviao.lat, aviao.lon, lat, lon)
            if salto > VELOCIDADE_MAX_KMH * dt / 3600.0 + 2.0:
                return False
        return True

    def _definir_posicao(self, aviao: Aviao, lat: float, lon: float, agora: float) -> None:
        aviao.lat, aviao.lon, aviao.instante_posicao = lat, lon, agora
        if not aviao.rastro or agora - aviao.rastro[-1][0] >= INTERVALO_RASTRO:
            aviao.rastro.append((agora, lat, lon, aviao.altitude_ft))
            while aviao.rastro and agora - aviao.rastro[0][0] > self.rastro_segundos:
                aviao.rastro.popleft()
        estacao = self._estacao()
        if estacao is not None:
            aviao.distancia_km = geo.distancia_km(*estacao, lat, lon)
            aviao.rumo_estacao = geo.rumo_graus(*estacao, lat, lon)
            setor = int(aviao.rumo_estacao // (360 / SETORES)) % SETORES
            if aviao.distancia_km > self.alcance[setor]:
                self.alcance[setor] = aviao.distancia_km
                if self.ao_novo_alcance is not None:
                    self.ao_novo_alcance(setor, aviao.distancia_km, aviao)

    # ================================================================ saída
    def limpar(self, agora: float | None = None) -> list[Aviao]:
        """Remove quem sumiu; devolve os removidos (para o histórico)."""
        agora = agora or time.time()
        with self._trava:
            while self._recentes and agora - self._recentes[0] > 10.0:
                self._recentes.popleft()
            fora = [a for a in self.avioes.values() if agora - a.ultimo > SEGUNDOS_ESQUECER]
            for a in fora:
                del self.avioes[a.icao]
            return fora

    def mensagens_por_segundo(self) -> float:
        with self._trava:
            return round(len(self._recentes) / 10.0, 1)

    def instantaneo(self, agora: float | None = None) -> list[dict[str, Any]]:
        agora = agora or time.time()
        with self._trava:
            return [a.como_dict(agora) for a in self.avioes.values()]

    def detalhe(self, icao: int) -> dict[str, Any] | None:
        with self._trava:
            aviao = self.avioes.get(icao)
            return aviao.como_dict(time.time(), com_rastro=True) if aviao else None

    def rastros(self) -> dict[str, list[list[float | int | None]]]:
        with self._trava:
            return {
                a.icao_hex: [[round(la, 5), round(lo, 5), alt] for _, la, lo, alt in a.rastro]
                for a in self.avioes.values()
                if a.rastro
            }

    def estatisticas(self) -> dict[str, Any]:
        with self._trava:
            com_posicao = sum(1 for a in self.avioes.values() if a.lat is not None)
            distancias = [a.distancia_km for a in self.avioes.values() if a.distancia_km]
            return {
                "avioes": len(self.avioes),
                "com_posicao": com_posicao,
                "mensagens_total": self.total_mensagens,
                "mensagens_por_segundo": self.mensagens_por_segundo(),
                "mais_distante_km": round(max(distancias), 1) if distancias else None,
            }
