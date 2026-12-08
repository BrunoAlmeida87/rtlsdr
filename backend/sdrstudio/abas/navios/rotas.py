"""Rotas da aba Navios."""

from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, Depends, WebSocket

from ...api.dependencias import contexto, contexto_ws
from ...contexto import Contexto
from ..comum import servir_websocket
from ..rotas_comuns import PedidoInicio

rotas = APIRouter()


@rotas.post("/api/navios/iniciar")
async def iniciar(pedido: PedidoInicio, ctx: Contexto = Depends(contexto)) -> dict:
    return await ctx.navios.iniciar(pedido.forcar, pedido.dispositivo)


@rotas.post("/api/navios/parar")
async def parar(ctx: Contexto = Depends(contexto)) -> dict:
    return await ctx.navios.parar()


@rotas.get("/api/navios/estado")
def estado(ctx: Contexto = Depends(contexto)) -> dict:
    return ctx.navios.estado_dict()


@rotas.get("/api/navios/agora")
def agora(ctx: Contexto = Depends(contexto)) -> dict:
    return ctx.navios._quadro()


@rotas.get("/api/navios/registro")
def registro(ctx: Contexto = Depends(contexto)) -> dict:
    """Últimas mensagens do AIS-catcher (para diagnóstico)."""
    return {"linhas": ctx.navios.processo.registro()}


@rotas.get("/api/navios/historico")
async def historico(horas: float = 24.0, ctx: Contexto = Depends(contexto)) -> dict:
    horas = max(1.0, min(horas, 24.0 * 365))
    return {"navios": await asyncio.to_thread(ctx.navios.historico, horas)}


@rotas.get("/api/navios/historico/{mmsi}")
async def historico_navio(
    mmsi: int,
    desde: float | None = None,
    ate: float | None = None,
    ctx: Contexto = Depends(contexto),
) -> dict:
    ate = ate or time.time()
    desde = desde or ate - 86400
    return {
        "mmsi": mmsi,
        "posicoes": await asyncio.to_thread(ctx.navios.posicoes, mmsi, desde, ate),
    }


@rotas.websocket("/ws/navios")
async def ws_navios(websocket: WebSocket) -> None:
    await servir_websocket(websocket, contexto_ws(websocket).navios)
