"""Configuração de logs: arquivo com rotação + console + memória (para a interface)."""

from __future__ import annotations

import logging
import logging.handlers
import sys
import threading
from collections import deque
from pathlib import Path

FORMATO = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"
TAMANHO_MAX = 5 * 1024 * 1024  # 5 MB por arquivo
ARQUIVOS_RESERVA = 5


class MemoriaLog(logging.Handler):
    """Guarda as últimas linhas de log para exibir em Configurações › Sobre."""

    def __init__(self, capacidade: int = 500) -> None:
        super().__init__()
        self._linhas: deque[str] = deque(maxlen=capacidade)
        self._trava = threading.Lock()

    def emit(self, record: logging.LogRecord) -> None:
        try:
            linha = self.format(record)
        except Exception:  # pragma: no cover - formatação nunca deve derrubar o app
            return
        with self._trava:
            self._linhas.append(linha)

    def ultimas(self, n: int = 200) -> list[str]:
        with self._trava:
            return list(self._linhas)[-n:]


memoria_log = MemoriaLog()


def configurar_logs(
    pasta: Path | None, nivel: int = logging.INFO, console: bool = True
) -> Path | None:
    """Configura o logger raiz. Retorna o caminho do arquivo de log (se houver)."""
    raiz = logging.getLogger()
    for h in list(raiz.handlers):
        raiz.removeHandler(h)
    raiz.setLevel(nivel)
    formatador = logging.Formatter(FORMATO)

    memoria_log.setFormatter(formatador)
    raiz.addHandler(memoria_log)

    arquivo: Path | None = None
    if pasta is not None:
        pasta.mkdir(parents=True, exist_ok=True)
        arquivo = pasta / "sdrstudio.log"
        h_arquivo = logging.handlers.RotatingFileHandler(
            arquivo, maxBytes=TAMANHO_MAX, backupCount=ARQUIVOS_RESERVA, encoding="utf-8"
        )
        h_arquivo.setFormatter(formatador)
        raiz.addHandler(h_arquivo)

    if console and sys.stderr is not None:
        h_console = logging.StreamHandler(sys.stderr)
        h_console.setFormatter(formatador)
        raiz.addHandler(h_console)

    # Uvicorn registra cada requisição; mantemos só avisos para não poluir o log.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    # "connection open"/"WebSocket accepted" a cada aba aberta: só ruído no arquivo de log.
    logging.getLogger("uvicorn.error").setLevel(logging.WARNING)
    return arquivo
