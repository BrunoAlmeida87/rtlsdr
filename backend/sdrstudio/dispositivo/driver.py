"""Interface comum a todos os tipos de dispositivo (dongle real, simulador, arquivo IQ)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field, replace

import numpy as np

from ..erros import ErroSDR

# Tabela de ganhos do R820T/R828D em décimos de dB (a mesma que a librtlsdr expõe).
GANHOS_R828D_DECIMOS = (
    0,
    9,
    14,
    27,
    37,
    77,
    87,
    125,
    144,
    157,
    166,
    197,
    207,
    229,
    254,
    280,
    297,
    328,
    338,
    364,
    372,
    386,
    402,
    421,
    434,
    439,
    445,
    480,
    496,
)

NOMES_TUNER = {
    0: "desconhecido",
    1: "E4000",
    2: "FC0012",
    3: "FC0013",
    4: "FC2580",
    5: "R820T",
    6: "R828D",
}


@dataclass(frozen=True)
class InfoDispositivo:
    id: str
    tipo: str  # "rtlsdr" | "simulador"
    nome: str
    serial: str = ""
    indice: int | None = None
    fabricante: str = ""
    produto: str = ""
    acessivel: bool = True
    erro: dict | None = None

    def como_dict(self) -> dict:
        return {
            "id": self.id,
            "tipo": self.tipo,
            "nome": self.nome,
            "serial": self.serial,
            "fabricante": self.fabricante,
            "produto": self.produto,
            "acessivel": self.acessivel,
            "erro": self.erro,
        }


@dataclass(frozen=True)
class ParametrosSintonia:
    """Parâmetros aplicados ao tuner. ``ganho_db=None`` liga o AGC do tuner."""

    frequencia_hz: int
    taxa_amostragem: int
    ganho_db: float | None = 29.7
    ppm: int = 0
    rtl_agc: bool = False

    def com(self, **mudancas: object) -> ParametrosSintonia:
        return replace(self, **mudancas)  # type: ignore[arg-type]


def tamanho_bloco(taxa: int) -> int:
    """Amostras por bloco: potência de 2 próxima de 1/40 s (~27 ms a 2,4 MS/s)."""
    alvo = taxa / 40.0
    n = 1 << max(12, int(round(np.log2(max(alvo, 1.0)))))
    return n


@dataclass
class EstadoAbertura:
    tuner: str = "desconhecido"
    ganhos_db: list[float] = field(default_factory=list)


class DispositivoAberto(ABC):
    """Dispositivo aberto, pronto para configurar e transmitir amostras IQ."""

    info: InfoDispositivo
    tuner: str
    ganhos_db: list[float]

    @abstractmethod
    def aplicar(self, params: ParametrosSintonia) -> ParametrosSintonia:
        """Aplica os parâmetros e devolve os valores efetivos (ganho mais próximo etc.)."""

    @abstractmethod
    def definir_bias_tee(self, ligado: bool) -> None: ...

    @abstractmethod
    def iniciar(
        self,
        ao_receber: Callable[[np.ndarray], None],
        ao_erro: Callable[[ErroSDR], None],
    ) -> None:
        """Começa a transmitir blocos de bytes IQ (uint8 intercalado I,Q)."""

    @abstractmethod
    def parar(self) -> None: ...

    @abstractmethod
    def fechar(self) -> None: ...

    @property
    @abstractmethod
    def transmitindo(self) -> bool: ...


class Driver(ABC):
    tipo: str

    @abstractmethod
    def listar(self) -> list[InfoDispositivo]: ...

    @abstractmethod
    def abrir(self, info: InfoDispositivo) -> DispositivoAberto: ...

    def redescobrir(self) -> None:  # noqa: B027 - opcional; a maioria dos drivers não precisa
        """Tenta de novo carregar a biblioteca do driver (após o usuário instalar algo)."""

    def estado(self) -> dict:
        """Situação do driver (ex.: biblioteca carregada ou não)."""
        return {"tipo": self.tipo, "ok": True, "erro": None}


def ganho_mais_proximo(ganhos: list[float], desejado: float) -> float:
    if not ganhos:
        return desejado
    return min(ganhos, key=lambda g: abs(g - desejado))
