"""Filtros com estado: processar em blocos tem que dar o mesmo resultado que de uma vez."""

from __future__ import annotations

import numpy as np
import pytest

from sdrstudio.dsp.espectro import DB_PISO, AnalisadorEspectro, quantizar_db, recortar_vista
from sdrstudio.dsp.filtros import (
    Decimador,
    FiltroFIR,
    Interpolador,
    Misturador,
    Reamostrador,
    bytes_para_complexo,
    complexo_para_bytes,
    projetar_passa_baixa,
)

RNG = np.random.default_rng(42)


def _blocos(x: np.ndarray, tamanhos: list[int]) -> list[np.ndarray]:
    partes, i = [], 0
    for t in tamanhos:
        partes.append(x[i : i + t])
        i += t
    partes.append(x[i:])
    return partes


def _sinal_complexo(n: int) -> np.ndarray:
    return (RNG.standard_normal(n) + 1j * RNG.standard_normal(n)).astype(np.complex64)


@pytest.mark.parametrize("taps", [7, 101])
def test_fir_em_blocos_igual_ao_inteiro(taps: int) -> None:
    x = _sinal_complexo(5000)
    h = projetar_passa_baixa(48_000, 5_000, 2_000, max_taps=taps).astype(np.float32)
    inteiro = FiltroFIR(h).processar(x)
    f = FiltroFIR(h)
    blocos = np.concatenate([f.processar(b) for b in _blocos(x, [1, 333, 1000, 17, 2048])])
    np.testing.assert_allclose(blocos, inteiro, rtol=1e-4, atol=1e-5)


@pytest.mark.parametrize("fator", [2, 5, 10])
def test_decimador_em_blocos_igual_ao_inteiro(fator: int) -> None:
    x = _sinal_complexo(20_000)
    h = projetar_passa_baixa(2_400_000, 100_000, 40_000)
    inteiro = Decimador(h, fator).processar(x)
    d = Decimador(h, fator)
    blocos = np.concatenate([d.processar(b) for b in _blocos(x, [3, 7, 4096, 1, 999, 5000])])
    assert len(inteiro) == len(blocos) == -(-len(x) // fator)
    np.testing.assert_allclose(blocos, inteiro, rtol=1e-4, atol=1e-5)


@pytest.mark.parametrize(
    ("entrada", "saida"), [(240_000, 48_000), (256_000, 48_000), (240_000, 19_000)]
)
def test_reamostrador_taxa_continuidade_e_tom(entrada: int, saida: int) -> None:
    n = entrada  # 1 segundo
    t = np.arange(n) / entrada
    tom = 1_000.0
    x = np.cos(2 * np.pi * tom * t).astype(np.float32)
    inteiro = Reamostrador(entrada, saida).processar(x)
    r = Reamostrador(entrada, saida)
    blocos = np.concatenate([r.processar(b) for b in _blocos(x, [1, 1234, 5000, 77])])
    np.testing.assert_allclose(blocos, inteiro, rtol=1e-4, atol=1e-4)
    assert abs(len(inteiro) - saida) <= 2
    # O tom continua em 1 kHz e com amplitude ~1 depois de reamostrar.
    trecho = inteiro[len(inteiro) // 4 :]
    espectro = np.abs(np.fft.rfft(trecho * np.hanning(len(trecho))))
    freqs = np.fft.rfftfreq(len(trecho), 1 / saida)
    assert abs(freqs[np.argmax(espectro)] - tom) < 5
    assert 0.9 < np.max(np.abs(trecho)) < 1.1


def test_interpolador_mantem_tom() -> None:
    taxa = 300_000
    x = np.exp(2j * np.pi * 10_000 * np.arange(8192) / taxa).astype(np.complex64)
    interp = Interpolador(8)
    y = np.concatenate([interp.processar(x[:4096]), interp.processar(x[4096:])])
    assert len(y) == 8 * len(x)
    trecho = y[2000:]
    espectro = np.abs(np.fft.fft(trecho * np.hanning(len(trecho))))
    freqs = np.fft.fftfreq(len(trecho), 1 / (8 * taxa))
    assert abs(freqs[np.argmax(espectro)] - 10_000) < 100


def test_misturador_fase_continua() -> None:
    taxa = 1_000_000
    x = np.ones(10_000, dtype=np.complex64)
    inteiro = Misturador(taxa, 12_345.0).processar(x)
    m = Misturador(taxa, 12_345.0)
    blocos = np.concatenate([m.processar(b) for b in _blocos(x, [100, 2000, 333])])
    np.testing.assert_allclose(blocos, inteiro, atol=2e-3)


def test_conversao_bytes_ida_e_volta() -> None:
    bytes_ = RNG.integers(0, 256, 4096, dtype=np.uint8)
    np.testing.assert_array_equal(complexo_para_bytes(bytes_para_complexo(bytes_)), bytes_)


def test_espectro_tom_em_zero_dbfs_no_bin_certo() -> None:
    taxa = 2_400_000
    n = 8192
    deslocamento = 300_000.0
    k = np.arange(taxa // 10)
    x = np.exp(2j * np.pi * deslocamento * k / taxa).astype(np.complex64)
    analisador = AnalisadorEspectro(n, media=0.0)
    quadros = analisador.processar(x, taxa)
    assert quadros, "deveria produzir pelo menos um quadro"
    db = quadros[-1]
    pico = int(np.argmax(db))
    freq_pico = (pico - n / 2) * taxa / n
    assert abs(freq_pico - deslocamento) <= taxa / n
    assert -1.5 < db[pico] < 0.5


def test_espectro_taxa_de_quadros() -> None:
    taxa = 2_400_000
    analisador = AnalisadorEspectro(4096, quadros_por_segundo=25)
    total = sum(len(analisador.processar(np.zeros(65536, np.complex64), taxa)) for _ in range(37))
    assert 23 <= total <= 27  # ~1 segundo de sinal


def test_recortar_vista_preserva_pico() -> None:
    db = np.full(8192, -100.0, dtype=np.float32)
    db[5000] = -20.0
    taxa, centro = 2_400_000.0, 100e6
    vista = recortar_vista(db, centro, taxa, centro - taxa / 2, centro + taxa / 2, 512)
    assert len(vista) == 512
    assert vista.max() == pytest.approx(-20.0)
    # Vista fora da faixa recebida: tudo no piso.
    fora = recortar_vista(db, centro, taxa, 200e6, 201e6, 100)
    assert np.all(fora == DB_PISO)
    q = quantizar_db(np.array([-200.0, -150.0, 10.0, 50.0]))
    assert list(q) == [0, 0, 255, 255]
