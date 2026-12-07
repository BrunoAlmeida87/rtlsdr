#!/usr/bin/env python3
"""Baixa o driver rtl-sdr-blog para Windows (necessário para o RTL-SDR Blog V4).

O V4 usa o tuner R828D e precisa da biblioteca do fork rtl-sdr-blog; a librtlsdr
"original" (osmocom) antiga não sintoniza direito com ele.

Uso:
    python tools/baixar_driver.py                 # baixa a versão recomendada
    python tools/baixar_driver.py --versao v1.3.6 # escolhe outra versão conhecida
    python tools/baixar_driver.py --arquivo Release.zip  # usa um zip já baixado
    python tools/baixar_driver.py --destino C:\\pasta\\driver

Por padrão grava em backend/driver/, que é onde o SDR Studio procura a DLL.
Só usa a biblioteca padrão do Python (pode rodar em qualquer sistema, por exemplo
para preparar o instalador do Windows a partir do Linux).

Verificações feitas antes de instalar:
- SHA-256 do Release.zip igual ao conferido para cada versão;
- rtlsdr.dll é x64 (64 bits), como o Python do SDR Studio.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import shutil
import struct
import sys
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DESTINO_PADRAO = RAIZ / "backend" / "driver"
REPOSITORIO = "https://github.com/rtlsdrblog/rtl-sdr-blog"


@dataclass(frozen=True)
class Versao:
    nome: str
    sha256: str
    observacao: str

    @property
    def url(self) -> str:
        return f"{REPOSITORIO}/releases/download/{self.nome}/Release.zip"


# Conferidas em 07/12/2026. A V1.4.1 é a "Latest" no GitHub (o hash é o publicado
# na página da release). A v1.3.6 fica como alternativa; o hash foi calculado
# a partir do download oficial, pois a página não exibe o resumo para ela.
VERSOES: tuple[Versao, ...] = (
    Versao(
        "V1.4.1",
        "33d843f872ff317a43cb95300d011aa44a78ca9cfc1578f40a9b91fa90b88ea5",
        "Recomendada. Libusb embutida; compatível com o pyrtlsdr.",
    ),
    Versao(
        "v1.3.6",
        "a331691535fc99cfe21bc83b825c7b03f9f71022f93bc3f85254eb1d49fa77ab",
        "Alternativa mais antiga (sem as funções de GPIO usadas por alguns programas).",
    ),
)

MAQUINA_X64 = 0x8664
MAQUINAS = {0x14C: "x86 (32 bits)", MAQUINA_X64: "x64 (64 bits)", 0xAA64: "ARM64"}
EXTENSOES_COPIADAS = (".dll", ".exe")


class FalhaDriver(Exception):
    """Erro com mensagem já pronta para o usuário."""


def arquitetura_pe(dados: bytes) -> int | None:
    """Tipo de máquina de um executável/DLL do Windows (cabeçalho PE), ou None."""
    if len(dados) < 0x40 or dados[:2] != b"MZ":
        return None
    deslocamento = struct.unpack_from("<I", dados, 0x3C)[0]
    if len(dados) < deslocamento + 6 or dados[deslocamento : deslocamento + 4] != b"PE\0\0":
        return None
    return int(struct.unpack_from("<H", dados, deslocamento + 4)[0])


def baixar(url: str, tentativas: int = 3) -> bytes:
    pedido = urllib.request.Request(url, headers={"User-Agent": "SDR-Studio-instalador"})
    ultimo: Exception | None = None
    for _ in range(tentativas):
        try:
            with urllib.request.urlopen(pedido, timeout=60) as resposta:
                return bytes(resposta.read())
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            ultimo = e
    raise FalhaDriver(f"não foi possível baixar {url}: {ultimo}")


def extrair(zip_bytes: bytes, destino: Path, pasta_zip: str = "x64/") -> list[str]:
    """Copia as DLLs e EXEs da pasta x64 do zip, conferindo a arquitetura da rtlsdr.dll."""
    try:
        arquivo = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as e:
        raise FalhaDriver("o arquivo baixado não é um zip válido") from e
    with arquivo:
        membros = {
            Path(i.filename).name: i
            for i in arquivo.infolist()
            if i.filename.startswith(pasta_zip)
            and not i.is_dir()
            and i.filename.lower().endswith(EXTENSOES_COPIADAS)
            and "/" not in i.filename[len(pasta_zip) :]
        }
        if "rtlsdr.dll" not in membros:
            raise FalhaDriver(f"o zip não tem {pasta_zip}rtlsdr.dll")
        dll = arquivo.read(membros["rtlsdr.dll"])
        maquina = arquitetura_pe(dll)
        if maquina != MAQUINA_X64:
            nome = MAQUINAS.get(maquina or -1, "desconhecida")
            raise FalhaDriver(f"rtlsdr.dll não é x64 (arquitetura: {nome})")
        temporario = destino.with_name(destino.name + ".novo")
        if temporario.exists():
            shutil.rmtree(temporario)
        temporario.mkdir(parents=True)
        for nome, info in sorted(membros.items()):
            (temporario / nome).write_bytes(arquivo.read(info))
    # Troca a pasta inteira de uma vez (não mistura arquivos de versões diferentes).
    if destino.exists():
        antigo = destino.with_name(destino.name + ".antigo")
        if antigo.exists():
            shutil.rmtree(antigo)
        destino.rename(antigo)
        temporario.rename(destino)
        shutil.rmtree(antigo, ignore_errors=True)
    else:
        temporario.rename(destino)
    return sorted(membros)


def instalar(versao: Versao, destino: Path, zip_bytes: bytes | None = None) -> list[str]:
    if zip_bytes is None:
        print(f"Baixando {versao.url} ...")
        zip_bytes = baixar(versao.url)
    resumo = hashlib.sha256(zip_bytes).hexdigest()
    if resumo != versao.sha256:
        raise FalhaDriver(
            f"o SHA-256 do Release.zip ({resumo}) não confere com o esperado para "
            f"{versao.nome} ({versao.sha256}). O arquivo pode estar corrompido ou ter sido trocado."
        )
    arquivos = extrair(zip_bytes, destino)
    (destino / "VERSAO.txt").write_text(
        f"rtl-sdr-blog {versao.nome}\n{versao.url}\nsha256 {resumo}\n", encoding="utf-8"
    )
    return arquivos


def principal(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Baixa o driver rtl-sdr-blog (Windows x64).")
    ap.add_argument(
        "--versao",
        choices=[v.nome for v in VERSOES],
        help="versão a instalar (padrão: a recomendada, com a alternativa se ela falhar)",
    )
    ap.add_argument("--destino", type=Path, default=DESTINO_PADRAO, help="pasta de destino")
    ap.add_argument("--arquivo", type=Path, help="usar um Release.zip já baixado")
    args = ap.parse_args(argv)

    if args.arquivo:
        dados = args.arquivo.read_bytes()
        resumo = hashlib.sha256(dados).hexdigest()
        candidatas = [v for v in VERSOES if v.sha256 == resumo]
        if not candidatas:
            print(
                f"ERRO: {args.arquivo} não corresponde a nenhuma versão conhecida "
                f"(SHA-256 {resumo}).",
                file=sys.stderr,
            )
            return 1
        tentativas: list[tuple[Versao, bytes | None]] = [(candidatas[0], dados)]
    elif args.versao:
        tentativas = [(v, None) for v in VERSOES if v.nome == args.versao]
    else:
        tentativas = [(v, None) for v in VERSOES]

    for versao, dados_zip in tentativas:
        try:
            arquivos = instalar(versao, args.destino, dados_zip)
        except FalhaDriver as e:
            print(f"Falhou com {versao.nome}: {e}", file=sys.stderr)
            continue
        print(f"Driver rtl-sdr-blog {versao.nome} instalado em {args.destino}")
        print("  " + ", ".join(arquivos))
        if sys.platform != "win32":
            print(
                "Observação: estes arquivos são para Windows. No Linux, instale a librtlsdr "
                f"do rtl-sdr-blog a partir do código-fonte ({REPOSITORIO})."
            )
        else:
            print(
                "Lembrete: o dongle precisa do driver USB WinUSB (instale com o Zadig; "
                "veja docs/driver-windows.md)."
            )
        return 0
    print(
        "ERRO: não foi possível instalar o driver. Baixe manualmente o Release.zip em "
        f"{REPOSITORIO}/releases e rode: python tools/baixar_driver.py --arquivo Release.zip",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(principal())
