"""Situação dos decodificadores externos: onde estão, que versão, instalação."""

from __future__ import annotations

import logging
import shlex
import sys
from pathlib import Path

from ..config import ArmazemConfig
from ..erros import ErroSDR
from ..eventos import BarramentoEventos
from .catalogo import PROGRAMAS, Programa, programa
from .instalador import Instalacoes, plataforma_suportada
from .localizador import Localizador, Situacao

log = logging.getLogger(__name__)


class GestorDecodificadores:
    def __init__(
        self, config: ArmazemConfig, eventos: BarramentoEventos, pasta_instalados: Path | None
    ) -> None:
        self._config = config
        self._eventos = eventos
        self.pasta_instalados = pasta_instalados
        self.localizador = Localizador(pasta_instalados)
        self.instalacoes = Instalacoes(self._ao_instalacao)

    def situacao(self, id_programa: str) -> Situacao:
        p = programa(id_programa)
        caminho = self._config.obter().decodificador(p.id).caminho
        return self.localizador.localizar(p, caminho)

    def descrever(self, id_programa: str) -> dict:
        p = programa(id_programa)
        cfg = self._config.obter().decodificador(p.id)
        pasta = self.localizador.pasta_de(p)
        return {
            "programa": p.como_dict(),
            "situacao": self.situacao(p.id).como_dict(),
            "instalacao": self.instalacoes.situacao(p.id),
            "caminho_configurado": cfg.caminho,
            "argumentos_extras": cfg.argumentos_extras,
            "pasta_instalacao": str(pasta) if pasta else None,
            "download_disponivel": plataforma_suportada() and p.windows_x64 is not None,
        }

    def listar(self) -> dict:
        return {
            "plataforma": sys.platform,
            "download_suportado": plataforma_suportada(),
            "decodificadores": [self.descrever(i) for i in PROGRAMAS],
        }

    def executavel(self, id_programa: str) -> Path:
        """Caminho do executável, ou erro claro se não estiver instalado."""
        p = programa(id_programa)
        situacao = self.situacao(p.id)
        if not situacao.encontrado or not situacao.caminho:
            erro = ErroSDR("DECODIFICADOR_NAO_ENCONTRADO", programa=p.nome)
            if situacao.erro:
                raise ErroSDR(
                    "DECODIFICADOR_FALHOU", programa=p.nome, detalhe=situacao.erro
                ) from erro
            raise erro
        return Path(situacao.caminho)

    def argumentos_extras(self, id_programa: str) -> list[str]:
        texto = self._config.obter().decodificador(id_programa).argumentos_extras
        try:
            return shlex.split(texto, posix=sys.platform != "win32")
        except ValueError:
            log.warning("Argumentos extras de %s inválidos: %r", id_programa, texto)
            return []

    def definir(self, id_programa: str, caminho: str, argumentos_extras: str) -> dict:
        p = programa(id_programa)
        caminho = caminho.strip().strip('"')
        try:
            shlex.split(argumentos_extras, posix=sys.platform != "win32")
        except ValueError as e:
            raise ErroSDR("CONFIG_INVALIDA", detalhe=f"argumentos extras: {e}") from e
        if caminho:
            alvo = Path(caminho).expanduser()
            if not alvo.exists():
                raise ErroSDR("CONFIG_INVALIDA", detalhe=f"o caminho '{caminho}' não existe")

        def aplicar(c: object) -> None:
            from ..config.modelos import ConfigDecodificador, Configuracao

            assert isinstance(c, Configuracao)
            novos = dict(c.decodificadores)
            novos[p.id] = ConfigDecodificador(caminho=caminho, argumentos_extras=argumentos_extras)
            c.decodificadores = novos

        self._config.modificar(aplicar)
        self._eventos.publicar("decodificadores")
        return self.descrever(p.id)

    def instalar(self, id_programa: str) -> dict:
        p = programa(id_programa)
        if not plataforma_suportada() or p.windows_x64 is None:
            raise ErroSDR("INSTALACAO_NAO_SUPORTADA", programa=p.nome)
        destino = self.localizador.pasta_de(p)
        if destino is None:
            raise ErroSDR("INSTALACAO_NAO_SUPORTADA", programa=p.nome)
        return self.instalacoes.iniciar(p, destino)

    def _ao_instalacao(self, id_programa: str, andamento: dict) -> None:
        self._eventos.publicar("decodificador_instalacao", id=id_programa, **andamento)
        p: Programa = PROGRAMAS[id_programa]
        if andamento["etapa"] == "concluido":
            self._eventos.avisar(f"{p.nome} {p.versao} instalado e conferido.", "info")
            self._eventos.publicar("decodificadores")
        elif andamento["etapa"] == "erro" and andamento.get("erro"):
            self._eventos.avisar(andamento["erro"]["mensagem"], "erro")
