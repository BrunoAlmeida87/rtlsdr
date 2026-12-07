from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np
import pytest

from sdrstudio.caminhos import caminhos_em
from sdrstudio.config import ArmazemConfig
from sdrstudio.contexto import Contexto, criar_contexto
from sdrstudio.dispositivo.driver import (
    GANHOS_R828D_DECIMOS,
    DispositivoAberto,
    Driver,
    InfoDispositivo,
    ParametrosSintonia,
    ganho_mais_proximo,
)
from sdrstudio.dispositivo.simulador import DriverSimulador
from sdrstudio.erros import ErroSDR
from sdrstudio.eventos import BarramentoEventos


class DispositivoFalso(DispositivoAberto):
    """Dongle de mentira: registra chamadas e entrega blocos quando o teste mandar."""

    def __init__(self, info: InfoDispositivo) -> None:
        self.info = info
        self.tuner = "R828D"
        self.ganhos_db = [g / 10 for g in GANHOS_R828D_DECIMOS]
        self.params: ParametrosSintonia | None = None
        self.bias_tee = False
        self.fechado = False
        self._receber: Callable[[np.ndarray], None] | None = None
        self._erro: Callable[[ErroSDR], None] | None = None
        self.inicios = 0

    def aplicar(self, params: ParametrosSintonia) -> ParametrosSintonia:
        ganho = (
            None if params.ganho_db is None else ganho_mais_proximo(self.ganhos_db, params.ganho_db)
        )
        self.params = params.com(ganho_db=ganho)
        return self.params

    def definir_bias_tee(self, ligado: bool) -> None:
        self.bias_tee = ligado

    def iniciar(self, ao_receber, ao_erro) -> None:  # type: ignore[no-untyped-def]
        self._receber = ao_receber
        self._erro = ao_erro
        self.inicios += 1

    def parar(self) -> None:
        self._receber = None

    def fechar(self) -> None:
        self.parar()
        self.bias_tee = False
        self.fechado = True

    @property
    def transmitindo(self) -> bool:
        return self._receber is not None

    # utilidades do teste
    def emitir(self, n: int = 1024) -> None:
        if self._receber is not None:
            self._receber(np.full(2 * n, 128, dtype=np.uint8))

    def falhar(self) -> None:
        assert self._erro is not None
        self._erro(ErroSDR("DONGLE_DESCONECTADO"))


class DriverFalso(Driver):
    tipo = "falso"

    def __init__(self, ids: tuple[str, ...] = ("falso:1",)) -> None:
        self.presentes = list(ids)
        self.abertos: dict[str, DispositivoFalso] = {}
        self.trava = threading.Lock()

    def listar(self) -> list[InfoDispositivo]:
        return [
            InfoDispositivo(id=i, tipo=self.tipo, nome=f"Falso {i}", serial=i, indice=k)
            for k, i in enumerate(self.presentes)
        ]

    def abrir(self, info: InfoDispositivo) -> DispositivoAberto:
        if info.id not in self.presentes:
            raise ErroSDR("DONGLE_NAO_ENCONTRADO")
        d = DispositivoFalso(info)
        self.abertos[info.id] = d
        return d


@pytest.fixture
def pasta_dados(tmp_path: Path) -> Path:
    return tmp_path / "dados"


@pytest.fixture
def config(tmp_path: Path) -> ArmazemConfig:
    return ArmazemConfig(tmp_path / "config.json")


@pytest.fixture
def eventos() -> BarramentoEventos:
    return BarramentoEventos()


@pytest.fixture
def contexto_sim(pasta_dados: Path) -> Iterator[Contexto]:
    """Contexto completo usando só o dongle simulado."""
    ctx = criar_contexto(caminhos_em(pasta_dados), simulador=True, drivers=[DriverSimulador()])
    ctx.iniciar()
    yield ctx
    ctx.encerrar()
