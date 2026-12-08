"""Modelos de pedido usados pelas rotas de várias abas."""

from __future__ import annotations

from pydantic import BaseModel


class PedidoInicio(BaseModel):
    forcar: bool = False
    dispositivo: str | None = None
