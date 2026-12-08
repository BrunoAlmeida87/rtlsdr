"""Rotas do assistente de decodificadores (Configurações › Decodificadores)."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ..api.dependencias import contexto, exigir_local
from ..contexto import Contexto
from ..erros import ErroSDR

rotas = APIRouter()


@rotas.get("/api/decodificadores")
async def listar(ctx: Contexto = Depends(contexto)) -> dict:
    # Descobrir a versão roda o programa: fora do loop do servidor.
    return await asyncio.to_thread(ctx.decodificadores.listar)


@rotas.post("/api/decodificadores/verificar")
async def verificar(ctx: Contexto = Depends(contexto)) -> dict:
    ctx.decodificadores.localizador.esquecer()
    return await asyncio.to_thread(ctx.decodificadores.listar)


class Confirmacao(BaseModel):
    confirmar: bool = False


@rotas.post("/api/decodificadores/{id_programa}/instalar", dependencies=[Depends(exigir_local)])
def instalar(id_programa: str, dados: Confirmacao, ctx: Contexto = Depends(contexto)) -> dict:
    if not dados.confirmar:
        raise ErroSDR("CONFIRMACAO_NECESSARIA")
    return ctx.decodificadores.instalar(id_programa)


class Ajuste(BaseModel):
    caminho: str = Field(default="", max_length=500)
    argumentos_extras: str = Field(default="", max_length=500)


@rotas.put("/api/decodificadores/{id_programa}", dependencies=[Depends(exigir_local)])
async def ajustar(id_programa: str, dados: Ajuste, ctx: Contexto = Depends(contexto)) -> dict:
    return await asyncio.to_thread(
        ctx.decodificadores.definir, id_programa, dados.caminho, dados.argumentos_extras
    )
