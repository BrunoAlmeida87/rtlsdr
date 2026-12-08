"""Download e instalação dos decodificadores (só Windows x64, com confirmação do usuário).

Passos: baixar o zip oficial (com progresso) → conferir o SHA-256 fixado no
catálogo → extrair numa pasta temporária, recusando caminhos que saiam dela →
conferir que o executável é x64 → trocar a pasta inteira de uma vez.
"""

from __future__ import annotations

import hashlib
import io
import logging
import platform
import shutil
import struct
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from pathlib import Path, PurePosixPath

from ..erros import ErroSDR
from .catalogo import PacoteWindows, Programa

log = logging.getLogger(__name__)

MAQUINA_X64 = 0x8664
AGENTE = "SDR-Studio-instalador"
LIMITE_DESCOMPACTADO = 200 * 1024 * 1024  # proteção contra "zip bomb"

AoProgresso = Callable[[int, int], None]


def plataforma_suportada() -> bool:
    return sys.platform == "win32" and platform.machine().upper() in ("AMD64", "X86_64")


def arquitetura_pe(dados: bytes) -> int | None:
    """Tipo de máquina de um executável/DLL do Windows (cabeçalho PE), ou None."""
    if len(dados) < 0x40 or dados[:2] != b"MZ":
        return None
    deslocamento = struct.unpack_from("<I", dados, 0x3C)[0]
    if len(dados) < deslocamento + 6 or dados[deslocamento : deslocamento + 4] != b"PE\0\0":
        return None
    return int(struct.unpack_from("<H", dados, deslocamento + 4)[0])


def baixar(
    programa: Programa, pacote: PacoteWindows, ao_progresso: AoProgresso | None = None
) -> bytes:
    pedido = urllib.request.Request(pacote.url, headers={"User-Agent": AGENTE})
    ultimo: Exception | None = None
    for tentativa in range(3):
        try:
            with urllib.request.urlopen(pedido, timeout=60) as resposta:
                total = int(resposta.headers.get("Content-Length") or pacote.tamanho)
                partes: list[bytes] = []
                recebido = 0
                while True:
                    parte = resposta.read(256 * 1024)
                    if not parte:
                        break
                    partes.append(parte)
                    recebido += len(parte)
                    if recebido > 4 * max(total, pacote.tamanho):
                        raise ErroSDR(
                            "DOWNLOAD_FALHOU",
                            programa=programa.nome,
                            detalhe="o servidor mandou mais dados que o esperado",
                            url=pacote.url,
                        )
                    if ao_progresso:
                        ao_progresso(recebido, total)
                return b"".join(partes)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            ultimo = e
            log.info("Download de %s falhou (tentativa %d): %s", pacote.url, tentativa + 1, e)
            time.sleep(1.0 + tentativa)
    motivo = getattr(ultimo, "reason", None) or ultimo
    raise ErroSDR("DOWNLOAD_FALHOU", programa=programa.nome, detalhe=str(motivo), url=pacote.url)


def extrair(programa: Programa, pacote: PacoteWindows, dados: bytes, destino: Path) -> list[str]:
    """Extrai o zip inteiro para ``destino`` (trocando a pasta de uma vez)."""
    try:
        arquivo = zipfile.ZipFile(io.BytesIO(dados))
    except zipfile.BadZipFile as e:
        raise ErroSDR(
            "DOWNLOAD_FALHOU", programa=programa.nome, detalhe="zip inválido", url=pacote.url
        ) from e
    temporario = destino.with_name(destino.name + ".novo")
    if temporario.exists():
        shutil.rmtree(temporario)
    temporario.mkdir(parents=True)
    nomes: list[str] = []
    try:
        with arquivo:
            total = sum(i.file_size for i in arquivo.infolist())
            if total > LIMITE_DESCOMPACTADO:
                raise ErroSDR(
                    "DOWNLOAD_FALHOU",
                    programa=programa.nome,
                    detalhe="conteúdo do zip grande demais",
                    url=pacote.url,
                )
            for info in arquivo.infolist():
                relativo = _caminho_seguro(info.filename)
                if relativo is None:
                    raise ErroSDR(
                        "DOWNLOAD_FALHOU",
                        programa=programa.nome,
                        detalhe=f"caminho suspeito no zip: {info.filename}",
                        url=pacote.url,
                    )
                alvo = temporario.joinpath(*relativo.parts)
                if info.is_dir():
                    alvo.mkdir(parents=True, exist_ok=True)
                    continue
                alvo.parent.mkdir(parents=True, exist_ok=True)
                alvo.write_bytes(arquivo.read(info))
                nomes.append(str(relativo))
        exe = temporario.joinpath(*PurePosixPath(pacote.executavel).parts)
        if not exe.is_file():
            raise ErroSDR(
                "DOWNLOAD_FALHOU",
                programa=programa.nome,
                detalhe=f"o zip não tem {pacote.executavel}",
                url=pacote.url,
            )
        if arquitetura_pe(exe.read_bytes()[:4096]) != MAQUINA_X64:
            raise ErroSDR(
                "DOWNLOAD_FALHOU",
                programa=programa.nome,
                detalhe=f"{pacote.executavel} não é um executável x64",
                url=pacote.url,
            )
    except BaseException:
        shutil.rmtree(temporario, ignore_errors=True)
        raise
    if destino.exists():
        antigo = destino.with_name(destino.name + ".antigo")
        if antigo.exists():
            shutil.rmtree(antigo)
        try:
            destino.rename(antigo)
        except OSError as e:
            shutil.rmtree(temporario, ignore_errors=True)
            raise ErroSDR("DECODIFICADOR_EM_USO", programa=programa.nome) from e
        temporario.rename(destino)
        shutil.rmtree(antigo, ignore_errors=True)
    else:
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporario.rename(destino)
    return sorted(nomes)


