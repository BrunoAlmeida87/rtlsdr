"""Banco SQLite do programa: memórias do receptor e históricos de aviões, navios e sensores."""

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
    # Fase 2: históricos de aviões, navios e sensores.
    """
    CREATE TABLE avioes_vistos (
        icao TEXT NOT NULL,
        dia TEXT NOT NULL,
        primeiro REAL NOT NULL,
        ultimo REAL NOT NULL,
        indicativo TEXT,
        categoria TEXT,
        squawk TEXT,
        pais TEXT,
        altitude_max_ft INTEGER,
        distancia_max_km REAL,
        mensagens INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (icao, dia)
    );
    CREATE INDEX avioes_vistos_ultimo ON avioes_vistos(ultimo);
    CREATE TABLE avioes_posicoes (
        icao TEXT NOT NULL,
        instante REAL NOT NULL,
        lat REAL NOT NULL,
        lon REAL NOT NULL,
        altitude_ft INTEGER,
        velocidade_kt REAL,
        rumo REAL
    );
    CREATE INDEX avioes_posicoes_icao ON avioes_posicoes(icao, instante);
    CREATE INDEX avioes_posicoes_instante ON avioes_posicoes(instante);
    CREATE TABLE avioes_alcance (
        setor INTEGER PRIMARY KEY,
        distancia_km REAL NOT NULL,
        icao TEXT,
        instante REAL NOT NULL
    );
    CREATE TABLE navios (
        mmsi INTEGER PRIMARY KEY,
        primeiro REAL NOT NULL,
        ultimo REAL NOT NULL,
        nome TEXT,
        indicativo TEXT,
        imo INTEGER,
        tipo INTEGER,
        classe TEXT,
        destino TEXT,
        comprimento_m INTEGER,
        boca_m INTEGER,
        calado_m REAL,
        mensagens INTEGER NOT NULL DEFAULT 0,
        lat REAL,
        lon REAL,
        distancia_max_km REAL
    );
    CREATE INDEX navios_ultimo ON navios(ultimo);
    CREATE TABLE navios_posicoes (
        mmsi INTEGER NOT NULL,
        instante REAL NOT NULL,
        lat REAL NOT NULL,
        lon REAL NOT NULL,
        velocidade_kn REAL,
        rumo REAL
    );
    CREATE INDEX navios_posicoes_mmsi ON navios_posicoes(mmsi, instante);
    CREATE INDEX navios_posicoes_instante ON navios_posicoes(instante);
    CREATE TABLE sensores (
        id TEXT PRIMARY KEY,
        modelo TEXT NOT NULL,
        identificador TEXT,
        canal TEXT,
        tipo TEXT,
        apelido TEXT NOT NULL DEFAULT '',
        primeiro REAL NOT NULL,
        ultimo REAL NOT NULL,
        leituras INTEGER NOT NULL DEFAULT 0,
        ultimo_dado TEXT,
        oculto INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE sensores_leituras (
        sensor TEXT NOT NULL,
        instante REAL NOT NULL,
        dados TEXT NOT NULL
    );
    CREATE INDEX sensores_leituras_sensor ON sensores_leituras(sensor, instante);
    CREATE INDEX sensores_leituras_instante ON sensores_leituras(instante);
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

    def executar_muitos(self, sql: str, linhas: Iterable[Iterable[Any]]) -> None:
        """Várias execuções numa transação só (bem mais rápido que uma por vez)."""
        with self._trava:
            self._con.execute("BEGIN")
            try:
                self._con.executemany(sql, [tuple(linha) for linha in linhas])
                self._con.execute("COMMIT")
            except Exception:
                self._con.execute("ROLLBACK")
                raise

    def fechar(self) -> None:
        with self._trava:
            self._con.close()


def _comandos(script: str) -> list[str]:
    return [c.strip() for c in script.split(";") if c.strip()]
