"""Rotas da aba Sensores."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, WebSocket
from pydantic import BaseModel, Field

from ...api.dependencias import contexto, contexto_ws
from ...contexto import Contexto
from ..comum import servir_websocket
from ..rotas_comuns import PedidoInicio

rotas = APIRouter()


@rotas.post("/api/sensores/iniciar")
async def iniciar(pedido: PedidoInicio, ctx: Contexto = Depends(contexto)) -> dict:
    return await ctx.sensores.iniciar(pedido.forcar, pedido.dispositivo)


@rotas.post("/api/sensores/parar")
async def parar(ctx: Contexto = Depends(contexto)) -> dict:
    return await ctx.sensores.parar()


@rotas.get("/api/sensores/estado")
def estado(ctx: Contexto = Depends(contexto)) -> dict:
    return ctx.sensores.estado_dict()


@rotas.get("/api/sensores/registro")
def registro(ctx: Contexto = Depends(contexto)) -> dict:
    """Últimas mensagens do rtl_433 (para diagnóstico)."""
    return {"linhas": ctx.sensores.processo.registro()}


@rotas.get("/api/sensores")
async def listar(ctx: Contexto = Depends(contexto)) -> dict:
    return {"sensores": await asyncio.to_thread(ctx.sensores.listar)}


@rotas.get("/api/sensores/{sensor:path}/leituras")
async def leituras(sensor: str, horas: float = 24.0, ctx: Contexto = Depends(contexto)) -> dict:
    horas = max(0.25, min(horas, 24.0 * 365))
    return {
        "sensor": sensor,
        "leituras": await asyncio.to_thread(ctx.sensores.leituras, sensor, horas),
    }


class AlteracaoSensor(BaseModel):
    apelido: str | None = Field(default=None, max_length=60)
    oculto: bool | None = None


@rotas.patch("/api/sensores/{sensor:path}")
async def alterar(sensor: str, dados: AlteracaoSensor, ctx: Contexto = Depends(contexto)) -> dict:
    return await asyncio.to_thread(ctx.sensores.alterar, sensor, dados.apelido, dados.oculto)


@rotas.delete("/api/sensores/{sensor:path}", status_code=204)
async def remover(sensor: str, ctx: Contexto = Depends(contexto)) -> None:
    await asyncio.to_thread(ctx.sensores.remover, sensor)


@rotas.websocket("/ws/sensores")
async def ws_sensores(websocket: WebSocket) -> None:
    await servir_websocket(websocket, contexto_ws(websocket).sensores)
