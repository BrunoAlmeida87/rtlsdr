"""Peças comuns às abas que decodificam algo (Aviões, Navios, Sensores...).

- :class:`Transmissor`: clientes WebSocket de uma aba; qualquer thread envia JSON.
- :class:`ServicoAba`: estado (parado/iniciando/rodando/erro), posse do dongle,
  tarefa periódica de 1 s (limpeza e envio do quadro geral para a interface).
- :class:`ServicoDecodificadorExterno`: pega o dongle, sobe o servidor rtl_tcp
  interno e roda o decodificador externo como subprocesso controlado.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from abc import abstractmethod
from pathlib import Path
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

from ..config import ArmazemConfig
from ..decodificadores.catalogo import programa
from ..decodificadores.gestor import GestorDecodificadores
from ..decodificadores.processo import ProcessoGerenciado
from ..decodificadores.rtl_tcp import ServidorRtlTcp
from ..dispositivo.gerenciador import PRIORIDADE_INTERATIVA, Concessao, GerenciadorDispositivos
from ..erros import ErroSDR
from ..eventos import BarramentoEventos

log = logging.getLogger(__name__)


def para_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


class Transmissor:
    def __init__(self, tamanho_fila: int = 64) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._filas: set[asyncio.Queue[str]] = set()
        self._tamanho = tamanho_fila

    def vincular_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    @property
    def tem_clientes(self) -> bool:
        return bool(self._filas)

    def adicionar(self) -> asyncio.Queue[str]:
        fila: asyncio.Queue[str] = asyncio.Queue(maxsize=self._tamanho)
        self._filas.add(fila)
        return fila

    def remover(self, fila: asyncio.Queue[str]) -> None:
        self._filas.discard(fila)

    def enviar(self, mensagem: dict[str, Any]) -> None:
        """Pode ser chamado de qualquer thread."""
        if not self._filas:
            return
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        try:
            texto = para_json(mensagem)
        except ValueError:
            log.exception("Mensagem não serializável: %r", mensagem.get("tipo"))
            return
        try:
            loop.call_soon_threadsafe(self._distribuir, texto)
        except RuntimeError:
            pass

    def _distribuir(self, texto: str) -> None:
        for fila in list(self._filas):
            colocar(fila, texto)


def colocar(fila: asyncio.Queue[str], texto: str) -> None:
    if fila.full():
        try:
            fila.get_nowait()  # cliente lento: descarta o mais antigo
        except asyncio.QueueEmpty:
            pass
    fila.put_nowait(texto)


class ServicoAba:
    consumidor = "aba"
    nome = "Aba"
    intervalo_tique = 1.0

    def __init__(
        self,
        config: ArmazemConfig,
        gerenciador: GerenciadorDispositivos,
        eventos: BarramentoEventos,
    ) -> None:
        self._config = config
        self._ger = gerenciador
        self._eventos = eventos
        self.transmissor = Transmissor()
        self._trava = threading.RLock()
        self._concessao: Concessao | None = None
        self.estado = "parado"  # parado | iniciando | rodando | erro
        self.mensagem: str | None = None
        self.iniciado_em: float | None = None
        self._encerrar = threading.Event()
        self._tique_thread = threading.Thread(
            target=self._laco_tique, name=f"tique-{self.consumidor}", daemon=True
        )
        self._tique_thread.start()

    # ================================================================ estado
    def vincular_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self.transmissor.vincular_loop(loop)

    @property
    def rodando(self) -> bool:
        return self.estado == "rodando"

    def estado_dict(self) -> dict[str, Any]:
        concessao = self._concessao
        dispositivo = concessao.descricao_dispositivo() if concessao else None
        return {
            "tipo": "estado",
            "estado": self.estado,
            "mensagem": self.mensagem,
            "iniciado_em": self.iniciado_em,
            "dispositivo": (
                {"id": dispositivo.get("id"), "nome": dispositivo.get("nome")}
                if dispositivo
                else None
            ),
            **self.estado_extra(),
        }

    def estado_extra(self) -> dict[str, Any]:
        return {}

    def _mudar_estado(self, estado: str, mensagem: str | None) -> None:
        self.estado = estado
        self.mensagem = mensagem
        if estado == "rodando" and self.iniciado_em is None:
            self.iniciado_em = time.time()
        elif estado in ("parado", "erro"):
            self.iniciado_em = None
        self.transmissor.enviar(self.estado_dict())
        self._eventos.publicar("abas", aba=self.consumidor, estado=estado)

    def mensagens_iniciais(self) -> list[dict[str, Any]]:
        """O que um cliente novo recebe ao conectar."""
        return [self.estado_dict()]

    async def comando(self, dados: dict[str, Any]) -> None:
        """Comandos vindos do WebSocket (cada aba trata os seus)."""

    # ================================================================ ciclo de vida
    async def iniciar(self, forcar: bool = False, dispositivo: str | None = None) -> dict[str, Any]:
        if self.estado in ("rodando", "iniciando"):
            return self.estado_dict()
        self._mudar_estado("iniciando", None)
        try:
            await asyncio.to_thread(self._iniciar_sincrono, forcar, dispositivo)
        except ErroSDR as e:
            await asyncio.to_thread(self._parar_sincrono)
            self._mudar_estado("parado", e.mensagem)
            raise
        except Exception:
            await asyncio.to_thread(self._parar_sincrono)
            self._mudar_estado("parado", None)
            raise
        if self.estado == "iniciando":
            self._mudar_estado("rodando", None)
        return self.estado_dict()

    async def parar(self) -> dict[str, Any]:
        await asyncio.to_thread(self._parar_sincrono)
        self._mudar_estado("parado", None)
        return self.estado_dict()

    def encerrar(self) -> None:
        self._encerrar.set()
        self._parar_sincrono()
        self._tique_thread.join(timeout=3.0)

    @abstractmethod
    def _iniciar_sincrono(self, forcar: bool, dispositivo: str | None) -> None: ...

    def _parar_sincrono(self) -> None:
        with self._trava:
            concessao, self._concessao = self._concessao, None
        if concessao is not None:
            concessao.liberar()

    def _adquirir(self, forcar: bool, preferencia: str, frequencia_hz: int, taxa: int) -> Concessao:
        concessao = self._ger.adquirir(
            self.consumidor,
            self.nome,
            PRIORIDADE_INTERATIVA,
            preferencia,
            frequencia_hz,
            taxa,
            forcar,
            self._ao_revogar,
            self._ao_erro_dongle,
            self._ao_reconectar,
        )
        with self._trava:
            self._concessao = concessao
        return concessao

    # ---------------------------------------------------------------- callbacks do gerenciador
    def _ao_revogar(self, motivo: str) -> None:
        def parar() -> None:
            with self._trava:
                self._concessao = None
            self._parar_sincrono()
            self._mudar_estado("parado", motivo)

        threading.Thread(target=parar, name=f"revogar-{self.consumidor}", daemon=True).start()

    def _ao_erro_dongle(self, erro: ErroSDR) -> None:
        self.mensagem = f"{erro.mensagem} Tentando reconectar…"
        self.transmissor.enviar(self.estado_dict())

    def _ao_reconectar(self) -> None:
        self.mensagem = None
        self.transmissor.enviar(self.estado_dict())

    # ---------------------------------------------------------------- tarefa periódica
    def _laco_tique(self) -> None:
        while not self._encerrar.wait(self.intervalo_tique):
            try:
                self.tique()
            except Exception:
                log.exception("Erro na tarefa periódica de %s", self.nome)

    def tique(self) -> None:
        """Chamado a cada segundo (limpeza, histórico, envio do quadro geral)."""


class ServicoDecodificadorExterno(ServicoAba):
    """Aba alimentada por um programa externo que lê o dongle via rtl_tcp."""

    id_programa = ""

    def __init__(
        self,
        config: ArmazemConfig,
        gerenciador: GerenciadorDispositivos,
        eventos: BarramentoEventos,
        decodificadores: GestorDecodificadores,
    ) -> None:
        super().__init__(config, gerenciador, eventos)
        self._decodificadores = decodificadores
        self._servidor: ServidorRtlTcp | None = None
        self.processo = ProcessoGerenciado(
            programa(self.id_programa).nome, self._ao_linha, self._ao_mudar_processo
        )
        self.linhas_dados = 0
        self.linhas_invalidas = 0

    @abstractmethod
    def sintonia_inicial(self) -> tuple[int, int]:
        """(frequência central em Hz, taxa de amostragem) que o decodificador vai pedir."""

    @abstractmethod
    def montar_comando(self, executavel: Path, porta: int) -> list[str]: ...

    @abstractmethod
    def tratar_json(self, dados: dict[str, Any]) -> None: ...

    def preferencia_dispositivo(self) -> str:
        return "auto"

    def estado_extra(self) -> dict[str, Any]:
        servidor = self._servidor
        return {
            "decodificador": {
                "id": self.id_programa,
                "nome": programa(self.id_programa).nome,
                **self.processo.situacao(),
                "linhas_dados": self.linhas_dados,
                "rtl_tcp": servidor.situacao() if servidor else None,
            }
        }

    def _iniciar_sincrono(self, forcar: bool, dispositivo: str | None) -> None:
        executavel = self._decodificadores.executavel(self.id_programa)
        frequencia, taxa = self.sintonia_inicial()
        concessao = self._adquirir(
            forcar, dispositivo or self.preferencia_dispositivo(), frequencia, taxa
        )
        servidor = ServidorRtlTcp(concessao, self.id_programa, self.processo.anotar)
        porta = servidor.iniciar()
        with self._trava:
            self._servidor = servidor
        comando = self.montar_comando(executavel, porta)
        comando += self._decodificadores.argumentos_extras(self.id_programa)
        self.linhas_dados = 0
        self.processo.iniciar(comando, pasta=executavel.parent)

    def _parar_sincrono(self) -> None:
        self.processo.parar()
        with self._trava:
            servidor, self._servidor = self._servidor, None
        if servidor is not None:
            servidor.parar()
        super()._parar_sincrono()

    def _ao_mudar_processo(self) -> None:
        p = self.processo
        if p.estado == "falhou":
            mensagem = p.mensagem or "o decodificador parou"

            def desligar() -> None:
                self._parar_sincrono()
                self._mudar_estado("erro", mensagem)
                self._eventos.avisar(f"{self.nome}: {mensagem}", "erro")

            threading.Thread(target=desligar, name=f"falha-{self.consumidor}", daemon=True).start()
        elif self.estado in ("rodando", "iniciando"):
            self.mensagem = p.mensagem
            self.transmissor.enviar(self.estado_dict())

    def _ao_linha(self, linha: str) -> bool:
        if not linha.startswith("{"):
            return False
        try:
            dados = json.loads(linha)
        except ValueError:
            self.linhas_invalidas += 1
            return False
        if not isinstance(dados, dict):
            return False
        self.linhas_dados += 1
        self.tratar_json(dados)
        return True


async def servir_websocket(websocket: WebSocket, servico: ServicoAba) -> None:
    """Laço padrão do WebSocket de uma aba: envia o que o serviço transmitir e
    repassa os comandos JSON do cliente para ``servico.comando``."""
    await websocket.accept()
    fila = servico.transmissor.adicionar()
    for mensagem in servico.mensagens_iniciais():
        colocar(fila, para_json(mensagem))

    async def enviar() -> None:
        while True:
            await websocket.send_text(await fila.get())

    tarefa = asyncio.create_task(enviar())
    try:
        while True:
            texto = await websocket.receive_text()
            try:
                dados = json.loads(texto)
            except ValueError:
                continue
            if not isinstance(dados, dict):
                continue
            try:
                await servico.comando(dados)
            except ErroSDR as e:
                colocar(fila, para_json({"tipo": "erro", "erro": e.como_dict()}))
            except (KeyError, TypeError, ValueError):
                erro = ErroSDR("PARAMETRO_INVALIDO", campo=str(dados.get("cmd")))
                colocar(fila, para_json({"tipo": "erro", "erro": erro.como_dict()}))
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        tarefa.cancel()
        servico.transmissor.remover(fila)
