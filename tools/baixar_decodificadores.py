#!/usr/bin/env python3
"""Baixa e confere os decodificadores externos oficiais para Windows x64.

Uso:
    python tools/baixar_decodificadores.py                  # instala na pasta do SDR Studio
    python tools/baixar_decodificadores.py --destino PASTA  # cada programa em PASTA/<id>
    python tools/baixar_decodificadores.py --so rtl_433

É o mesmo que o assistente de Configurações › Decodificadores faz, para usar
sem a interface (ou para preparar uma máquina sem internet). Confere o SHA-256
de cada zip contra o catálogo e que o executável principal é x64. Requer o
backend instalado (``pip install -e backend``).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def principal(argv: list[str] | None = None) -> int:
    from sdrstudio.caminhos import caminhos_padrao
    from sdrstudio.decodificadores.catalogo import PROGRAMAS
    from sdrstudio.decodificadores.instalador import instalar
    from sdrstudio.erros import ErroSDR

    ap = argparse.ArgumentParser(description="Baixa os decodificadores oficiais (Windows x64).")
    ap.add_argument("--destino", type=Path, help="pasta de destino (padrão: a do SDR Studio)")
    ap.add_argument("--so", choices=sorted(PROGRAMAS), action="append", help="só este programa")
    args = ap.parse_args(argv)
    destino = args.destino or (caminhos_padrao().dados / "decodificadores")
    falhas = 0
    for id_programa in args.so or sorted(PROGRAMAS):
        programa = PROGRAMAS[id_programa]
        pacote = programa.windows_x64
        assert pacote is not None
        print(f"{programa.nome} {programa.versao}: {pacote.url}")
        try:
            arquivos = instalar(programa, destino / programa.id)
        except ErroSDR as e:
            print(f"  ERRO: {e.mensagem} {e.dica}", file=sys.stderr)
            falhas += 1
            continue
        print(
            f"  conferido (SHA-256 {pacote.sha256[:16]}...) e instalado em {destino / programa.id}"
        )
        print(f"  {len(arquivos)} arquivos")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(principal())
