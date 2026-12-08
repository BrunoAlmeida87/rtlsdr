#!/usr/bin/env python3
"""Decodificador de mentira para os testes (imita o AIS-catcher ou o rtl_433).

Faz o que o programa de verdade faz com o servidor rtl_tcp: conecta, confere o
cabeçalho "RTL0", pede frequência e taxa, lê amostras, e escreve na saída
padrão linhas JSON no mesmo formato do programa imitado.

O tipo vem do nome do arquivo (contém "rtl_433" → rtl_433; senão AIS-catcher).
Variáveis de ambiente: SDRSTUDIO_FALSO_FALHAR=1 faz o programa sair com erro.
Só usa a biblioteca padrão.
"""

import json
import math
import os
import socket
import struct
import sys
import time

TIPO = "rtl_433" if "rtl_433" in os.path.basename(sys.argv[0]).lower() else "ais"


def versao() -> None:
    if TIPO == "rtl_433":
        print("rtl_433 version 25.12 branch  at 202512121350 inputs file rtl_tcp", file=sys.stderr)
    else:
        print("AIS-catcher (build teste) v0.71-0-gteste")
    sys.exit(0)


def endereco() -> tuple[str, int]:
    args = sys.argv[1:]
    if "-t" in args:
        i = args.index("-t")
        return args[i + 1], int(args[i + 2])
    if "-d" in args:
        alvo = args[args.index("-d") + 1]  # rtl_tcp:host:porta
        _, host, porta = alvo.split(":")
        return host, int(porta)
    raise SystemExit("sem endereço rtl_tcp")


def conectar() -> socket.socket:
    host, porta = endereco()
    sock = socket.create_connection((host, porta), timeout=5)
    cabecalho = b""
    while len(cabecalho) < 12:
        parte = sock.recv(12 - len(cabecalho))
        if not parte:
            raise SystemExit("conexão fechada antes do cabeçalho")
        cabecalho += parte
    if cabecalho[:4] != b"RTL0":
        raise SystemExit("cabeçalho rtl_tcp inválido")
    if TIPO == "rtl_433":
        comandos = [(1, 433_920_000), (2, 250_000), (3, 0)]
    else:
        comandos = [(5, 0), (3, 1), (4, 290), (2, 288_000), (1, 162_000_000)]
    for cmd, valor in comandos:
        sock.sendall(struct.pack(">BI", cmd, valor))
    return sock


def linhas_ais(t: float) -> list[dict]:
    saida = []
    for k in range(3):
        mmsi = 710_000_001 + k
        ang = t / 600 + k
        saida.append(
            {
                "class": "AIS",
                "type": 1,
                "mmsi": mmsi,
                "channel": "AB"[k % 2],
                "signalpower": -20.0 - k,
                "status": 0,
                "lat": -24.0 + 0.05 * math.sin(ang),
                "lon": -46.3 + 0.05 * math.cos(ang),
                "speed": 10.0 + k,
                "course": (90.0 * k + t) % 360,
                "heading": int(90 * k) % 360,
            }
        )
        saida.append(
            {
                "class": "AIS",
                "type": 5,
                "mmsi": mmsi,
                "channel": "A",
                "signalpower": -21.0,
                "shipname": f"FALSO {k + 1}",
                "callsign": f"PFAL{k}",
                "shiptype": 70 + k * 10,
                "imo": 9_000_000 + k,
                "destination": "SANTOS",
                "to_bow": 100,
                "to_stern": 20,
                "to_port": 10,
                "to_starboard": 10,
                "draught": 8.5,
                "month": 12,
                "day": 24,
                "hour": 10,
                "minute": 0,
            }
        )
    return saida


def linhas_rtl433(t: float) -> list[dict]:
    return [
        {
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "model": "Nexus-TH",
            "id": 90,
            "channel": 1,
            "battery_ok": 1,
            "temperature_C": round(24 + 2 * math.sin(t / 60), 1),
            "humidity": 60,
            "mod": "ASK",
            "freq": 433.95,
            "rssi": -6.1,
            "snr": 30.2,
            "noise": -36.3,
        },
        {
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "model": "Citroen",
            "type": "TPMS",
            "id": "1a2b3c01",
            "state": "00",
            "flags": 0,
            "repeat": 0,
            "pressure_kPa": 230.5,
            "temperature_C": 28.0,
            "maybe_battery": 53,
            "mic": "CHECKSUM",
            "mod": "FSK",
            "rssi": -5.4,
            "snr": 31.9,
            "noise": -37.3,
        },
    ]


def main() -> None:
    if "-h" in sys.argv[1:] or "-V" in sys.argv[1:]:
        versao()
    if os.environ.get("SDRSTUDIO_FALSO_FALHAR") == "1":
        print("erro simulado: não foi possível abrir o dispositivo", file=sys.stderr)
        sys.exit(3)
    print("Decodificador falso iniciando", flush=True)
    sock = conectar()
    sock.settimeout(5)
    recebido = 0
    proximo = 0.0
    while True:
        dados = sock.recv(65536)
        if not dados:
            print("rtl_tcp: conexão encerrada", file=sys.stderr, flush=True)
            sys.exit(1)
        recebido += len(dados)
        agora = time.time()
        if recebido > 4096 and agora >= proximo:
            proximo = agora + 1.0
            geradas = linhas_rtl433(agora) if TIPO == "rtl_433" else linhas_ais(agora)
            for linha in geradas:
                print(json.dumps(linha), flush=True)


if __name__ == "__main__":
    main()
