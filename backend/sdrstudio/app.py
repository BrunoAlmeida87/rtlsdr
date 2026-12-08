"""Aplicação FastAPI: rotas, tratamento de erros, proteção de acesso e arquivos da interface."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from http.cookies import SimpleCookie
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

from .abas.avioes.rotas import rotas as rotas_avioes
from .abas.configuracoes.rotas import rotas as rotas_configuracoes
from .abas.navios.rotas import rotas as rotas_navios
from .abas.receptor.rotas import rotas as rotas_receptor
from .abas.sensores.rotas import rotas as rotas_sensores
from .api.sistema import rotas as rotas_sistema
from .contexto import Contexto
from .decodificadores.rotas import rotas as rotas_decodificadores
from .erros import ErroSDR
from .seguranca import NOME_COOKIE, eh_local, host_permitido

log = logging.getLogger(__name__)

# Caminhos acessíveis sem senha (a tela de login precisa carregar).
PUBLICOS_PREFIXOS = ("/assets/", "/icones/", "/api/sessao")
PUBLICOS_EXATOS = {
    "/",
    "/index.html",
    "/favicon.svg",
    "/favicon.ico",
    "/manifest.webmanifest",
    "/api/sistema",
}


def localizar_pasta_web() -> Path | None:
    """Pasta com a interface compilada (frontend/dist ou a cópia empacotada)."""
    candidatos = []
    if os.environ.get("SDRSTUDIO_WEB"):
        candidatos.append(Path(os.environ["SDRSTUDIO_WEB"]))
    base_congelada = getattr(sys, "_MEIPASS", None)
    if base_congelada:
        candidatos.append(Path(base_congelada) / "web")
    aqui = Path(__file__).resolve().parent
    candidatos += [aqui / "web", aqui.parents[1] / "frontend" / "dist"]
    for c in candidatos:
        if (c / "index.html").is_file():
            return c
    return None


class ProtecaoAcesso:
    """Middleware ASGI (vale para HTTP e WebSocket)."""

    def __init__(self, app: Any, ctx: Contexto) -> None:
        self.app = app
        self.ctx = ctx

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        cabecalhos = {
            k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])
        }
        remoto = self.ctx.config.obter().acesso_remoto
        cliente = scope.get("client")
        local = eh_local(cliente[0] if cliente else None)
        host = cabecalhos.get("host")

        if not host_permitido(host, remoto.ativo):
            await self._recusar(scope, send, ErroSDR("ORIGEM_RECUSADA"), 4403)
            return
        if scope["type"] == "websocket":
            origem = cabecalhos.get("origin")
            if origem and urlsplit(origem).netloc.lower() != (host or "").lower():
                await self._recusar(scope, send, ErroSDR("ORIGEM_RECUSADA"), 4403)
                return
        if not local and not remoto.ativo:
            await self._recusar(scope, send, ErroSDR("SOMENTE_LOCAL"), 4403)
            return
        if (not local or remoto.exigir_senha_local) and not self._publico(scope["path"]):
            cookie = SimpleCookie(cabecalhos.get("cookie", ""))
            token = cookie[NOME_COOKIE].value if NOME_COOKIE in cookie else None
            if not self.ctx.seguranca.sessao_valida(token, remoto.senha_hash):
                await self._recusar(scope, send, ErroSDR("SENHA_NECESSARIA"), 4401)
                return
        await self.app(scope, receive, send)

    @staticmethod
    def _publico(caminho: str) -> bool:
        return caminho in PUBLICOS_EXATOS or caminho.startswith(PUBLICOS_PREFIXOS)

    @staticmethod
    async def _recusar(scope: dict, send: Any, erro: ErroSDR, codigo_ws: int) -> None:
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": codigo_ws, "reason": erro.codigo})
            return
        corpo = json.dumps({"erro": erro.como_dict()}, ensure_ascii=False).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": erro.status,
                "headers": [(b"content-type", b"application/json; charset=utf-8")],
            }
        )
        await send({"type": "http.response.body", "body": corpo})


def criar_app(ctx: Contexto) -> FastAPI:
    @asynccontextmanager
    async def ciclo(app: FastAPI) -> AsyncIterator[None]:
        loop = asyncio.get_running_loop()
        ctx.eventos.vincular_loop(loop)
        ctx.receptor.vincular_loop(loop)
        for servico in ctx.servicos_abas:
            servico.vincular_loop(loop)
        yield

    app = FastAPI(
        title="SDR Studio", version="0.1.0", lifespan=ciclo, docs_url="/api/docs", redoc_url=None
    )
    app.state.contexto = ctx

    @app.exception_handler(ErroSDR)
    async def tratar_erro_sdr(_: Request, erro: ErroSDR) -> JSONResponse:
        return JSONResponse({"erro": erro.como_dict()}, status_code=erro.status)

    @app.exception_handler(RequestValidationError)
    async def tratar_validacao(_: Request, erro: RequestValidationError) -> JSONResponse:
        campos = [
            ".".join(str(p) for p in e.get("loc", ()) if p not in ("body", "query", "path"))
            for e in erro.errors()
        ]
        e = ErroSDR("PARAMETRO_INVALIDO", campo=", ".join(c for c in campos if c) or "requisição")
        return JSONResponse({"erro": e.como_dict()}, status_code=400)

    @app.exception_handler(Exception)
    async def tratar_inesperado(_: Request, erro: Exception) -> JSONResponse:
        log.exception("Erro inesperado: %s", erro)
        e = ErroSDR("ERRO_INTERNO")
        return JSONResponse({"erro": e.como_dict()}, status_code=500)

    app.include_router(rotas_sistema)
    app.include_router(rotas_configuracoes)
    app.include_router(rotas_receptor)
    app.include_router(rotas_decodificadores)
    app.include_router(rotas_avioes)
    app.include_router(rotas_navios)
    app.include_router(rotas_sensores)

    pasta = ctx.pasta_web if ctx.pasta_web is not None else localizar_pasta_web()

    @app.get("/{caminho:path}", include_in_schema=False)
    async def interface(caminho: str) -> Response:
        if caminho.startswith(("api/", "ws/")):
            erro = ErroSDR("NAO_ENCONTRADO", objeto="Endereço")
            return JSONResponse({"erro": erro.como_dict()}, status_code=404)
        if pasta is None:
            return HTMLResponse(_PAGINA_SEM_INTERFACE, status_code=503)
        alvo = (pasta / caminho).resolve()
        if caminho and alvo.is_file() and alvo.is_relative_to(pasta.resolve()):
            cache = (
                "public, max-age=31536000, immutable"
                if caminho.startswith("assets/")
                else "no-cache"
            )
            return FileResponse(alvo, headers={"Cache-Control": cache})
        return FileResponse(pasta / "index.html", headers={"Cache-Control": "no-cache"})

    app.add_middleware(ProtecaoAcesso, ctx=ctx)
    return app


_PAGINA_SEM_INTERFACE = """<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<title>SDR Studio</title><body style="font-family:sans-serif;max-width:40em;margin:3em auto">
<h1>SDR Studio</h1><p>O servidor está funcionando, mas a interface ainda não foi compilada.</p>
<p>Na pasta <code>frontend</code>, execute <code>npm install</code> e <code>npm run build</code>,
e recarregue esta página.</p></body></html>"""