def instalar(
    programa: Programa,
    destino: Path,
    ao_progresso: AoProgresso | None = None,
    dados: bytes | None = None,
) -> list[str]:
    pacote = programa.windows_x64
    if pacote is None:
        raise ErroSDR("INSTALACAO_NAO_SUPORTADA", programa=programa.nome)
    if dados is None:
        dados = baixar(programa, pacote, ao_progresso)
    resumo = hashlib.sha256(dados).hexdigest()
    if resumo != pacote.sha256:
        raise ErroSDR("DOWNLOAD_HASH", programa=programa.nome, obtido=resumo)
    arquivos = extrair(programa, pacote, dados, destino)
    (destino / "VERSAO-SDR-STUDIO.txt").write_text(
        f"{programa.nome} {programa.versao}\n{pacote.url}\nsha256 {resumo}\n"
        f"instalado em {time.strftime('%Y-%m-%d %H:%M:%S')}\n",
        encoding="utf-8",
    )
    return arquivos


def _caminho_seguro(nome: str) -> PurePosixPath | None:
    """Caminho relativo dentro da pasta, ou None se tentar sair dela."""
    nome = nome.replace("\\", "/")
    caminho = PurePosixPath(nome)
    if caminho.is_absolute() or not caminho.parts:
        return None
    if any(p in ("..", "") or ":" in p for p in caminho.parts):
        return None
    return caminho


class Instalacoes:
    """Downloads em andamento (um por programa), com progresso para a interface."""

    def __init__(self, ao_mudar: Callable[[str, dict], None]) -> None:
        self._ao_mudar = ao_mudar
        self._andamento: dict[str, dict] = {}
        self._trava = threading.Lock()

    def situacao(self, id_programa: str) -> dict | None:
        with self._trava:
            item = self._andamento.get(id_programa)
            return dict(item) if item else None

    def iniciar(
        self,
        programa: Programa,
        destino: Path,
        ao_concluir: Callable[[], None] | None = None,
        instalar_func: Callable[..., list[str]] = instalar,
    ) -> dict:
        with self._trava:
            atual = self._andamento.get(programa.id)
            if atual and atual["etapa"] in ("baixando", "conferindo"):
                return dict(atual)
            item = {"etapa": "baixando", "recebido": 0, "total": 0, "erro": None}
            self._andamento[programa.id] = item

        def publicar() -> None:
            self._ao_mudar(programa.id, dict(item))

        ultimo = [0.0]

        def progresso(recebido: int, total: int) -> None:
            item["recebido"], item["total"] = recebido, total
            agora = time.monotonic()
            if agora - ultimo[0] >= 0.25 or recebido >= total:
                ultimo[0] = agora
                publicar()

        def executar() -> None:
            try:
                instalar_func(programa, destino, progresso)
                item["etapa"] = "concluido"
            except ErroSDR as e:
                item["etapa"] = "erro"
                item["erro"] = e.como_dict()
            except Exception as e:  # pragma: no cover - defensivo
                log.exception("Falha inesperada ao instalar %s", programa.nome)
                item["etapa"] = "erro"
                item["erro"] = ErroSDR(
                    "DOWNLOAD_FALHOU",
                    programa=programa.nome,
                    detalhe=str(e),
                    url=programa.windows_x64.url if programa.windows_x64 else "",
                ).como_dict()
            publicar()
            if item["etapa"] == "concluido" and ao_concluir:
                ao_concluir()

        publicar()
        threading.Thread(target=executar, name=f"instalar-{programa.id}", daemon=True).start()
        return dict(item)
