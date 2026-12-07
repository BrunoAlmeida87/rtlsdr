"""Demodulação FM: discriminador, FM larga (broadcast, estéreo + RDS) e FM estreita."""

from __future__ import annotations

import numpy as np

from ..filtros import (
    DeEnfase,
    FiltroFIR,
    LinhaAtraso,
    Reamostrador,
    projetar_passa_baixa,
    projetar_passa_faixa_complexo,
)
from .rds import DecodificadorRDS

TAXA_AUDIO = 48_000


class DiscriminadorFM:
    """Saída normalizada: ±1 corresponde a ±``desvio_hz``."""

    def __init__(self, taxa: float, desvio_hz: float) -> None:
        self.ganho = float(taxa / (2.0 * np.pi * desvio_hz))
        self._anterior = np.complex64(1.0)

    def processar(self, x: np.ndarray) -> np.ndarray:
        if len(x) == 0:
            return np.zeros(0, dtype=np.float32)
        anteriores = np.empty_like(x)
        anteriores[0] = self._anterior
        anteriores[1:] = x[:-1]
        self._anterior = x[-1]
        return (np.angle(x * np.conj(anteriores)) * self.ganho).astype(np.float32)


class DemodWFM:
    """FM de radiodifusão: mono/estéreo (piloto de 19 kHz), de-ênfase e RDS.

    Entrada: IQ complexo na taxa do canal (~240–270 kS/s), já centrado na estação.
    Saída: áudio estéreo (n, 2) a 48 kHz.
    """

    def __init__(
        self, taxa: float, deenfase_us: float = 75.0, estereo: bool = True, rds: bool = True
    ) -> None:
        self.taxa = taxa
        self.estereo_ativo = estereo
        self.rds_ativo = rds
        self._disc = DiscriminadorFM(taxa, 75_000.0)
        # Filtro complexo que isola o piloto de 19 kHz (sinal analítico → fase do piloto).
        h_piloto = projetar_passa_faixa_complexo(taxa, 19_000.0, 1_000.0, 3_500.0, 55.0)
        self._piloto = FiltroFIR(h_piloto)
        self._atraso = LinhaAtraso(int(round(self._piloto.atraso)))
        self._soma = Reamostrador(
            taxa, TAXA_AUDIO, corte_hz=15_000.0, transicao_hz=3_500.0, atenuacao_db=65.0
        )
        self._dif = Reamostrador(
            taxa, TAXA_AUDIO, corte_hz=15_000.0, transicao_hz=3_500.0, atenuacao_db=65.0
        )
        self._deenfase = DeEnfase(TAXA_AUDIO, deenfase_us, canais=2)
        self.rds = DecodificadorRDS(taxa) if rds else None
        self.estereo = False
        self._tem_piloto = False
        self._nivel_piloto = 0.0
        self._estab_piloto = 1e9

    def definir_deenfase(self, tau_us: float) -> None:
        self._deenfase = DeEnfase(TAXA_AUDIO, tau_us, canais=2)

    def definir_rds(self, ativo: bool) -> None:
        self.rds_ativo = ativo
        if ativo and self.rds is None:
            self.rds = DecodificadorRDS(self.taxa)
        if not ativo:
            self.rds = None

    def processar(self, iq: np.ndarray) -> np.ndarray:
        mpx = self._disc.processar(iq)
        piloto = self._piloto.processar(mpx)  # complexo (analítico)
        mpx_atrasado = self._atraso.processar(mpx)

        # Detecção do piloto: amplitude suficiente e frequência estável.
        amp = np.abs(piloto)
        self._nivel_piloto = 0.8 * self._nivel_piloto + 0.2 * float(np.mean(amp))
        if len(piloto) > 2:
            inst = np.angle(piloto[1:] * np.conj(piloto[:-1])) * self.taxa / (2 * np.pi)
            self._estab_piloto = 0.8 * self._estab_piloto + 0.2 * float(np.std(inst))
        if self._tem_piloto:  # histerese para não ficar alternando mono/estéreo
            self._tem_piloto = self._nivel_piloto > 0.008 and self._estab_piloto < 250.0
        else:
            self._tem_piloto = self._nivel_piloto > 0.012 and self._estab_piloto < 150.0
        self.estereo = self.estereo_ativo and self._tem_piloto

        soma = self._soma.processar(mpx_atrasado)
        # Subportadora de 38 kHz = sin(2·ωp·t) quando o piloto é sin(ωp·t).
        # Com φ = fase do sinal analítico do piloto, sin(2ωp·t) = −sin(2φ).
        unit = piloto / np.maximum(amp, 1e-9)
        ref38 = -(2.0 * unit.real * unit.imag)  # −sin(2φ)
        dif = self._dif.processar((2.0 * mpx_atrasado * ref38).astype(np.float32))
        n = min(len(soma), len(dif))
        soma, dif = soma[:n], dif[:n]
        if self.estereo:
            esq = soma + dif
            dir_ = soma - dif
        else:
            esq = dir_ = soma
        saida = np.empty((n, 2), dtype=np.float32)
        saida[:, 0] = self._deenfase.processar(esq, 0)
        saida[:, 1] = self._deenfase.processar(dir_, 1)

        if self.rds is not None:
            self.rds.processar(mpx_atrasado)
        return saida


class DemodNFM:
    """FM estreita (radioamador, marítimo etc.). Entrada a 48 kHz."""

    def __init__(self, taxa: float, largura_hz: float) -> None:
        self.taxa = taxa
        self._audio = FiltroFIR(projetar_passa_baixa(taxa, 3_800.0, 1_500.0, 50.0))
        self.definir_largura(largura_hz)

    def definir_largura(self, largura_hz: float) -> None:
        h = projetar_passa_baixa(self.taxa, largura_hz / 2.0, max(largura_hz * 0.2, 1_000.0), 60.0)
        self._filtro = FiltroFIR(h)
        # Desvio típico ≈ largura/5 (12,5 kHz → 2,5 kHz; 25 kHz → 5 kHz).
        self._disc = DiscriminadorFM(self.taxa, max(largura_hz / 5.0, 500.0))

    def filtrar(self, iq: np.ndarray) -> np.ndarray:
        return self._filtro.processar(iq)

    def demodular(self, filtrado: np.ndarray) -> np.ndarray:
        audio = self._disc.processar(filtrado) * np.float32(0.5)
        return self._audio.processar(audio)
