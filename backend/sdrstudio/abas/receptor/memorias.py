"""Memória de canais / favoritos do Receptor (guardada no SQLite)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from ...armazenamento.banco import Banco
from ...config import FREQ_MAX_HZ, FREQ_MIN_HZ
from ...config.modelos import Modo
from ...erros import ErroSDR


class NovaMemoria(BaseModel):
    nome: str = Field(min_length=1, max_length=60)
    frequencia_hz: int = Field(ge=FREQ_MIN_HZ, le=FREQ_MAX_HZ)
    modo: Modo
    largura_hz: int = Field(ge=100, le=300_000)
    grupo: str = Field(default="", max_length=40)
    favorito: bool = False


class AlteracaoMemoria(BaseModel):
    nome: str | None = Field(default=None, min_length=1, max_length=60)
    frequencia_hz: int | None = Field(default=None, ge=FREQ_MIN_HZ, le=FREQ_MAX_HZ)
    modo: Modo | None = None
    largura_hz: int | None = Field(default=None, ge=100, le=300_000)
    grupo: str | None = Field(default=None, max_length=40)
    favorito: bool | None = None


class Memorias:
    def __init__(self, banco: Banco) -> None:
        self._banco = banco

    def listar(self) -> list[dict]:
        linhas = self._banco.consultar(
            "SELECT * FROM memorias ORDER BY favorito DESC, grupo, frequencia_hz"
        )
        for linha in linhas:
            linha["favorito"] = bool(linha["favorito"])
        return linhas

    def obter(self, id_memoria: int) -> dict:
        linhas = self._banco.consultar("SELECT * FROM memorias WHERE id = ?", (id_memoria,))
        if not linhas:
            raise ErroSDR("NAO_ENCONTRADO", objeto="Canal da memória")
        linhas[0]["favorito"] = bool(linhas[0]["favorito"])
        return linhas[0]

    def criar(self, nova: NovaMemoria) -> dict:
        novo_id = self._banco.executar(
            "INSERT INTO memorias (nome, frequencia_hz, modo, largura_hz, grupo, favorito) VALUES (?, ?, ?, ?, ?, ?)",
            (
                nova.nome.strip(),
                nova.frequencia_hz,
                nova.modo,
                nova.largura_hz,
                nova.grupo.strip(),
                int(nova.favorito),
            ),
        )
        return self.obter(novo_id)

    def alterar(self, id_memoria: int, alteracao: AlteracaoMemoria) -> dict:
        self.obter(id_memoria)
        campos = alteracao.model_dump(exclude_none=True)
        if campos:
            if "favorito" in campos:
                campos["favorito"] = int(campos["favorito"])
            atribuicoes = ", ".join(f"{c} = ?" for c in campos)
            self._banco.executar(
                f"UPDATE memorias SET {atribuicoes} WHERE id = ?", (*campos.values(), id_memoria)
            )
        return self.obter(id_memoria)

    def remover(self, id_memoria: int) -> None:
        self.obter(id_memoria)
        self._banco.executar("DELETE FROM memorias WHERE id = ?", (id_memoria,))
