"""Objetos de longa duração do programa (independentes do servidor web).

O servidor HTTP pode ser reiniciado (ex.: ao ligar o acesso pela rede) sem
parar o rádio: tudo que importa vive aqui.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .abas.avioes.servico import ServicoAvioes
from .abas.navios.servico import ServicoNavios
from .abas.receptor.memorias import Memorias
from .abas.receptor.servico import ServicoReceptor
from .abas.sensores.servico import ServicoSensores
from .armazenamento.banco import Banco
from .caminhos import Caminhos
from .config import ArmazemConfig
from .decodificadores.gestor import GestorDecodificadores
from .dispositivo.driver import Driver
from .dispositivo.gerenciador import GerenciadorDispositivos
from .dispositivo.rtl import DriverRtlSdr
from .dispositivo.simulador import DriverSimulador
from .eventos import BarramentoEventos
from .seguranca import Seguranca
from .util import geo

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
    decodificadores: GestorDecodificadores
    avioes: ServicoAvioes
    navios: ServicoNavios
    sensores: ServicoSensores
    simulador: bool = False
    caminhos: Caminhos | None = None
    arquivo_log: Path | None = None
    pasta_web: Path | None = None
    reiniciar_servidor: Callable[[], None] | None = field(default=None, repr=False)

    @property
    def servicos_abas(self) -> list[ServicoAvioes | ServicoNavios | ServicoSensores]:
        return [self.avioes, self.navios, self.sensores]

    def iniciar(self) -> None:
        self.gerenciador.iniciar()

    def encerrar(self) -> None:
        log.info("Encerrando serviços")
        try:
            self.receptor.encerrar()
            for servico in self.servicos_abas:
                try:
                    servico.encerrar()
                except Exception:
                    log.exception("Erro ao encerrar %s", servico.nome)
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

            def referencia() -> tuple[float, float] | None:
                loc = config.obter().localizacao
                if geo.coordenadas_validas(loc.latitude, loc.longitude):
                    return (float(loc.latitude), float(loc.longitude))  # type: ignore[arg-type]
                return None

            drivers.append(DriverSimulador(cfg.simulador.ruido_dbfs, referencia=referencia))
    gerenciador = GerenciadorDispositivos(drivers, config, eventos, preferir_simulador=simulador)
    banco = Banco(caminhos.arquivo_banco if caminhos else None)
    seguranca = Seguranca(caminhos.arquivo_segredo if caminhos else None)
    receptor = ServicoReceptor(config, gerenciador, eventos)
    decodificadores = GestorDecodificadores(
        config, eventos, caminhos.dados / "decodificadores" if caminhos else None
    )
    return Contexto(
        config=config,
        eventos=eventos,
        gerenciador=gerenciador,
        banco=banco,
        seguranca=seguranca,
        receptor=receptor,
        memorias=Memorias(banco),
        decodificadores=decodificadores,
        avioes=ServicoAvioes(config, gerenciador, eventos, banco),
        navios=ServicoNavios(config, gerenciador, eventos, decodificadores, banco),
        sensores=ServicoSensores(config, gerenciador, eventos, decodificadores, banco),
        simulador=simulador,
        caminhos=caminhos,
        arquivo_log=arquivo_log,
        pasta_web=pasta_web,
    )
