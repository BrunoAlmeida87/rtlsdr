"""Rotas da aba Configurações: dongles, configuração geral e acesso remoto."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ...api.dependencias import contexto, exigir_local
from ...config import TAXAS_AMOSTRAGEM
from ...contexto import Contexto
from ...erros import ErroSDR
from ...seguranca import gerar_hash_senha

rotas = APIRouter()

# Partes da configuração que não podem ser alteradas pelo PATCH genérico.
# "decodificadores" define o que é executado: só pela rota própria, no computador.
CHAVES_PROTEGIDAS = {"versao", "acesso_remoto", "decodificadores"}


# ------------------------------------------------------------------------ dispositivos
@rotas.get("/api/dispositivos")
async def listar_dispositivos(
    atualizar: bool = True, redescobrir: bool = False, ctx: Contexto = Depends(contexto)
) -> dict:
    dispositivos = await asyncio.to_thread(ctx.gerenciador.listar, atualizar, redescobrir)
    cfg = ctx.config.obter()
    return {
        "dispositivos": dispositivos,
        "drivers": ctx.gerenciador.estado_drivers(),
        "padrao": cfg.dispositivo_padrao,
        "taxas": list(TAXAS_AMOSTRAGEM),
        "config": {d["id"]: cfg.dongle(d["id"]).model_dump() for d in dispositivos},
    }


@rotas.post("/api/dispositivos/{dispositivo_id}/testar")
async def testar_dispositivo(dispositivo_id: str, ctx: Contexto = Depends(contexto)) -> dict:
    return await asyncio.to_thread(ctx.gerenciador.testar, dispositivo_id)


class BiasTee(BaseModel):
    ligado: bool


@rotas.post("/api/dispositivos/{dispositivo_id}/bias-tee")
async def bias_tee(dispositivo_id: str, dados: BiasTee, ctx: Contexto = Depends(contexto)) -> dict:
    await asyncio.to_thread(ctx.gerenciador.definir_bias_tee, dispositivo_id, dados.ligado)
    return {"ligado": dados.ligado}


# ------------------------------------------------------------------------ configuração
@rotas.get("/api/config")
def obter_config(ctx: Contexto = Depends(contexto)) -> dict:
    return ctx.config.obter().para_interface()


@rotas.patch("/api/config")
async def alterar_config(mudancas: dict[str, Any], ctx: Contexto = Depends(contexto)) -> dict:
    proibidas = CHAVES_PROTEGIDAS & set(mudancas)
    if proibidas:
        raise ErroSDR(
            "CONFIG_INVALIDA",
            detalhe=f"use a tela própria para '{', '.join(sorted(proibidas))}'",
        )
    sensores = mudancas.get("sensores")
    if isinstance(sensores, dict) and not sensores.get("mqtt_senha"):
        # A interface nunca recebe a senha do MQTT; vazio = manter a atual.
        sensores.pop("mqtt_senha", None)
    for id_dongle, valores in (mudancas.get("dongles") or {}).items():
        taxa = (valores or {}).get("taxa_amostragem")
        if taxa is not None and taxa not in TAXAS_AMOSTRAGEM:
            raise ErroSDR("TAXA_INVALIDA", taxa=f"{taxa} ({id_dongle})")
    nova = ctx.config.atualizar(mudancas)
    if "dongles" in mudancas:
        await asyncio.to_thread(ctx.gerenciador.reaplicar_config)
    ctx.eventos.publicar("config")
    return nova.para_interface()


# ------------------------------------------------------------------------ acesso remoto
class NovaSenha(BaseModel):
    senha: str = Field(min_length=1, max_length=200)


class AcessoRemoto(BaseModel):
    ativo: bool
    exigir_senha_local: bool | None = None


@rotas.post("/api/acesso-remoto/senha", dependencies=[Depends(exigir_local)])
def definir_senha(dados: NovaSenha, ctx: Contexto = Depends(contexto)) -> dict:
    hash_senha = gerar_hash_senha(dados.senha)
    ctx.config.modificar(lambda c: setattr(c.acesso_remoto, "senha_hash", hash_senha))
    ctx.eventos.avisar("Senha de acesso remoto definida.", "info")
    return {"senha_definida": True}


@rotas.put("/api/acesso-remoto", dependencies=[Depends(exigir_local)])
def alterar_acesso_remoto(dados: AcessoRemoto, ctx: Contexto = Depends(contexto)) -> dict:
    atual = ctx.config.obter().acesso_remoto
    if dados.ativo and not atual.senha_hash:
        raise ErroSDR("SENHA_NAO_DEFINIDA")

    def aplicar(c: Any) -> None:
        c.acesso_remoto.ativo = dados.ativo
        if dados.exigir_senha_local is not None:
            c.acesso_remoto.exigir_senha_local = dados.exigir_senha_local

    ctx.config.modificar(aplicar)
    reiniciar = dados.ativo != atual.ativo
    if reiniciar and ctx.reiniciar_servidor is not None:
        asyncio.get_event_loop().call_later(0.5, ctx.reiniciar_servidor)
    mensagem = (
        "Acesso pela rede ativado. Use o endereço mostrado em Configurações no celular."
        if dados.ativo
        else "Acesso pela rede desativado."
    )
    ctx.eventos.avisar(mensagem, "info")
    return {"ativo": dados.ativo, "reiniciando": reiniciar}
