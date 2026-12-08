"""Aviões: mensagens Mode S/ADS-B, CPR, demodulador, rastreador e formatos de rede."""

from __future__ import annotations

import math

import numpy as np
import pytest

from sdrstudio.abas.avioes import modos
from sdrstudio.abas.avioes.demodulador import TAXA, DemoduladorModoS
from sdrstudio.abas.avioes.paises import pais
from sdrstudio.abas.avioes.rastreador import Rastreador
from sdrstudio.abas.avioes.rede import (
    LeitorBeast,
    ler_avr,
    ler_sbs,
    linha_avr,
    linha_sbs,
    quadro_beast,
)
from sdrstudio.dsp.filtros import complexo_para_bytes
from sdrstudio.sim import adsb


def h(texto: str) -> bytes:
    return bytes.fromhex(texto)


# ------------------------------------------------------------------ vetores conhecidos
# Exemplos do livro "The 1090 Megahertz Riddle" (Junzi Sun).
IDENT = "8D4840D6202CC371C32CE0576098"
POS_PAR = "8D40621D58C382D690C8AC2863A7"
POS_IMPAR = "8D40621D58C386435CC412692AD6"
VEL_SOLO = "8D485020994409940838175B284F"
VEL_AR = "8DA05F219B06B6AF189400CBC33F"


def test_identificacao() -> None:
    m = modos.decodificar(h(IDENT))
    assert m is not None
    assert m.icao_hex == "4840D6"
    assert m.tc == 4
    assert m.campos["indicativo"] == "KLM1023"


def test_posicao_global_e_local() -> None:
    par = modos.decodificar(h(POS_PAR))
    impar = modos.decodificar(h(POS_IMPAR))
    assert par is not None and impar is not None
    assert par.campos["altitude_ft"] == 38000
    _, f0, lat0, lon0 = par.campos["cpr"]
    _, f1, lat1, lon1 = impar.campos["cpr"]
    assert (f0, f1) == (0, 1)
    pos = modos.cpr_global(lat0, lon0, lat1, lon1, mais_recente_impar=False)
    assert pos is not None
    assert pos[0] == pytest.approx(52.2572, abs=1e-4)
    assert pos[1] == pytest.approx(3.91937, abs=1e-4)
    local = modos.cpr_local(lat0, lon0, False, 52.258, 3.918)
    assert local == pytest.approx(pos, abs=1e-6)


def test_velocidades() -> None:
    v = modos.decodificar(h(VEL_SOLO))
    assert v is not None
    assert v.campos["velocidade_kt"] == pytest.approx(159.2, abs=0.1)
    assert v.campos["rumo"] == pytest.approx(182.88, abs=0.1)
    assert v.campos["razao_subida_fpm"] == -832
    a = modos.decodificar(h(VEL_AR))
    assert a is not None
    assert a.campos["proa"] == pytest.approx(243.98, abs=0.1)
    assert a.campos["velocidade_ar_kt"] == 375
    assert a.campos["tipo_velocidade_ar"] == "TAS"
    assert a.campos["razao_subida_fpm"] == -2304


def test_nl() -> None:
    assert modos.nl(0.0) == 59
    assert modos.nl(52.2572) == 36
    assert modos.nl(87.0) == 2
    assert modos.nl(89.0) == 1


