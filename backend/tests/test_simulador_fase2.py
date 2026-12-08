"""Sinais do simulador da fase 2 (AIS e sensores 433), conferidos por um receptor de teste.

A validação "de verdade" é feita com o AIS-catcher e o rtl_433 (no CI do Windows,
com os executáveis oficiais); aqui há um receptor mínimo em Python para que o
formato dos quadros esteja coberto em qualquer máquina.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from sdrstudio.sim import ais, ism
from sdrstudio.sim.cena import GeradorCena
from sdrstudio.sim.cenario import cenario_completo


# ------------------------------------------------------------------ AIS
def _demodular_ais(sinal: np.ndarray, taxa: float) -> list[int]:
    """Discriminador FM → decisão no meio de cada bit → NRZI → bits."""
    freq = np.angle(sinal[1:] * np.conj(sinal[:-1])) * taxa / (2 * math.pi)
    sps = taxa / ais.TAXA_BITS
    centros = (np.arange(int(len(freq) / sps)) * sps + sps / 2).astype(int)
    niveis = (freq[centros] > 0).astype(int)
    # NRZI: mesmo nível = 1, troca = 0.
    return [1 if a == b else 0 for a, b in zip(niveis[:-1], niveis[1:], strict=True)]


def _hdlc(bits: list[int]) -> list[int] | None:
    """Bits entre as flags 0x7E, sem os 0 inseridos."""
    flag = [0, 1, 1, 1, 1, 1, 1, 0]
    texto = "".join(map(str, bits))
    inicio = texto.find("01111110")
    fim = texto.find("01111110", inicio + 8)
    if inicio < 0 or fim < 0:
        return None
    meio = bits[inicio + len(flag) : fim]
    saida, uns, pular = [], 0, False
    for b in meio:
        if pular:
            pular = False
            uns = 0
            continue
        saida.append(b)
        uns = uns + 1 if b else 0
        if uns == 5:
            pular = True
    return saida


def _decodificar_ais(sinal: np.ndarray, taxa: float) -> list[int]:
    dados = _hdlc(_demodular_ais(sinal, taxa))
    assert dados is not None, "flags HDLC não encontradas"
    corpo, recebido = dados[:-16], dados[-16:]
    assert ais.fcs(corpo) == recebido, "CRC do quadro AIS não confere"
    mensagem = []
    for k in range(0, len(corpo), 8):
        mensagem += corpo[k : k + 8][::-1]
    return mensagem


def _campo(bits: list[int], inicio: int, n: int, com_sinal: bool = False) -> int:
    v = int("".join(map(str, bits[inicio : inicio + n])), 2)
    if com_sinal and v >= 1 << (n - 1):
        v -= 1 << n
    return v


@pytest.mark.parametrize("taxa", [288_000.0, 300_000.0])
def test_quadro_ais_mensagem_1(taxa: float) -> None:
    bits = ais.msg1(710999101, 0, 12.3, -46.3123, -24.0456, 231.4, 231, 17)
    assert len(bits) == 168
    msg = _decodificar_ais(ais.modular(ais.quadro(bits), taxa), taxa)
    assert msg[:168] == bits
    assert _campo(msg, 0, 6) == 1
    assert _campo(msg, 8, 30) == 710999101
    assert _campo(msg, 50, 10) == 123
    assert _campo(msg, 61, 28, True) / 600_000 == pytest.approx(-46.3123, abs=1e-4)
    assert _campo(msg, 89, 27, True) / 600_000 == pytest.approx(-24.0456, abs=1e-4)


def test_quadro_ais_mensagem_5_texto() -> None:
    bits = ais.msg5(
        710999102,
        9999002,
        "PSIM2",
        "NAVIO TESTE",
        80,
        (180, 50, 20, 20),
        (12, 10, 14, 30),
        12.1,
        "RIO GRANDE",
    )
    assert len(bits) == 424
    msg = _decodificar_ais(ais.modular(ais.quadro(bits), 288_000.0), 288_000.0)

    def texto(inicio: int, chars: int) -> str:
        s = ""
        for i in range(chars):
            v = _campo(msg, inicio + 6 * i, 6)
            s += chr(v + 64 if v < 32 else v)
        return s.rstrip("@").strip()

    assert texto(112, 20) == "NAVIO TESTE"
    assert texto(70, 7) == "PSIM2"
    assert texto(302, 20) == "RIO GRANDE"


def test_emissor_ais_gera_nos_dois_canais() -> None:
    e = ais.EmissorAIS(lambda: (-24.0, -46.3))
    cena = GeradorCena([e], ruido_dbfs=-60.0)
    taxa = 288_000
    blocos = [cena.gerar(ais.CENTRO, taxa, 29.7, 8192) for _ in range(140)]  # ~4 s
    x = np.concatenate(blocos).astype(np.float32) - 127.4
    iq = x[0::2] + 1j * x[1::2]
    espectro = np.abs(np.fft.fftshift(np.fft.fft(iq[: 1 << 20]))) ** 2
    freqs = np.fft.fftshift(np.fft.fftfreq(1 << 20, 1 / taxa))

    def energia(f0: float) -> float:
        return float(espectro[np.abs(freqs - f0) < 8_000].sum())

    ruido = energia(80_000)
    assert energia(ais.CANAL_A - ais.CENTRO) > 100 * ruido
    assert energia(ais.CANAL_B - ais.CENTRO) > 100 * ruido


# ------------------------------------------------------------------ 433 MHz
def test_nexus_bits_e_tempos() -> None:
    bits = ism.nexus_bits(0x5A, 2, -3.4, 55)
    assert len(bits) == 36
    v = int("".join(map(str, bits)), 2)
    assert v >> 28 == 0x5A
    assert (v >> 24) & 0xF == 0x8 | 1  # bateria ok, canal 2
    temp = (v >> 12) & 0xFFF
    assert (temp - 4096 if temp & 0x800 else temp) == -34
    assert (v >> 8) & 0xF == 0xF
    assert v & 0xFF == 55
    taxa = 250_000.0
    env = ism.nexus_envoltoria(bits, taxa, repeticoes=1)
    ligado = env > 0.5
    bordas = np.flatnonzero(np.diff(ligado.astype(int)))
    duracoes = np.diff(bordas) / taxa * 1e6
    pulsos, intervalos = duracoes[0::2], duracoes[1::2]
    assert np.all(np.abs(pulsos - 500) < 20)
    curtos = intervalos[(intervalos > 800) & (intervalos < 1200)]
    longos = intervalos[(intervalos > 1800) & (intervalos < 2200)]
    assert len(curtos) + len(longos) == 36
    assert len(longos) == sum(bits)


def test_tpms_checksum_e_manchester() -> None:
    dados = ism.tpms_bytes(0x1A2B3C01, 230.0, 28.0, 1)
    x = 0
    for b in dados[1:]:
        x ^= b
    assert x == 0  # XOR dos bytes 1 a 9 = 0 (o que o rtl_433 confere)
    assert dados[6] == round(230.0 / 1.364) and dados[7] == 78
    chips = ism.tpms_chips(dados)
    corpo = chips[32 : 32 + 160]
    assert all(a != b for a, b in zip(corpo[0::2], corpo[1::2], strict=True))
    bits = corpo[0::2]  # no ar: 1 → 10, 0 → 01
    recuperado = bytes(int("".join(map(str, bits[i : i + 8])), 2) for i in range(0, 80, 8))
    assert recuperado == dados


def test_cenario_completo_tem_os_novos_emissores() -> None:
    nomes = [e.nome for e in cenario_completo()]
    assert "ADS-B simulado" in nomes
    assert "AIS simulado" in nomes
    assert "Sensores 433 simulados" in nomes
