"""Acesso ao contexto a partir das rotas."""

from __future__ import annotations

from fastapi import Request, WebSocket

from ..contexto import Contexto
from ..erros import ErroSDR
from ..seguranca import eh_local


def contexto(request: Request) -> Contexto:
    return request.app.state.contexto


def contexto_ws(websocket: WebSocket) -> Contexto:
    return websocket.app.state.contexto


def exigir_local(request: Request) -> None:
    """Algumas ações (senha, acesso remoto) só podem ser feitas no próprio computador."""
    cliente = request.client.host if request.client else None
    if not eh_local(cliente):
        raise ErroSDR("SOMENTE_LOCAL")
