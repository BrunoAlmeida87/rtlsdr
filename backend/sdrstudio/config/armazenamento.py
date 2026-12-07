"""Persistência da configuração em JSON: gravação atômica, cópia de segurança e migrações."""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from ..erros import ErroSDR
from .modelos import VERSAO_CONFIG, Configuracao

log = logging.getLogger(__name__)

# Migrações: versão de origem → função que transforma o dicionário para a versão seguinte.
# Exemplo para o futuro:  MIGRACOES[1] = _migrar_1_para_2
MIGRACOES: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {}


def migrar(dados: dict[str, Any]) -> dict[str, Any]:
    versao = int(dados.get("versao", 1))
    while versao < VERSAO_CONFIG:
        func = MIGRACOES.get(versao)
        if func is None:
            raise ValueError(f"sem migração da versão {versao}")
        dados = func(dados)
        versao += 1
        dados["versao"] = versao
    return dados


def _mesclar(base: dict[str, Any], mudancas: dict[str, Any]) -> dict[str, Any]:
    """Mescla dicionários recursivamente (``mudancas`` vence)."""
    resultado = dict(base)
    for chave, valor in mudancas.items():
        if isinstance(valor, dict) and isinstance(resultado.get(chave), dict):
            resultado[chave] = _mesclar(resultado[chave], valor)
        else:
            resultado[chave] = valor
    return resultado


def _traduzir_validacao(erro: ValidationError) -> str:
    partes = []
    for e in erro.errors()[:3]:
        campo = ".".join(str(p) for p in e.get("loc", ()))
        partes.append(f"campo '{campo}'")
    return ", ".join(partes) or "valor inválido"


class ArmazemConfig:
    """Guarda a configuração em memória e no disco, com notificação de mudanças."""

    def __init__(self, arquivo: Path | None) -> None:
        self._arquivo = arquivo
        self._trava = threading.RLock()
        self._ouvintes: list[Callable[[Configuracao], None]] = []
        self.aviso_carga: str | None = None
        self._config = self._carregar()

    # ------------------------------------------------------------------ leitura
    def obter(self) -> Configuracao:
        with self._trava:
            return self._config.model_copy(deep=True)

    # ------------------------------------------------------------------ escrita
    def atualizar(self, mudancas: dict[str, Any]) -> Configuracao:
        """Aplica um dicionário parcial (mesclado), valida e grava."""
        with self._trava:
            dados = _mesclar(self._config.model_dump(), mudancas)
            try:
                nova = Configuracao.model_validate(dados)
            except ValidationError as e:
                raise ErroSDR("CONFIG_INVALIDA", detalhe=_traduzir_validacao(e)) from e
            self._config = nova
            self._gravar()
            copia = nova.model_copy(deep=True)
        self._notificar(copia)
        return copia

    def modificar(self, func: Callable[[Configuracao], None]) -> Configuracao:
        """Modifica a configuração com uma função (validação por atribuição)."""
        with self._trava:
            trabalho = self._config.model_copy(deep=True)
            try:
                func(trabalho)
                nova = Configuracao.model_validate(trabalho.model_dump())
            except ValidationError as e:
                raise ErroSDR("CONFIG_INVALIDA", detalhe=_traduzir_validacao(e)) from e
            self._config = nova
            self._gravar()
            copia = nova.model_copy(deep=True)
        self._notificar(copia)
        return copia

    def ao_mudar(self, ouvinte: Callable[[Configuracao], None]) -> None:
        self._ouvintes.append(ouvinte)

    # ------------------------------------------------------------------ interno
    def _notificar(self, config: Configuracao) -> None:
        for ouvinte in list(self._ouvintes):
            try:
                ouvinte(config)
            except Exception:
                log.exception("Erro ao notificar mudança de configuração")

    def _carregar(self) -> Configuracao:
        if self._arquivo is None or not self._arquivo.exists():
            return Configuracao()
        try:
            return self._ler(self._arquivo)
        except Exception as e:
            log.error("Configuração corrompida (%s): %s", self._arquivo, e)
            carimbo = time.strftime("%Y%m%d-%H%M%S")
            corrompido = self._arquivo.with_name(f"config.corrompido-{carimbo}.json")
            try:
                os.replace(self._arquivo, corrompido)
            except OSError:
                pass
            reserva = self._arquivo.with_suffix(".json.bak")
            if reserva.exists():
                try:
                    config = self._ler(reserva)
                    self.aviso_carga = (
                        "O arquivo de configuração estava corrompido; restauramos a cópia de "
                        f"segurança. O arquivo danificado foi guardado como {corrompido.name}."
                    )
                    return config
                except Exception:
                    log.error("Cópia de segurança da configuração também está ilegível")
            self.aviso_carga = (
                "O arquivo de configuração estava corrompido e foi substituído pelos valores "
                f"padrão. O arquivo danificado foi guardado como {corrompido.name}."
            )
            return Configuracao()

    @staticmethod
    def _ler(arquivo: Path) -> Configuracao:
        with arquivo.open("r", encoding="utf-8") as f:
            dados = json.load(f)
        if not isinstance(dados, dict):
            raise ValueError("formato inesperado")
        return Configuracao.model_validate(migrar(dados))

    def _gravar(self) -> None:
        if self._arquivo is None:
            return
        self._arquivo.parent.mkdir(parents=True, exist_ok=True)
        temporario = self._arquivo.with_suffix(".json.tmp")
        conteudo = json.dumps(self._config.model_dump(), ensure_ascii=False, indent=2)
        with temporario.open("w", encoding="utf-8") as f:
            f.write(conteudo)
            f.flush()
            os.fsync(f.fileno())
        if self._arquivo.exists():
            try:
                os.replace(self._arquivo, self._arquivo.with_suffix(".json.bak"))
            except OSError:
                log.warning("Não foi possível criar a cópia de segurança da configuração")
        os.replace(temporario, self._arquivo)