@pytest.mark.parametrize("bit", [5, 40, 60, 100, 111])
def test_corrige_um_bit(bit: int) -> None:
    bruto = bytearray(h(IDENT))
    bruto[bit // 8] ^= 0x80 >> (bit % 8)
    m = modos.decodificar(bytes(bruto))
    assert m is not None and m.corrigida
    assert m.campos["indicativo"] == "KLM1023"


def test_dois_bits_errados_sao_recusados() -> None:
    bruto = bytearray(h(IDENT))
    bruto[6] ^= 0x11
    assert modos.decodificar(bytes(bruto)) is None


def test_df11_e_respostas_com_endereco_sobreposto() -> None:
    icao = 0xE48F12
    m = modos.decodificar(adsb.df11(icao))
    assert m is not None and m.df == 11 and m.icao == icao
    df5 = adsb.df5(icao, "7700")
    assert modos.decodificar(df5) is None  # endereço desconhecido: recusa
    m5 = modos.decodificar(df5, {icao})
    assert m5 is not None and m5.campos["squawk"] == "7700"
    m4 = modos.decodificar(adsb.df4(icao, 36000), {icao})
    assert m4 is not None and m4.campos["altitude_ft"] == 36000


def test_altitude_gillham_cobre_a_faixa_valida() -> None:
    validas = {modos.altitude_gillham(ac) for ac in range(1 << 13) if not ac & 0x40} - {None}
    assert min(validas) == -1200 and max(validas) == 126_700  # type: ignore[type-var]
    assert len(validas) == 1280


def test_ida_e_volta_do_codificador_do_simulador() -> None:
    icao = 0xE40001
    ident = modos.decodificar(adsb.df17(icao, adsb.me_identificacao("SIM1234")))
    assert ident is not None and ident.campos["indicativo"] == "SIM1234"
    vel = modos.decodificar(adsb.df17(icao, adsb.me_velocidade(420, 135.0, -1280)))
    assert vel is not None
    assert vel.campos["velocidade_kt"] == pytest.approx(420, abs=1.5)
    assert vel.campos["rumo"] == pytest.approx(135.0, abs=0.5)
    assert vel.campos["razao_subida_fpm"] == -1280
    est = modos.decodificar(adsb.df17(icao, adsb.me_estado("7700", 1)))
    assert est is not None and est.campos["squawk"] == "7700"
    assert est.campos["emergencia"] == "emergência geral"
    for lat, lon in ((-23.55, -46.63), (-3.1, -60.0), (51.5, -0.12), (-33.9, 151.2)):
        p0 = modos.decodificar(adsb.df17(icao, adsb.me_posicao(lat, lon, 35000, False)))
        p1 = modos.decodificar(adsb.df17(icao, adsb.me_posicao(lat, lon, 35000, True)))
        assert p0 is not None and p1 is not None
        assert p0.campos["altitude_ft"] == 35000
        _, _, a0, o0 = p0.campos["cpr"]
        _, _, a1, o1 = p1.campos["cpr"]
        pos = modos.cpr_global(a0, o0, a1, o1, mais_recente_impar=True)
        assert pos is not None
        assert pos[0] == pytest.approx(lat, abs=2e-4) and pos[1] == pytest.approx(lon, abs=2e-4)


def test_paises() -> None:
    assert pais(0xE48000) == "Brasil"
    assert pais(0xE01000) == "Argentina"
    assert pais(0xA00001) == "Estados Unidos"
    assert pais(0xEFFFFF) is None


# ------------------------------------------------------------------ demodulador
def _sinal(
    mensagens: list[tuple[bytes, float]], n: int, ruido: float, semente: int = 3
) -> np.ndarray:
    rng = np.random.default_rng(semente)
    x = (rng.standard_normal(n) + 1j * rng.standard_normal(n)) * ruido / math.sqrt(2)
    for k, (msg, deslocamento) in enumerate(mensagens):
        env = adsb.renderizar(msg, TAXA, deslocamento)
        inicio = 2000 + k * 600
        x[inicio : inicio + len(env)] += env * 0.5 * np.exp(1j * rng.uniform(0, 2 * np.pi))
    return complexo_para_bytes(x.astype(np.complex64))


def test_demodulador_encontra_mensagens_com_ruido() -> None:
    icao = 0xE40ABC
    msgs = [
        adsb.df17(icao, adsb.me_identificacao("TST0001")),
        adsb.df17(icao, adsb.me_posicao(-23.5, -46.6, 12000, False)),
        adsb.df11(icao),
        adsb.df17(icao, adsb.me_velocidade(300, 90.0, 0)),
    ]
    iq = _sinal([(m, 0.0) for m in msgs], 8000, ruido=0.02)
    demod = DemoduladorModoS()
    achadas = [m for m, _, _ in demod.processar(iq)]
    assert achadas == msgs


def test_demodulador_em_blocos_e_fora_de_fase() -> None:
    icao = 0xE40ABD
    msgs = [adsb.df17(icao, adsb.me_identificacao(f"SIM{i:04d}")) for i in range(6)]
    # Deslocamentos de 0 a 0,3 amostra: o pulso cai entre duas amostras.
    iq = _sinal([(m, 0.06 * i) for i, m in enumerate(msgs)], 8000, ruido=0.02)
    demod = DemoduladorModoS()
    achadas = []
    for inicio in range(0, len(iq), 1000):  # blocos pequenos: mensagens cortadas no meio
        achadas += [m for m, _, _ in demod.processar(iq[inicio : inicio + 1000])]
    assert achadas == msgs


def test_so_ruido_nao_gera_mensagens() -> None:
    rng = np.random.default_rng(9)
    demod = DemoduladorModoS()
    total = 0
    for _ in range(30):  # ~1 s a 2 MS/s
        x = (rng.standard_normal(65536) + 1j * rng.standard_normal(65536)) * 0.05
        total += len(demod.processar(complexo_para_bytes(x.astype(np.complex64))))
    assert total == 0


# ------------------------------------------------------------------ rastreador
def _msg(bruto: bytes, instante: float, conhecidos: set[int] | None = None) -> modos.Mensagem:
    m = modos.decodificar(bruto, conhecidos or set())
    assert m is not None
    m.instante = instante
    return m


def test_rastreador_posicao_rastro_e_alcance() -> None:
    estacao = (-23.55, -46.63)
    r = Rastreador(lambda: estacao)
    icao = 0xE40100
    alcance: list[tuple[int, float]] = []
    r.ao_novo_alcance = lambda setor, d, a: alcance.append((setor, d))
    lat, lon = -23.0, -46.63  # ~61 km ao norte
    r.processar(_msg(adsb.df17(icao, adsb.me_identificacao("SDR1")), 100.0))
    r.processar(_msg(adsb.df17(icao, adsb.me_posicao(lat, lon, 30000, False)), 100.5))
    aviao = r.avioes[icao]
    assert aviao.lat is None  # ainda falta o par ímpar
    r.processar(_msg(adsb.df17(icao, adsb.me_posicao(lat, lon, 30000, True)), 101.0))
    assert aviao.lat == pytest.approx(lat, abs=1e-3)
    assert aviao.distancia_km == pytest.approx(61.2, abs=1.0)
    assert aviao.rumo_estacao is not None and aviao.rumo_estacao < 1.0
    assert alcance and alcance[0][0] == 0
    # Depois do par, cada mensagem nova é resolvida sozinha (decodificação local).
    lat2, lon2 = -23.01, -46.62
    r.processar(_msg(adsb.df17(icao, adsb.me_posicao(lat2, lon2, 30000, False)), 106.0))
    assert aviao.lat == pytest.approx(lat2, abs=1e-3)
    assert len(aviao.rastro) == 2
    # DF4 com endereço conhecido atualiza a altitude.
    r.processar(_msg(adsb.df4(icao, 31000), 107.0, {icao}))
    assert aviao.altitude_ft == 31000
    assert aviao.indicativo == "SDR1" and aviao.pais == "Brasil"
    # Some depois de 3 minutos sem mensagens.
    assert r.limpar(107.0 + 200)[0].icao == icao
    assert not r.avioes


def test_rastreador_recusa_salto_impossivel() -> None:
    r = Rastreador(lambda: None)
    icao = 0xE40200
    r.processar(_msg(adsb.df17(icao, adsb.me_posicao(-23.0, -46.0, 10000, False)), 10.0))
    r.processar(_msg(adsb.df17(icao, adsb.me_posicao(-23.0, -46.0, 10000, True)), 10.5))
    aviao = r.avioes[icao]
    assert aviao.lat is not None
    # 300 km em 1 segundo não é um avião.
    r.processar(_msg(adsb.df17(icao, adsb.me_posicao(-25.7, -46.0, 10000, False)), 11.5))
    assert aviao.lat == pytest.approx(-23.0, abs=1e-3)


# ------------------------------------------------------------------ formatos de rede
def test_beast_ida_e_volta_com_escape() -> None:
    msg = h(IDENT)
    quadro = quadro_beast(msg, 0x1A1A1A1A1A1A, -10.0)  # relógio cheio de 0x1A
    assert quadro.count(0x1A) > 2
    leitor = LeitorBeast()
    saida = []
    for i in range(0, len(quadro) * 2, 5):  # chega picado em pedaços de 5 bytes
        saida += leitor.alimentar((quadro * 2)[i : i + 5])
    assert [m for m, _, _ in saida] == [msg, msg]
    assert saida[0][2] == 0x1A1A1A1A1A1A
    assert saida[0][1] == pytest.approx(-10.0, abs=0.2)


def test_avr_e_sbs() -> None:
    assert ler_avr("*8D4840D6202CC371C32CE0576098;") == h(IDENT)
    assert ler_avr("@0123456789AB8D4840D6202CC371C32CE0576098;") == h(IDENT)
    assert ler_avr("*ZZ;") is None
    assert linha_avr(h(IDENT)) == b"*8D4840D6202CC371C32CE0576098;\n"
    linha = "MSG,3,1,1,4840D6,1,2026/12/08,01:02:03.000,2026/12/08,01:02:03.000,,38000,,,52.25720,3.91937,,,0,0,0,0"
    d = ler_sbs(linha)
    assert d == {
        "icao": 0x4840D6,
        "tipo": "3",
        "altitude_ft": 38000,
        "lat": 52.2572,
        "lon": 3.91937,
        "no_solo": False,
    }
    m = _msg(h(IDENT), 1.0)
    sbs = linha_sbs(m, object())
    assert sbs is not None and sbs.startswith(b"MSG,1,") and b"KLM1023" in sbs
