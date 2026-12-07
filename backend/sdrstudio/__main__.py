"""Ponto de entrada: ``python -m sdrstudio [--simulador] [--porta 8740] [--dados PASTA]``."""

from __future__ import annotations

import argparse
import asyncio
import errno
import logging
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn

from . import NOME_APP, __version__
from .app import criar_app
from .caminhos import caminhos_em, caminhos_padrao
from .contexto import criar_contexto
from .logs import configurar_logs

log = logging.getLogger("sdrstudio")


class _Formatador(argparse.HelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):  # type: ignore[no-untyped-def,unused-ignore]
        super().add_usage(usage, actions, groups, prefix or "uso: ")


def _argumentos(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="sdrstudio",
        description=f"{NOME_APP} — central de rádio para RTL-SDR",
        add_help=False,
        formatter_class=_Formatador,
    )
    p._positionals.title = "argumentos"
    p._optionals.title = "opções"
    p.add_argument("-h", "--ajuda", "--help", action="help", help="mostra esta ajuda e sai")
    p.add_argument(
        "--simulador", action="store_true", help="usa o dongle simulado (não precisa de hardware)"
    )
    p.add_argument("--porta", type=int, default=None, help="porta do servidor web (padrão 8740)")
    p.add_argument(
        "--dados", type=Path, default=None, help="guarda configuração, banco e logs nesta pasta"
    )
    p.add_argument("--sem-navegador", action="store_true", help="não abre o navegador ao iniciar")
    p.add_argument("--depurar", action="store_true", help="logs detalhados")
    p.add_argument(
        "--versao",
        action="version",
        version=f"{NOME_APP} {__version__}",
        help="mostra a versão e sai",
    )
    return p.parse_args(argv)


async def _executar(args: argparse.Namespace) -> int:
    caminhos = caminhos_em(args.dados) if args.dados else caminhos_padrao()
    caminhos.criar()
    arquivo_log = configurar_logs(caminhos.logs, logging.DEBUG if args.depurar else logging.INFO)
    log.info("%s %s iniciando (dados em %s)", NOME_APP, __version__, caminhos.dados)

    ctx = criar_contexto(caminhos, simulador=args.simulador, arquivo_log=arquivo_log)
    ctx.iniciar()
    app = criar_app(ctx)
    cfg = ctx.config.obter()
    porta = args.porta or cfg.servidor.porta

    reiniciar = threading.Event()
    servidor_atual: list[uvicorn.Server] = []

    def pedir_reinicio() -> None:
        reiniciar.set()
        if servidor_atual:
            servidor_atual[-1].should_exit = True

    ctx.reiniciar_servidor = pedir_reinicio
    primeira_vez = True
    codigo = 0
    try:
        while True:
            reiniciar.clear()
            remoto = ctx.config.obter().acesso_remoto.ativo
            host = "0.0.0.0" if remoto else "127.0.0.1"
            config_uv = uvicorn.Config(
                app,
                host=host,
                port=porta,
                log_config=None,
                ws="websockets-sansio",
                ws_max_size=1 << 20,
                timeout_graceful_shutdown=2,
            )
            servidor = uvicorn.Server(config_uv)
            servidor_atual.append(servidor)
            if primeira_vez:
                endereco = f"http://localhost:{porta}"
                log.info(
                    "Interface disponível em %s%s", endereco, " (e na rede local)" if remoto else ""
                )
                if not args.sem_navegador and cfg.servidor.abrir_navegador:
                    threading.Timer(1.5, webbrowser.open, args=(endereco,)).start()
                primeira_vez = False
            try:
                await servidor.serve()
            except (OSError, SystemExit) as e:
                # O uvicorn encerra com SystemExit quando não consegue abrir a porta.
                if isinstance(e, OSError) and e.errno not in (errno.EADDRINUSE, 10048):
                    raise
                log.error(
                    "Não foi possível abrir a porta %d — o %s já está aberto? Use --porta para escolher outra.",
                    porta,
                    NOME_APP,
                )
                codigo = 2
                break
            if servidor.started is False and not reiniciar.is_set():
                log.error("O servidor web não conseguiu iniciar na porta %d.", porta)
                codigo = 2
                break
            if not reiniciar.is_set():
                break
            log.info(
                "Reiniciando o servidor web (acesso remoto %s)",
                "ativado" if ctx.config.obter().acesso_remoto.ativo else "desativado",
            )
    finally:
        await asyncio.to_thread(ctx.encerrar)
        log.info("%s encerrado", NOME_APP)
    return codigo


def main(argv: list[str] | None = None) -> int:
    args = _argumentos(argv)
    try:
        return asyncio.run(_executar(args))
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
