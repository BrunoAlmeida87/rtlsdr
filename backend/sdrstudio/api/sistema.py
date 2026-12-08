"""Rotas gerais: informações do sistema, logs, sessão e eventos."""

from __future__ import annotations

import asyncio
import platform

from fastapi import APIRouter, Depends, Request, Response, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from .. import NOME_APP, __version__
from ..contexto import Contexto
from ..erros import ErroSDR
from ..logs import memoria_log
from ..seguranca import DURACAO_SESSAO_S, NOME_COOKIE, eh_local, enderecos_rede_local
from .dependencias import contexto, contexto_ws

rotas = APIRouter()


@rotas.get("/api/sistema")
def sistema(request: Request, ctx: Contexto = Depends(contexto)) -> dict:
    cfg = ctx.config.obter()
    porta = request.url.port or cfg.servidor.porta
    return {
        "nome": NOME_APP,
        "versao": __version__,
        "simulador": ctx.simulador,
        "plataforma": platform.system(),
        "local": eh_local(request.client.host if request.client else None),
        "acesso_remoto": cfg.acesso_remoto.ativo,
        "enderecos_rede": [f"http://{ip}:{porta}" for ip in enderecos_rede_local()]
        if cfg.acesso_remoto.ativo
        else [],
        "arquivo_log": str(ctx.arquivo_log) if ctx.arquivo_log else None,
        "pasta_dados": str(ctx.caminhos.dados) if ctx.caminhos else None,
        "drivers": ctx.gerenciador.estado_drivers(),
        "avisos": ctx.eventos.avisos_recentes()[-10:],
    }


@rotas.get("/api/abas")
def abas(ctx: Contexto = Depends(contexto)) -> dict:
    """Situação das abas que trabalham em segundo plano (para o cabeçalho da interface)."""
    saida: dict[str, dict] = {}
    for servico in ctx.servicos_abas:
        e = servico.estado_dict()
        saida[servico.consumidor] = {
            "estado": e["estado"],
            "mensagem": e["mensagem"],
            "dispositivo": e["dispositivo"],
        }
    return {"abas": saida}


@rotas.get("/api/logs")
def logs(n: int = 200) -> dict:
    return {"linhas": memoria_log.ultimas(max(1, min(n, 500)))}


# ------------------------------------------------------------------------ sessão
class Entrada(BaseModel):
    senha: str = Field(min_length=1, max_length=200)


@rotas.get("/api/sessao")
def sessao(request: Request, ctx: Contexto = Depends(contexto)) -> dict:
    cfg = ctx.config.obter().acesso_remoto
    local = eh_local(request.client.host if request.client else None)
    requer = (not local) or cfg.exigir_senha_local
    autenticado = (not requer) or ctx.seguranca.sessao_valida(
        request.cookies.get(NOME_COOKIE), cfg.senha_hash
    )
    return {"autenticado": autenticado, "requer_senha": requer, "local": local}


@rotas.post("/api/sessao/entrar")
def entrar(
    dados: Entrada, request: Request, response: Response, ctx: Contexto = Depends(contexto)
) -> dict:
    from ..seguranca import verificar_senha

    ip = request.client.host if request.client else "?"
    ctx.seguranca.verificar_bloqueio(ip)
    cfg = ctx.config.obter().acesso_remoto
    if not cfg.senha_hash:
        raise ErroSDR("SENHA_NAO_DEFINIDA")
    if not verificar_senha(dados.senha, cfg.senha_hash):
        ctx.seguranca.registrar_falha(ip)
        raise ErroSDR("SENHA_INCORRETA")
    ctx.seguranca.limpar_falhas(ip)
    token = ctx.seguranca.criar_sessao(cfg.senha_hash)
    response.set_cookie(
        NOME_COOKIE,
        token,
        max_age=DURACAO_SESSAO_S,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )
    return {"autenticado": True}


@rotas.post("/api/sessao/sair")
def sair(response: Response) -> dict:
    response.delete_cookie(NOME_COOKIE)
    return {"autenticado": False}


# ------------------------------------------------------------------------ eventos
@rotas.websocket("/ws/eventos")
async def ws_eventos(websocket: WebSocket) -> None:
    ctx = contexto_ws(websocket)
    await websocket.accept()
    fila = ctx.eventos.assinar()
    try:
        await websocket.send_json({"tipo": "ola", "versao": __version__})
        while True:
            receber = asyncio.ensure_future(websocket.receive_text())
            obter = asyncio.ensure_future(fila.get())
            feitos, pendentes = await asyncio.wait(
                {receber, obter}, return_when=asyncio.FIRST_COMPLETED
            )
            for p in pendentes:
                p.cancel()
            if receber in feitos:
                receber.result()  # propaga desconexão; mensagens do cliente são ignoradas
            if obter in feitos:
                await websocket.send_json(obter.result())
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        ctx.eventos.cancelar(fila)
