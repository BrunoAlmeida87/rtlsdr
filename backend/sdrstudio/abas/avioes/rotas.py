"""Rotas da aba Aviões."""

from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, Depends, WebSocket

from ...api.dependencias import contexto, contexto_ws
from ...contexto import Contexto
from ..comum import servir_websocket
from ..rotas_comuns import PedidoInicio

rotas = APIRouter()


@rotas.post("/api/avioes/iniciar")
async def iniciar(pedido: PedidoInicio, ctx: Contexto = Depends(contexto)) -> dict:
    return await ctx.avioes.iniciar(pedido.forcar, pedido.dispositivo)


@rotas.post("/api/avioes/parar")
async def parar(ctx: Contexto = Depends(contexto)) -> dict:
    return await ctx.avioes.parar()


@rotas.get("/api/avioes/estado")
def estado(ctx: Contexto = Depends(contexto)) -> dict:
    return ctx.avioes.estado_dict()


@rotas.get("/api/avioes/agora")
def agora(ctx: Contexto = Depends(contexto)) -> dict:
    """Aviões vistos agora (mesmo conteúdo do quadro do WebSocket)."""
    return ctx.avioes._quadro()


@rotas.get("/api/avioes/historico")
async def historico(horas: float = 24.0, ctx: Contexto = Depends(contexto)) -> dict:
    horas = max(1.0, min(horas, 24.0 * 365))
    return {"avioes": await asyncio.to_thread(ctx.avioes.historico.vistos, horas)}


@rotas.get("/api/avioes/historico/{icao}")
async def historico_aviao(
    icao: str,
    desde: float | None = None,
    ate: float | None = None,
    ctx: Contexto = Depends(contexto),
) -> dict:
    ate = ate or time.time()
    desde = desde or ate - 86400
    posicoes = await asyncio.to_thread(ctx.avioes.historico.posicoes, icao, desde, ate)
    return {"icao": icao.upper(), "posicoes": posicoes}


@rotas.get("/api/avioes/estatisticas")
async def estatisticas(ctx: Contexto = Depends(contexto)) -> dict:
    h = ctx.avioes.historico
    por_dia, por_hora, alcance = await asyncio.gather(
        asyncio.to_thread(h.contagem_por_dia, 30),
        asyncio.to_thread(h.contagem_por_hora, 24),
        asyncio.to_thread(h.alcance),
    )
    estacao = ctx.avioes.estacao()
    return {
        "por_dia": por_dia,
        "por_hora": por_hora,
        "alcance": alcance,
        "alcance_sessao": [round(d, 1) for d in ctx.avioes.rastreador.alcance],
        "estacao": {"lat": estacao[0], "lon": estacao[1]} if estacao else None,
        "agora": ctx.avioes.rastreador.estatisticas(),
    }


@rotas.delete("/api/avioes/alcance", status_code=204)
async def zerar_alcance(ctx: Contexto = Depends(contexto)) -> None:
    await asyncio.to_thread(ctx.avioes.zerar_alcance)


@rotas.websocket("/ws/avioes")
async def ws_avioes(websocket: WebSocket) -> None:
    await servir_websocket(websocket, contexto_ws(websocket).avioes)
