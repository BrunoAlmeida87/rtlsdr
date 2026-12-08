"""Programas externos que o SDR Studio sabe usar, com versões e arquivos conferidos.

Cada versão foi conferida no repositório oficial antes de ser fixada aqui
(dezembro de 2026): a página da release marca a versão como "Latest", e o
SHA-256 do zip é o publicado pelo GitHub para o arquivo, recalculado por nós
sobre o download. Ao atualizar uma versão, confira de novo e troque os dois.

Por que cada programa recebe o sinal por rtl_tcp (servidor interno), e não por
``stdin``: no Windows, o AIS-catcher lê a entrada padrão com ``std::cin`` em
modo texto e o rtl_433 só usa ``stdin`` no modo de teste, ambos sem
``_setmode(O_BINARY)``; bytes IQ 0x1A/0x0D seriam corrompidos. O cliente
rtl_tcp dos dois está completo e é usado há anos.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field


@dataclass(frozen=True)
class PacoteWindows:
    url: str
    sha256: str
    tamanho: int  # bytes do zip, para a barra de progresso e a confirmação
    executavel: str  # caminho dentro do zip


@dataclass(frozen=True)
class Programa:
    id: str
    nome: str
    versao: str
    licenca: str
    site: str
    descricao: str
    executaveis_windows: tuple[str, ...]
    executaveis_outros: tuple[str, ...]
    argumentos_versao: tuple[str, ...]
    padrao_versao: str  # expressão regular; o grupo 1 é a versão
    windows_x64: PacoteWindows | None
    instrucoes_linux: str
    abas: tuple[str, ...] = field(default_factory=tuple)

    @property
    def executaveis(self) -> tuple[str, ...]:
        return self.executaveis_windows if sys.platform == "win32" else self.executaveis_outros

    def como_dict(self) -> dict:
        pacote = self.windows_x64
        return {
            "id": self.id,
            "nome": self.nome,
            "versao": self.versao,
            "licenca": self.licenca,
            "site": self.site,
            "descricao": self.descricao,
            "abas": list(self.abas),
            "instrucoes_linux": self.instrucoes_linux,
            "pacote": (
                {"url": pacote.url, "sha256": pacote.sha256, "tamanho": pacote.tamanho}
                if pacote
                else None
            ),
        }


AIS_CATCHER = Programa(
    id="ais-catcher",
    nome="AIS-catcher",
    versao="v0.71",
    licenca="GPL-3.0-or-later",
    site="https://github.com/jvde-github/AIS-catcher",
    descricao="Decodificador de AIS (navios), canais A e B em 161,975 e 162,025 MHz.",
    executaveis_windows=("AIS-catcher.exe",),
    executaveis_outros=("AIS-catcher",),
    argumentos_versao=("-h",),
    padrao_versao=r"AIS-catcher\b.*?\b(v\d+\.\d+(?:\.\d+)?)",
    windows_x64=PacoteWindows(
        url="https://github.com/jvde-github/AIS-catcher/releases/download/v0.71/AIS-catcher.x64.zip",
        sha256="204f1902a352e7badbbdb72e7ee4ca331d322dcfe2bacf0ccb20c87db1a88b5b",
        tamanho=6_079_912,
        executavel="AIS-catcher.exe",
    ),
    instrucoes_linux=(
        "Compile a partir do código-fonte (cmake) ou use o pacote da sua distribuição, "
        "e informe o caminho do executável AIS-catcher."
    ),
    abas=("navios",),
)

RTL_433 = Programa(
    id="rtl_433",
    nome="rtl_433",
    versao="25.12",
    licenca="GPL-2.0-or-later",
    site="https://github.com/merbanan/rtl_433",
    descricao=(
        "Decodificador de sensores sem fio (433/315/868/915 MHz): estações meteorológicas, "
        "termômetros, TPMS de pneus e centenas de outros."
    ),
    # O executável estático não depende de nenhuma DLL (nem do runtime do Visual C++).
    executaveis_windows=("rtl_433_64bit_static.exe", "rtl_433.exe"),
    executaveis_outros=("rtl_433",),
    argumentos_versao=("-V",),
    padrao_versao=r"rtl_433 version (\S+)",
    windows_x64=PacoteWindows(
        url="https://github.com/merbanan/rtl_433/releases/download/25.12/rtl_433-win-x64-25.12.zip",
        sha256="ed42651d2a2a94f6419f7675955bd65449d8247e27822c65c363595b715b7de6",
        tamanho=1_806_689,
        executavel="rtl_433_64bit_static.exe",
    ),
    instrucoes_linux=(
        "Instale o pacote rtl-433 da sua distribuição (ex.: sudo apt install rtl-433) "
        "ou compile a partir do código-fonte."
    ),
    abas=("sensores",),
)

PROGRAMAS: dict[str, Programa] = {p.id: p for p in (AIS_CATCHER, RTL_433)}


def programa(id_programa: str) -> Programa:
    from ..erros import ErroSDR

    try:
        return PROGRAMAS[id_programa]
    except KeyError:
        raise ErroSDR("NAO_ENCONTRADO", objeto="Decodificador") from None
