"""Barramento de eventos: qualquer thread publica, os WebSockets da interface recebem."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from typing import Any

log = logging.getLogger(__name__)


class BarramentoEventos:
    def __init__(self, historico: int = 50) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._filas: set[asyncio.Queue[dict[str, Any]]] = set()
        self._historico: deque[dict[str, Any]] = deque(maxlen=historico)

    def vincular_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def publicar(self, tipo: str, **dados: Any) -> None:
        """Pode ser chamado de qualquer thread."""
        evento = {"tipo": tipo, "instante": time.time(), **dados}
        if tipo == "aviso":
            self._historico.append(evento)
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        try:
            loop.call_soon_threadsafe(self._distribuir, evento)
        except RuntimeError:
            pass  # loop encerrando

    def avisar(self, mensagem: str, nivel: str = "info", **extra: Any) -> None:
        """Atalho para notificações exibidas na interface (info / aviso / erro)."""
        getattr(log, {"erro": "error", "aviso": "warning"}.get(nivel, "info"))(mensagem)
        self.publicar("aviso", nivel=nivel, mensagem=mensagem, **extra)

    def _distribuir(self, evento: dict[str, Any]) -> None:
        for fila in list(self._filas):
            if fila.full():
                try:
                    fila.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            fila.put_nowait(evento)

    def assinar(self) -> asyncio.Queue[dict[str, Any]]:
        fila: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        self._filas.add(fila)
        return fila

    def cancelar(self, fila: asyncio.Queue[dict[str, Any]]) -> None:
        self._filas.discard(fila)

    def avisos_recentes(self) -> list[dict[str, Any]]:
        return list(self._historico)
