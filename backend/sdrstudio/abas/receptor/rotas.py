"""Rotas do Receptor: ligar/desligar, comandos, memórias, faixas e o WebSocket de dados."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from ...api.dependencias import contexto, contexto_ws
from ...contexto import Contexto
from ...erros import ErroSDR
from .bandas import BANDAS, PASSOS_HZ
from .memorias import AlteracaoMemoria, NovaMemoria

rotas = APIRouter()


class PedidoInicio(BaseModel):
    forcar: bool = False
    dispositivo: str | None = None


@rotas.post("/api/receptor/iniciar")
async def iniciar(pedido: PedidoInicio, ctx: Contexto = Depends(contexto)) -> dict:
    return await ctx.receptor.iniciar(pedido.forcar, pedido.dispositivo)


@rotas.post("/api/receptor/parar")
async def parar(ctx: Contexto = Depends(contexto)) -> dict:
    return await ctx.receptor.parar()


@rotas.get("/api/receptor/estado")
def estado(ctx: Contexto = Depends(contexto)) -> dict:
    return ctx.receptor.estado_dict()


@rotas.post("/api/receptor/comando")
async def comando(dados: dict[str, Any], ctx: Contexto = Depends(contexto)) -> dict:
    return await asyncio.to_thread(ctx.receptor.comando, dados)


@rotas.get("/api/receptor/bandas")
def bandas() -> dict:
    return {"bandas": BANDAS, "passos_hz": PASSOS_HZ}


@rotas.get("/api/receptor/memorias")
def listar_memorias(ctx: Contexto = Depends(contexto)) -> dict:
    return {"memorias": ctx.memorias.listar()}


@rotas.post("/api/receptor/memorias", status_code=201)
def criar_memoria(nova: NovaMemoria, ctx: Contexto = Depends(contexto)) -> dict:
    return ctx.memorias.criar(nova)


@rotas.patch("/api/receptor/memorias/{id_memoria}")
def alterar_memoria(
    id_memoria: int, alteracao: AlteracaoMemoria, ctx: Contexto = Depends(contexto)
) -> dict:
    return ctx.memorias.alterar(id_memoria, alteracao)


@rotas.delete("/api/receptor/memorias/{id_memoria}", status_code=204)
def remover_memoria(id_memoria: int, ctx: Contexto = Depends(contexto)) -> None:
    ctx.memorias.remover(id_memoria)


@rotas.websocket("/ws/receptor")
async def ws_receptor(websocket: WebSocket) -> None:
    ctx = contexto_ws(websocket)
    servico = ctx.receptor
    await websocket.accept()
    cliente = servico.adicionar_cliente()

    async def enviar() -> None:
        while True:
            mensagem = await cliente.fila.get()
            if isinstance(mensagem, bytes):
                await websocket.send_bytes(mensagem)
            else:
                await websocket.send_text(mensagem)

    tarefa_envio = asyncio.create_task(enviar())
    try:
        while True:
            texto = await websocket.receive_text()
            try:
                dados = json.loads(texto)
                if not isinstance(dados, dict):
                    raise ValueError
            except ValueError:
                continue
            cmd = dados.get("cmd")
            try:
                if cmd == "vista":
                    inicio = float(dados["inicio_hz"])
                    fim = float(dados["fim_hz"])
                    pontos = int(dados.get("pontos", 1024))
                    if fim > inicio:
                        cliente.vista = (inicio, fim, max(64, min(pontos, 4096)))
                elif cmd == "receber_audio":
                    cliente.audio = bool(dados.get("ativo", True))
                else:
                    await asyncio.to_thread(servico.comando, dados)
            except ErroSDR as e:
                cliente.enviar(
                    json.dumps({"tipo": "erro", "erro": e.como_dict()}, ensure_ascii=False)
                )
            except (KeyError, TypeError, ValueError):
                erro = ErroSDR("PARAMETRO_INVALIDO", campo=str(cmd))
                cliente.enviar(
                    json.dumps({"tipo": "erro", "erro": erro.como_dict()}, ensure_ascii=False)
                )
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        tarefa_envio.cancel()
        servico.remover_cliente(cliente)
