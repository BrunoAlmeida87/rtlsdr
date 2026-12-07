"""Banco SQLite do programa (memórias de canais; nas próximas fases, históricos)."""

from __future__ import annotations

import logging
import sqlite3
import threading
from collections.abc import Iterable
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

# Cada item é a migração para a versão (índice + 1). Nunca altere uma migração já publicada.
MIGRACOES: list[str] = [
    """
    CREATE TABLE memorias (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        frequencia_hz INTEGER NOT NULL,
        modo TEXT NOT NULL,
        largura_hz INTEGER NOT NULL,
        grupo TEXT NOT NULL DEFAULT '',
        favorito INTEGER NOT NULL DEFAULT 0,
        criado_em TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE INDEX memorias_frequencia ON memorias(frequencia_hz);
    """,
]


class Banco:
    def __init__(self, arquivo: Path | None) -> None:
        caminho = ":memory:" if arquivo is None else str(arquivo)
        if arquivo is not None:
            arquivo.parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(caminho, check_same_thread=False, isolation_level=None)
        self._con.row_factory = sqlite3.Row
        self._trava = threading.RLock()
        with self._trava:
            if arquivo is not None:
                self._con.execute("PRAGMA journal_mode=WAL")
            self._con.execute("PRAGMA foreign_keys=ON")
            self._migrar()

    def _migrar(self) -> None:
        versao = int(self._con.execute("PRAGMA user_version").fetchone()[0])
        for numero, sql in enumerate(MIGRACOES, start=1):
            if numero <= versao:
                continue
            log.info("Atualizando banco de dados para a versão %d", numero)
            self._con.execute("BEGIN")
            try:
                # executescript faria COMMIT implícito; executamos comando a comando na transação.
                for comando in _comandos(sql):
                    self._con.execute(comando)
                self._con.execute(f"PRAGMA user_version = {numero}")
                self._con.execute("COMMIT")
            except Exception:
                self._con.execute("ROLLBACK")
                raise

    def consultar(self, sql: str, parametros: Iterable[Any] = ()) -> list[dict[str, Any]]:
        with self._trava:
            return [dict(linha) for linha in self._con.execute(sql, tuple(parametros)).fetchall()]

    def executar(self, sql: str, parametros: Iterable[Any] = ()) -> int:
        """Executa e devolve o id da última linha inserida (ou linhas afetadas)."""
        with self._trava:
            cur = self._con.execute(sql, tuple(parametros))
            return int(cur.lastrowid or cur.rowcount)

    def fechar(self) -> None:
        with self._trava:
            self._con.close()


def _comandos(script: str) -> list[str]:
    return [c.strip() for c in script.split(";") if c.strip()]
