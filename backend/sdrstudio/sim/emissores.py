"""Emissores simulados. Cada um gera seu sinal em banda base complexa.

Amplitude de referência: envoltória ~1 (o nível final é ajustado pela cena).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .audio import Fala, Melodia, Telegrafia, Tom
from .rds_codificador import FonteBitsRDS, GeradorRDS

PILOTO_HZ = 19_000.0


@dataclass
class Emissor:
    nome: str
    frequencia_hz: float
    nivel_db: float  # dBFS com o ganho de referência (30 dB)
    largura_hz: float = 10_000.0
    intermitente: tuple[float, float] | None = None  # (segundos ligado, segundos desligado)
    _t: float = field(default=0.0, init=False, repr=False)
    # Taxa mínima em que o sinal precisa ser gerado (ex.: pulsos de 0,5 µs do ADS-B).
    taxa_minima: float = field(default=0.0, init=False, repr=False)

    def ligado(self, n: int, taxa: float) -> bool:
        """Avança o relógio interno; diz se o emissor está transmitindo neste bloco."""
        t = self._t
        self._t += n / taxa
        if self.intermitente is None:
            return True
        ligado_s, desligado_s = self.intermitente
        return (t % (ligado_s + desligado_s)) < ligado_s

    def gerar(self, n: int, taxa: float) -> np.ndarray:  # pragma: no cover - abstrato
        raise NotImplementedError


class EmissorWFM(Emissor):
    """Estação de FM: estéreo (piloto 19 kHz + L−R em 38 kHz) e RDS em 57 kHz."""

    def __init__(
        self,
        nome: str,
        frequencia_hz: float,
        nivel_db: float,
        ps: str,
        rt: str,
        pi: int,
        pty: int,
        estereo: bool = True,
        esquerdo: Melodia | Tom | Fala | None = None,
        direito: Melodia | Tom | Fala | None = None,
    ) -> None:
        super().__init__(nome, frequencia_hz, nivel_db, 200_000.0)
        self.estereo = estereo
        self.esquerdo = esquerdo or Melodia([("A4", 0.5), ("C5", 0.5), ("E5", 0.5), ("A5", 0.5)])
        self.direito = direito or Melodia([("E4", 0.5), ("G4", 0.5), ("B4", 0.5), ("E5", 0.5)])
        self.rds = GeradorRDS(FonteBitsRDS(pi, pty, ps, rt))
        self._amostra = 0
        self._fase_rf = 0.0

    def gerar(self, n: int, taxa: float) -> np.ndarray:
        self.ligado(n, taxa)
        esq = self.esquerdo.gerar(n, taxa).astype(np.float64)
        dir_ = self.direito.gerar(n, taxa).astype(np.float64) if self.estereo else esq
        k = self._amostra + np.arange(n, dtype=np.float64)
        theta = 2.0 * np.pi * PILOTO_HZ * k / taxa
        s1 = np.sin(theta)
        mpx = 0.45 * (esq + dir_)
        if self.estereo:
            s2 = 2.0 * s1 * np.cos(theta)  # sin(2θ)
            mpx += 0.45 * (esq - dir_) * s2 + 0.09 * s1
        mpx += 0.05 * self.rds.gerar(n, taxa) * (s1 * (3.0 - 4.0 * s1 * s1))  # sin(3θ)
        fase = self._fase_rf + np.cumsum(2.0 * np.pi * 75_000.0 * mpx / taxa)
        self._fase_rf = float(fase[-1] % (2.0 * np.pi))
        self._amostra += n
        return np.exp(1j * fase).astype(np.complex64)


class EmissorNFM(Emissor):
    def __init__(
        self,
        nome: str,
        frequencia_hz: float,
        nivel_db: float,
        audio: Fala | Tom | Melodia,
        desvio_hz: float = 2_500.0,
        intermitente: tuple[float, float] | None = None,
    ) -> None:
        super().__init__(nome, frequencia_hz, nivel_db, 12_500.0, intermitente)
        self.audio = audio
        self.desvio = desvio_hz
        self._fase = 0.0

    def gerar(self, n: int, taxa: float) -> np.ndarray:
        if not self.ligado(n, taxa):
            return np.zeros(n, dtype=np.complex64)
        a = self.audio.gerar(n, taxa).astype(np.float64)
        fase = self._fase + np.cumsum(2.0 * np.pi * self.desvio * a / taxa)
        self._fase = float(fase[-1] % (2.0 * np.pi))
        return np.exp(1j * fase).astype(np.complex64)


class EmissorAM(Emissor):
    def __init__(
        self,
        nome: str,
        frequencia_hz: float,
        nivel_db: float,
        audio: Fala | Tom | Melodia,
        indice: float = 0.8,
        intermitente: tuple[float, float] | None = None,
    ) -> None:
        super().__init__(nome, frequencia_hz, nivel_db, 10_000.0, intermitente)
        self.audio = audio
        self.indice = indice

    def gerar(self, n: int, taxa: float) -> np.ndarray:
        if not self.ligado(n, taxa):
            return np.zeros(n, dtype=np.complex64)
        a = self.audio.gerar(n, taxa)
        return (0.5 * (1.0 + self.indice * np.clip(a, -1.0, 1.0))).astype(np.complex64)


class EmissorSSB(Emissor):
    def __init__(
        self,
        nome: str,
        frequencia_hz: float,
        nivel_db: float,
        melodia: Melodia,
        lado: str = "USB",
        intermitente: tuple[float, float] | None = None,
    ) -> None:
        super().__init__(nome, frequencia_hz, nivel_db, 2_800.0, intermitente)
        self.melodia = melodia
        self.lado = lado

    def gerar(self, n: int, taxa: float) -> np.ndarray:
        if not self.ligado(n, taxa):
            return np.zeros(n, dtype=np.complex64)
        s = self.melodia.gerar_analitico(n, taxa)
        return s if self.lado == "USB" else np.conj(s)


class EmissorCW(Emissor):
    def __init__(
        self, nome: str, frequencia_hz: float, nivel_db: float, mensagem: str, ppm: float = 18.0
    ) -> None:
        super().__init__(nome, frequencia_hz, nivel_db, 200.0)
        self.chave = Telegrafia(mensagem, ppm)

    def gerar(self, n: int, taxa: float) -> np.ndarray:
        self.ligado(n, taxa)
        return self.chave.gerar(n, taxa).astype(np.complex64)


def cenario_padrao() -> list[Emissor]:
    """Faixas de teste: FM comercial, aviação, radioamador, marítimo, ondas médias e HF."""
    return [
        # FM comercial (inclui FM estendida). Nomes fictícios.
        EmissorWFM(
            "FM 97,5",
            97_500_000,
            -12.0,
            ps="SIMULA97",
            rt="SDR Studio: estação simulada em estéreo com RDS",
            pi=0xB2A1,
            pty=10,
        ),
        EmissorWFM(
            "FM 98,3",
            98_300_000,
            -24.0,
            ps="TESTE FM",
            rt="Música e informação no simulador",
            pi=0xB2A2,
            pty=26,
            esquerdo=Melodia([("C4", 0.4), ("E4", 0.4), ("G4", 0.4), ("C5", 0.8)]),
            direito=Melodia([("G4", 0.4), ("C5", 0.4), ("E5", 0.4), ("G5", 0.8)]),
        ),
        EmissorWFM(
            "FM 96,9",
            96_900_000,
            -40.0,
            ps="FRACA FM",
            rt="Sinal fraco para testar ruido",
            pi=0xB2A3,
            pty=3,
            estereo=False,
            esquerdo=Fala(semente=3),
        ),
        EmissorWFM(
            "FM 89,1",
            89_100_000,
            -18.0,
            ps="SIM NEWS",
            rt="Noticias simuladas 24 horas",
            pi=0xB2A4,
            pty=1,
            estereo=False,
            esquerdo=Fala(semente=4),
        ),
        EmissorWFM(
            "FM 104,7",
            104_700_000,
            -15.0,
            ps="SDR 1047",
            rt="Ouvindo o simulador do SDR Studio",
            pi=0xB2A5,
            pty=10,
        ),
        EmissorWFM(
            "FM 84,3 (estendida)",
            84_300_000,
            -20.0,
            ps="EXT 84,3",
            rt="Faixa estendida de FM (76-88 MHz)",
            pi=0xB2A6,
            pty=9,
        ),
        # Aviação (AM)
        EmissorAM("Torre simulada", 118_100_000, -30.0, Fala(semente=7), intermitente=(4.0, 3.0)),
        EmissorAM("ATIS simulado", 127_850_000, -35.0, Fala(semente=8, fala_s=8.0, pausa_s=0.5)),
        # Radioamador 2 m e marítimo (NFM)
        EmissorNFM(
            "Repetidora simulada", 146_850_000, -28.0, Fala(semente=11), intermitente=(5.0, 4.0)
        ),
        EmissorNFM(
            "Canal 16 simulado", 156_800_000, -32.0, Fala(semente=12), intermitente=(3.0, 6.0)
        ),
        EmissorNFM("Tom de teste 433", 433_500_000, -40.0, Tom(1_000.0)),
        # Ondas médias (AM)
        EmissorAM("OM 640", 640_000, -20.0, Melodia([("C4", 0.3), ("E4", 0.3), ("G4", 0.6)])),
        EmissorAM("OM 1000", 1_000_000, -26.0, Fala(semente=21)),
        # HF: radioamador (SSB e CW)
        EmissorSSB(
            "40 m LSB",
            7_150_000,
            -38.0,
            Melodia([("A4", 0.6), ("C5", 0.6), ("E5", 1.2)], harmonicos=False),
            lado="LSB",
            intermitente=(6.0, 3.0),
        ),
        EmissorCW("40 m CW", 7_025_000, -42.0, "VVV DE SDRSTUDIO TESTE"),
        EmissorSSB(
            "20 m USB",
            14_230_000,
            -36.0,
            Melodia([("E4", 0.5), ("G4", 0.5), ("B4", 1.0)], harmonicos=False),
            lado="USB",
            intermitente=(7.0, 3.0),
        ),
        EmissorCW("20 m CW", 14_050_000, -40.0, "CQ TESTE SDR STUDIO", ppm=22.0),
    ]
