"""Objetos de longa duração do programa (independentes do servidor web).

O servidor HTTP pode ser reiniciado (ex.: ao ligar o acesso pela rede) sem
parar o rádio: tudo que importa vive aqui.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .abas.receptor.memorias import Memorias
from .abas.receptor.servico import ServicoReceptor
from .armazenamento.banco import Banco
from .caminhos import Caminhos
from .config import ArmazemConfig
from .dispositivo.driver import Driver
from .dispositivo.gerenciador import GerenciadorDispositivos
from .dispositivo.rtl import DriverRtlSdr
from .dispositivo.simulador import DriverSimulador
from .eventos import BarramentoEventos
from .seguranca import Seguranca

log = logging.getLogger(__name__)


@dataclass
class Contexto:
    config: ArmazemConfig
    eventos: BarramentoEventos
    gerenciador: GerenciadorDispositivos
    banco: Banco
    seguranca: Seguranca
    receptor: ServicoReceptor
    memorias: Memorias
    simulador: bool = False
    caminhos: Caminhos | None = None
    arquivo_log: Path | None = None
    pasta_web: Path | None = None
    reiniciar_servidor: Callable[[], None] | None = field(default=None, repr=False)

    def iniciar(self) -> None:
        self.gerenciador.iniciar()

    def encerrar(self) -> None:
        log.info("Encerrando serviços")
        try:
            self.receptor.encerrar()
        finally:
            self.gerenciador.encerrar()
            self.banco.fechar()


def criar_contexto(
    caminhos: Caminhos | None,
    simulador: bool = False,
    drivers: list[Driver] | None = None,
    arquivo_log: Path | None = None,
    pasta_web: Path | None = None,
) -> Contexto:
    if caminhos is not None:
        caminhos.criar()
    config = ArmazemConfig(caminhos.arquivo_config if caminhos else None)
    eventos = BarramentoEventos()
    if config.aviso_carga:
        eventos.avisar(config.aviso_carga, "aviso")
    if drivers is None:
        cfg = config.obter()
        drivers = [DriverRtlSdr()]
        if simulador or cfg.simulador.listar:
            drivers.append(DriverSimulador(cfg.simulador.ruido_dbfs))
    gerenciador = GerenciadorDispositivos(drivers, config, eventos, preferir_simulador=simulador)
    banco = Banco(caminhos.arquivo_banco if caminhos else None)
    seguranca = Seguranca(caminhos.arquivo_segredo if caminhos else None)
    receptor = ServicoReceptor(config, gerenciador, eventos)
    return Contexto(
        config=config,
        eventos=eventos,
        gerenciador=gerenciador,
        banco=banco,
        seguranca=seguranca,
        receptor=receptor,
        memorias=Memorias(banco),
        simulador=simulador,
        caminhos=caminhos,
        arquivo_log=arquivo_log,
        pasta_web=pasta_web,
    )
