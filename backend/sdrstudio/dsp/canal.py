"""Cadeia completa de um canal do receptor: IQ do dongle → áudio a 48 kHz.

IQ (taxa do dongle)
  → mistura (VFO para 0 Hz)
  → decimação inteira para ~240–270 kS/s ("taxa do canal")
  → WFM: demodulador de broadcast (estéreo, RDS) → 48 kHz
  → demais modos: reamostragem para 48 kHz → filtro do canal → demodulador
  → AGC (AM/SSB/CW) ou ganho fixo → squelch
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .controle import AGC, Squelch, potencia_dbfs
from .demod.am_ssb import DemodAM, DemodCW, DemodSSB
from .demod.fm import TAXA_AUDIO, DemodNFM, DemodWFM
from .filtros import Decimador, Misturador, Reamostrador, projetar_passa_baixa

TAXA_CANAL_ALVO = 240_000


@dataclass
class ParametrosCanal:
    modo: str = "WFM"
    largura_hz: int = 200_000
    squelch_ativo: bool = False
    squelch_db: float = -60.0
    agc: bool = True
    ganho_audio_db: float = 0.0
    deenfase_us: int = 75
    estereo: bool = True
    rds: bool = True
    cw_tom_hz: int = 700


@dataclass
class ResultadoCanal:
    audio: np.ndarray  # (n, canais) float32 em [-1, 1]
    nivel_db: float
    squelch_aberto: bool
    estereo: bool
    rds: dict | None


class CanalReceptor:
    def __init__(self, taxa_entrada: float, params: ParametrosCanal) -> None:
        self.taxa_entrada = float(taxa_entrada)
        self.fator = max(1, int(self.taxa_entrada // TAXA_CANAL_ALVO))
        self.taxa_canal = self.taxa_entrada / self.fator
        self.params = ParametrosCanal(**vars(params))
        self._mist = Misturador(self.taxa_entrada)
        self._vfo_hz: float | None = None
        self._montar()

    # ------------------------------------------------------------ montagem
    def _montar(self) -> None:
        p = self.params
        fc = self.taxa_canal
        self._wfm: DemodWFM | None = None
        self._estreito: DemodNFM | DemodAM | DemodSSB | DemodCW | None = None
        if p.modo == "WFM":
            corte = min(p.largura_hz / 2.0, fc / 2.0 - 10_000.0)
            transicao = max(fc - 2.0 * corte, 15_000.0)
            self._dec = Decimador(
                projetar_passa_baixa(self.taxa_entrada, corte, transicao, 60.0), self.fator
            )
            self._wfm = DemodWFM(fc, p.deenfase_us, p.estereo, p.rds)
            self._ream = None
        else:
            corte = 24_000.0
            transicao = max(fc - 2.0 * corte, 20_000.0)
            self._dec = Decimador(
                projetar_passa_baixa(self.taxa_entrada, corte, transicao, 60.0), self.fator
            )
            self._ream = Reamostrador(
                fc, TAXA_AUDIO, corte_hz=20_000.0, transicao_hz=12_000.0, atenuacao_db=60.0
            )
            self._estreito = self._criar_estreito()
        self._agc = AGC(TAXA_AUDIO)
        self._squelch = Squelch(TAXA_AUDIO, p.squelch_db)
        self._squelch.ativo = p.squelch_ativo

    def _criar_estreito(self) -> DemodNFM | DemodAM | DemodSSB | DemodCW:
        p = self.params
        if p.modo == "NFM":
            return DemodNFM(TAXA_AUDIO, p.largura_hz)
        if p.modo == "AM":
            return DemodAM(TAXA_AUDIO, p.largura_hz)
        if p.modo in ("USB", "LSB"):
            return DemodSSB(TAXA_AUDIO, p.modo, p.largura_hz)
        if p.modo == "CW":
            return DemodCW(TAXA_AUDIO, p.largura_hz, p.cw_tom_hz)
        raise ValueError(f"modo desconhecido: {p.modo}")

    # ------------------------------------------------------------ ajustes
    def atualizar(self, **mudancas: object) -> None:
        antigo = ParametrosCanal(**vars(self.params))
        for chave, valor in mudancas.items():
            if hasattr(self.params, chave):
                setattr(self.params, chave, valor)
        p = self.params
        if p.modo != antigo.modo or (p.modo == "WFM" and p.largura_hz != antigo.largura_hz):
            self._montar()
            return
        if p.largura_hz != antigo.largura_hz and self._estreito is not None:
            self._estreito.definir_largura(p.largura_hz)
        if p.cw_tom_hz != antigo.cw_tom_hz and isinstance(self._estreito, DemodCW):
            self._estreito.definir_tom(p.cw_tom_hz)
        if self._wfm is not None:
            if p.deenfase_us != antigo.deenfase_us:
                self._wfm.definir_deenfase(p.deenfase_us)
            if p.rds != antigo.rds:
                self._wfm.definir_rds(p.rds)
            self._wfm.estereo_ativo = p.estereo
        self._squelch.ativo = p.squelch_ativo
        self._squelch.limiar_db = p.squelch_db

    def sintonizar(self, vfo_hz: float, centro_hz: float) -> None:
        """Define a frequência do VFO e o centro atual do dongle."""
        if (
            self._vfo_hz is not None
            and abs(vfo_hz - self._vfo_hz) > 1_000
            and self._wfm is not None
        ):
            if self._wfm.rds is not None:
                self._wfm.definir_rds(False)
                self._wfm.definir_rds(True)
        self._vfo_hz = vfo_hz
        self._mist.definir(vfo_hz - centro_hz)

    # ------------------------------------------------------------ processamento
    def processar(self, iq: np.ndarray) -> ResultadoCanal:
        p = self.params
        x = self._mist.processar(iq)
        x = self._dec.processar(x)
        if self._wfm is not None:
            nivel = potencia_dbfs(x)
            audio = self._wfm.processar(x)
            estereo = self._wfm.estereo
            rds = self._wfm.rds.estado() if self._wfm.rds is not None else None
            audio = audio * np.float32(10 ** (p.ganho_audio_db / 20.0))
        else:
            assert self._ream is not None and self._estreito is not None
            x48 = self._ream.processar(x)
            filtrado = self._estreito.filtrar(x48)
            nivel = potencia_dbfs(filtrado)
            mono = self._estreito.demodular(filtrado)
            if p.agc and p.modo in ("AM", "USB", "LSB", "CW"):
                mono = self._agc.processar(mono)
            else:
                mono = mono * np.float32(10 ** (p.ganho_audio_db / 20.0))
            audio = mono[:, None]
            estereo = False
            rds = None
        aberto = self._squelch.avaliar(nivel)
        audio = self._squelch.aplicar(audio)
        np.clip(audio, -1.0, 1.0, out=audio)
        return ResultadoCanal(
            audio=audio.astype(np.float32, copy=False),
            nivel_db=nivel if math.isfinite(nivel) else -150.0,
            squelch_aberto=aberto,
            estereo=estereo,
            rds=rds,
        )
