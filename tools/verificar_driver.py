#!/usr/bin/env python3
"""Diagnóstico: carrega a librtlsdr como o SDR Studio faz e lista os dongles.

Uso (na pasta do projeto, com o ambiente do backend ativo):
    python tools/verificar_driver.py              # usa as pastas padrão (backend/driver, ...)
    python tools/verificar_driver.py C:\\pasta    # testa a DLL de uma pasta específica

Código de saída: 0 se a biblioteca carregou; 1 se não carregou.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sdrstudio.dispositivo.rtl import DriverRtlSdr, pastas_driver_padrao  # noqa: E402


def principal(argv: list[str]) -> int:
    pastas = [Path(a) for a in argv] or pastas_driver_padrao()
    print("Procurando em:", ", ".join(str(p) for p in pastas))
    driver = DriverRtlSdr(pastas)
    estado = driver.estado()
    if not estado["ok"]:
        erro = estado["erro"] or {}
        print("FALHOU:", erro.get("mensagem"))
        if erro.get("dica"):
            print("Dica:", erro["dica"])
        return 1
    print("Biblioteca carregada:", estado.get("biblioteca") or "(busca padrão do sistema)")
    dongles = driver.listar()
    if not dongles:
        print("Nenhum dongle encontrado (normal se nenhum estiver conectado).")
    for d in dongles:
        situacao = "ok" if d.acessivel else f"inacessível: {(d.erro or {}).get('mensagem', '?')}"
        print(f"- {d.nome} | série {d.serial} | {situacao}")
    return 0


if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]))
