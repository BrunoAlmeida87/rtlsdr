"""RDS em nível de bits: códigos de bloco, síndrome e decodificação de grupos."""

from __future__ import annotations

import datetime as dt

from sdrstudio.dsp.demod.rds import DecodificadorRDS
from sdrstudio.dsp.demod.rds_tabelas import (
    OFFSET,
    SINDROME,
    caractere,
    codificar_texto,
    data_para_mjd,
    mjd_para_data,
    montar_bloco,
    sindrome,
)
from sdrstudio.sim.rds_codificador import FonteBitsRDS


def test_sindromes_conhecidas() -> None:
    # Valores de referência usados por decodificadores RDS conhecidos (gr-rds).
    assert SINDROME == {"A": 383, "B": 14, "C": 303, "Cp": 748, "D": 663}


def test_bloco_valido_tem_sindrome_do_tipo() -> None:
    for tipo in OFFSET:
        for dado in (0x0000, 0x1234, 0xFFFF, 0xB2A1):
            assert sindrome(montar_bloco(dado, tipo), 26) == SINDROME[tipo]


def test_um_bit_errado_muda_a_sindrome() -> None:
    bloco = montar_bloco(0xB2A1, "A")
    for bit in range(26):
        assert sindrome(bloco ^ (1 << bit), 26) != SINDROME["A"]


def test_caracteres_portugues_ida_e_volta() -> None:
    texto = "Ação É çÃõ"
    codigos = codificar_texto(texto, len(texto))
    assert "".join(caractere(c) for c in codigos) == texto


def test_mjd() -> None:
    assert mjd_para_data(data_para_mjd(2026, 12, 7)) == (2026, 12, 7)
    assert data_para_mjd(1858, 11, 17) == 0


def _alimentar(decodificador: DecodificadorRDS, bits: list[int]) -> None:
    for bit in bits:
        decodificador._processar_bit(bit)


def test_decodifica_ps_rt_e_relogio_a_partir_dos_bits() -> None:
    fonte = FonteBitsRDS(pi=0xB2A1, pty=1, ps="NOTICIAS", rt="Previsão: sol", relogio=True)
    dec = DecodificadorRDS(240_000)
    # Começa no meio de um bloco para exercitar a sincronização.
    bits = fonte.bits(104 * 40)
    fonte._minuto_enviado = None  # força um novo grupo de relógio (4A)
    bits += fonte.bits(104 * 4)
    _alimentar(dec, bits[13:])
    estado = dec.estado()
    assert estado["sincronizado"]
    assert estado["pi"] == "B2A1"
    assert estado["ps"] == "NOTICIAS"
    assert estado["rt"] == "Previsão: sol"
    assert estado["pty_nome"] == "Notícias"
    agora = dt.datetime.now().astimezone()
    assert estado["ct"] is not None and estado["ct"].startswith(f"{agora.year:04d}-")
    assert estado["qualidade"] == 100


def test_perde_sincronismo_com_ruido() -> None:
    import random

    fonte = FonteBitsRDS(pi=0x1234, pty=0, ps="X", rt="Y")
    dec = DecodificadorRDS(240_000)
    _alimentar(dec, fonte.bits(104 * 10))
    assert dec.sincronizado
    aleatorio = random.Random(1)
    _alimentar(dec, [aleatorio.randint(0, 1) for _ in range(26 * 120)])
    assert not dec.sincronizado
