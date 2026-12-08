"""Encontra o executável de cada decodificador e descobre a versão instalada.

Ordem de busca:
1. caminho informado pelo usuário em Configurações (arquivo ou pasta);
2. pasta onde o próprio SDR Studio instala (``<dados>/decodificadores/<id>``);
3. ``PATH`` do sistema.
"""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

from .catalogo import Programa

log = logging.getLogger(__name__)

CRIAR_SEM_JANELA = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW


@dataclass(frozen=True)
class Situacao:
    id: str
    encontrado: bool
    caminho: str | None = None
    origem: str | None = None  # "configurado" | "instalado" | "sistema"
    versao: str | None = None
    versao_esperada: str | None = None
    erro: str | None = None

    @property
    def versao_diferente(self) -> bool:
        return bool(self.versao and self.versao_esperada and self.versao != self.versao_esperada)

    def como_dict(self) -> dict:
        return {
            "id": self.id,
            "encontrado": self.encontrado,
            "caminho": self.caminho,
            "origem": self.origem,
            "versao": self.versao,
            "versao_esperada": self.versao_esperada,
            "versao_diferente": self.versao_diferente,
            "erro": self.erro,
        }


class Localizador:
    def __init__(self, pasta_instalados: Path | None) -> None:
        self.pasta_instalados = pasta_instalados
        self._versoes: dict[tuple[str, float, int], str | None] = {}
        self._trava = threading.Lock()

    def esquecer(self) -> None:
        """Esquece as versões já descobertas (o usuário trocou o programa)."""
        with self._trava:
            self._versoes.clear()

    def pasta_de(self, programa: Programa) -> Path | None:
        return None if self.pasta_instalados is None else self.pasta_instalados / programa.id

    def localizar(self, programa: Programa, caminho_configurado: str = "") -> Situacao:
        base = {"id": programa.id, "versao_esperada": programa.versao}
        if caminho_configurado.strip():
            alvo = _resolver(Path(caminho_configurado.strip()).expanduser(), programa)
            if alvo is None:
                return Situacao(
                    encontrado=False,
                    origem="configurado",
                    erro=f"Nenhum executável de {programa.nome} em {caminho_configurado}.",
                    **base,
                )
            return self._com_versao(programa, alvo, "configurado")
        pasta = self.pasta_de(programa)
        if pasta is not None:
            alvo = _resolver(pasta, programa)
            if alvo is not None:
                return self._com_versao(programa, alvo, "instalado")
        for nome in programa.executaveis:
            achado = shutil.which(nome)
            if achado:
                return self._com_versao(programa, Path(achado), "sistema")
        return Situacao(encontrado=False, **base)

    def _com_versao(self, programa: Programa, exe: Path, origem: str) -> Situacao:
        versao, erro = self.versao(programa, exe)
        return Situacao(
            id=programa.id,
            encontrado=erro is None,
            caminho=str(exe),
            origem=origem,
            versao=versao,
            versao_esperada=programa.versao,
            erro=erro,
        )

    def versao(self, programa: Programa, exe: Path) -> tuple[str | None, str | None]:
        """(versão, erro). Roda o programa uma vez por arquivo (cache por data e tamanho)."""
        try:
            info = exe.stat()
        except OSError as e:
            return None, f"Não foi possível ler {exe}: {e.strerror or e}"
        chave = (str(exe), info.st_mtime, info.st_size)
        with self._trava:
            if chave in self._versoes:
                return self._versoes[chave], None
        try:
            saida = subprocess.run(
                [str(exe), *programa.argumentos_versao],
                capture_output=True,
                timeout=10,
                stdin=subprocess.DEVNULL,
                creationflags=CRIAR_SEM_JANELA,
            )
        except subprocess.TimeoutExpired:
            return None, f"{programa.nome} não respondeu ao pedido de versão."
        except OSError as e:
            # Ex.: arquivo de outra arquitetura, DLL faltando no Windows, sem permissão.
            return None, f"Não foi possível executar {exe.name}: {e.strerror or e}"
        motivo = motivo_saida_windows(saida.returncode, programa.nome)
        if motivo:
            return None, motivo
        texto = (saida.stdout + saida.stderr).decode("utf-8", errors="replace")
        achado = re.search(programa.padrao_versao, texto)
        versao = achado.group(1) if achado else None
        if versao is None:
            log.info("Versão de %s não reconhecida na saída: %r", exe, texto[:200])
        with self._trava:
            self._versoes[chave] = versao
        return versao, None


# Códigos de saída do Windows quando o programa nem chega a abrir.
STATUS_DLL_NOT_FOUND = 0xC0000135
STATUS_INVALID_IMAGE_FORMAT = 0xC000007B
# Endereço permanente da Microsoft para o Visual C++ Redistributable x64 mais recente
# (conferido em dezembro de 2026 na página "Latest supported Visual C++ Redistributable").
LINK_VC_REDIST = "https://aka.ms/vc14/vc_redist.x64.exe"


def motivo_saida_windows(codigo: int | None, nome: str) -> str | None:
    """Explica em português os códigos de "não consegui nem abrir" do Windows."""
    if codigo is None:
        return None
    c = codigo & 0xFFFFFFFF
    if c == STATUS_DLL_NOT_FOUND:
        return (
            f"O {nome} não abriu porque falta uma DLL no Windows — em geral o Microsoft Visual "
            f"C++ Redistributable (x64). Instale-o pelo endereço oficial {LINK_VC_REDIST} e "
            "clique em “Verificar de novo” em Configurações › Decodificadores."
        )
    if c == STATUS_INVALID_IMAGE_FORMAT:
        return (
            f"O {nome} não abriu: uma das DLLs dele é de outra arquitetura (32 bits). "
            "Reinstale pelo assistente em Configurações › Decodificadores."
        )
    return None


def _resolver(caminho: Path, programa: Programa) -> Path | None:
    """Arquivo executável a partir de um arquivo ou de uma pasta."""
    if caminho.is_file():
        return caminho
    if caminho.is_dir():
        for nome in programa.executaveis:
            alvo = caminho / nome
            if alvo.is_file():
                return alvo
    return None
