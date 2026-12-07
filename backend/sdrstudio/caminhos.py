"""Pastas onde o programa guarda configuração, dados, logs e arquivos do usuário.

No Windows:
    %APPDATA%\\SDR Studio\\            configuração (config.json)
    %LOCALAPPDATA%\\SDR Studio\\       banco de dados, logs, cache
    Documentos\\SDR Studio\\           gravações e imagens

Em Linux/macOS (desenvolvimento) seguem o padrão XDG.
Tudo pode ser redirecionado para uma pasta única com ``--dados PASTA``
(útil para testes e para uma instalação portátil).
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

PASTA_APP = "SDR Studio"


@dataclass(frozen=True)
class Caminhos:
    config: Path
    dados: Path
    logs: Path
    cache: Path
    usuario: Path

    @property
    def arquivo_config(self) -> Path:
        return self.config / "config.json"

    @property
    def arquivo_banco(self) -> Path:
        return self.dados / "dados.sqlite"

    @property
    def arquivo_segredo(self) -> Path:
        return self.config / "segredo.key"

    def criar(self) -> None:
        for pasta in (self.config, self.dados, self.logs, self.cache, self.usuario):
            pasta.mkdir(parents=True, exist_ok=True)


def caminhos_padrao() -> Caminhos:
    casa = Path.home()
    if sys.platform == "win32":
        appdata = Path(os.environ.get("APPDATA", casa / "AppData" / "Roaming"))
        local = Path(os.environ.get("LOCALAPPDATA", casa / "AppData" / "Local"))
        documentos = _pasta_documentos_windows() or (casa / "Documents")
        return Caminhos(
            config=appdata / PASTA_APP,
            dados=local / PASTA_APP,
            logs=local / PASTA_APP / "logs",
            cache=local / PASTA_APP / "cache",
            usuario=documentos / PASTA_APP,
        )
    xdg_config = Path(os.environ.get("XDG_CONFIG_HOME", casa / ".config"))
    xdg_dados = Path(os.environ.get("XDG_DATA_HOME", casa / ".local" / "share"))
    xdg_cache = Path(os.environ.get("XDG_CACHE_HOME", casa / ".cache"))
    nome = "sdr-studio"
    return Caminhos(
        config=xdg_config / nome,
        dados=xdg_dados / nome,
        logs=xdg_dados / nome / "logs",
        cache=xdg_cache / nome,
        usuario=casa / PASTA_APP,
    )


def caminhos_em(pasta: Path) -> Caminhos:
    """Tudo dentro de uma única pasta (modo portátil / testes)."""
    return Caminhos(
        config=pasta / "config",
        dados=pasta / "dados",
        logs=pasta / "logs",
        cache=pasta / "cache",
        usuario=pasta / "arquivos",
    )


def _pasta_documentos_windows() -> Path | None:
    """Pasta 'Documentos' real (pode estar no OneDrive ou em outro disco)."""
    try:
        import ctypes
        from ctypes import wintypes

        buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        # CSIDL_PERSONAL = 5 (Meus documentos), SHGFP_TYPE_CURRENT = 0
        # windll só existe no Windows: o ignore vale no Linux e sobra no Windows.
        shell32 = ctypes.windll.shell32  # type: ignore[attr-defined,unused-ignore]
        if shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0:
            return Path(buf.value)
    except Exception:
        return None
    return None
