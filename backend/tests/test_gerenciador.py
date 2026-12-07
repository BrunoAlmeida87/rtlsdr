"""Gerenciador de dispositivos: exclusividade, transferência, prioridade, vários dongles, reconexão."""

from __future__ import annotations

import time

import pytest

from sdrstudio.config import ArmazemConfig
from sdrstudio.dispositivo import gerenciador as mod_ger
from sdrstudio.dispositivo.gerenciador import PRIORIDADE_AGENDADA, GerenciadorDispositivos
from sdrstudio.erros import ErroSDR, erro_de_libusb
from sdrstudio.eventos import BarramentoEventos

from .conftest import DriverFalso


def _ger(
    config: ArmazemConfig, eventos: BarramentoEventos, ids=("falso:1",)
) -> tuple[GerenciadorDispositivos, DriverFalso]:
    driver = DriverFalso(ids)
    g = GerenciadorDispositivos([driver], config, eventos)
    g.iniciar()
    return g, driver


def _esperar(condicao, limite: float = 5.0) -> None:  # type: ignore[no-untyped-def]
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        if condicao():
            return
        time.sleep(0.05)
    raise AssertionError("condição não atingida a tempo")


def test_concessao_basica_e_fluxo(config, eventos) -> None:  # type: ignore[no-untyped-def]
    g, driver = _ger(config, eventos)
    try:
        c = g.adquirir("receptor", "Receptor", frequencia_hz=100_000_000)
        assert c.ativa and c.dispositivo_id == "falso:1"
        assinatura = c.assinar("teste")
        driver.abertos["falso:1"].emitir(512)
        bloco = assinatura.obter(timeout=1)
        assert bloco is not None and bloco.frequencia_hz == 100_000_000 and bloco.amostras == 512
        # Aplicar nova frequência reflete nos próximos blocos.
        c.aplicar(frequencia_hz=101_000_000)
        driver.abertos["falso:1"].emitir(512)
        assert assinatura.obter(timeout=1).frequencia_hz == 101_000_000  # type: ignore[union-attr]
        c.liberar()
        assert not c.ativa
        assert assinatura.encerrada
    finally:
        g.encerrar()


def test_ocupado_sem_confirmacao_e_transferencia_com_confirmacao(config, eventos) -> None:  # type: ignore[no-untyped-def]
    g, _ = _ger(config, eventos)
    revogacoes: list[str] = []
    try:
        primeira = g.adquirir("avioes", "Aviões", ao_revogar=revogacoes.append)
        with pytest.raises(ErroSDR) as info:
            g.adquirir("receptor", "Receptor")
        assert info.value.codigo == "DONGLE_OCUPADO"
        assert "Aviões" in info.value.mensagem
        segunda = g.adquirir("receptor", "Receptor", forcar=True)
        assert segunda.ativa and not primeira.ativa
        assert revogacoes and "Receptor" in revogacoes[0]
        with pytest.raises(ErroSDR):
            primeira.aplicar(frequencia_hz=100_000_000)
    finally:
        g.encerrar()


def test_tarefa_agendada_nao_e_interrompida(config, eventos) -> None:  # type: ignore[no-untyped-def]
    g, _ = _ger(config, eventos)
    try:
        g.adquirir("satelites", "Satélites", prioridade=PRIORIDADE_AGENDADA)
        with pytest.raises(ErroSDR) as info:
            g.adquirir("receptor", "Receptor", forcar=True)
        assert info.value.codigo == "DONGLE_RESERVADO"
        # Já uma tarefa agendada pode tomar o dongle de uma interativa.
        g2, _ = _ger(config, eventos, ("falso:9",))
        g2.adquirir("receptor", "Receptor")
        tarefa = g2.adquirir("satelites", "Satélites", prioridade=PRIORIDADE_AGENDADA, forcar=True)
        assert tarefa.ativa
        g2.encerrar()
    finally:
        g.encerrar()


def test_dois_dongles_permitem_abas_simultaneas(config, eventos) -> None:  # type: ignore[no-untyped-def]
    g, _ = _ger(config, eventos, ("falso:A", "falso:B"))
    try:
        a = g.adquirir("receptor", "Receptor")
        b = g.adquirir("avioes", "Aviões")
        assert {a.dispositivo_id, b.dispositivo_id} == {"falso:A", "falso:B"}
        assert a.ativa and b.ativa
        # Escolha explícita por número de série.
        with pytest.raises(ErroSDR) as info:
            g.adquirir("navios", "Navios", preferencia="falso:A")
        assert info.value.codigo == "DONGLE_OCUPADO"
    finally:
        g.encerrar()


def test_dongle_padrao_da_configuracao(config, eventos) -> None:  # type: ignore[no-untyped-def]
    config.atualizar({"dispositivo_padrao": "falso:B"})
    g, _ = _ger(config, eventos, ("falso:A", "falso:B"))
    try:
        assert g.adquirir("receptor", "Receptor").dispositivo_id == "falso:B"
    finally:
        g.encerrar()


def test_sem_dongle(config, eventos) -> None:  # type: ignore[no-untyped-def]
    g, _ = _ger(config, eventos, ())
    try:
        with pytest.raises(ErroSDR) as info:
            g.adquirir("receptor", "Receptor")
        assert info.value.codigo == "DONGLE_NAO_ENCONTRADO"
    finally:
        g.encerrar()


def test_frequencia_fora_da_faixa(config, eventos) -> None:  # type: ignore[no-untyped-def]
    g, _ = _ger(config, eventos)
    try:
        with pytest.raises(ErroSDR) as info:
            g.adquirir("receptor", "Receptor", frequencia_hz=2_000_000_000)
        assert info.value.codigo == "FREQUENCIA_INVALIDA"
    finally:
        g.encerrar()


def test_configuracao_do_dongle_e_aplicada(config, eventos) -> None:  # type: ignore[no-untyped-def]
    config.atualizar(
        {"dongles": {"falso:1": {"ganho_db": 40.0, "ppm": 3, "taxa_amostragem": 2_048_000}}}
    )
    g, driver = _ger(config, eventos)
    try:
        c = g.adquirir("receptor", "Receptor")
        p = driver.abertos["falso:1"].params
        assert p is not None and p.ganho_db == pytest.approx(40.2) and p.ppm == 3
        assert p.taxa_amostragem == 2_048_000
        config.atualizar({"dongles": {"falso:1": {"ganho_auto": True}}})
        g.reaplicar_config()
        assert driver.abertos["falso:1"].params.ganho_db is None  # type: ignore[union-attr]
        assert c.parametros.ganho_db is None
    finally:
        g.encerrar()


def test_desconexao_e_reconexao(config, eventos, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(mod_ger, "INTERVALO_RECONEXAO", 0.1)
    g, driver = _ger(config, eventos)
    erros: list[ErroSDR] = []
    reconectou: list[bool] = []
    try:
        c = g.adquirir(
            "receptor",
            "Receptor",
            ao_erro=erros.append,
            ao_reconectar=lambda: reconectou.append(True),
        )
        original = driver.abertos["falso:1"]
        driver.presentes = []  # cabo removido
        original.falhar()
        assert erros and erros[0].codigo == "DONGLE_DESCONECTADO"
        _esperar(lambda: original.fechado)
        assert c.ativa  # a concessão continua
        driver.presentes = ["falso:1"]  # cabo de volta
        _esperar(lambda: bool(reconectou))
        novo = driver.abertos["falso:1"]
        assert novo is not original and novo.transmitindo
        assert novo.params is not None and novo.params.frequencia_hz == c.parametros.frequencia_hz
    finally:
        g.encerrar()


def test_dongle_ocioso_fecha_e_desliga_bias_tee(config, eventos, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(mod_ger, "SEGUNDOS_OCIOSO_ANTES_DE_FECHAR", 0.2)
    g, driver = _ger(config, eventos)
    try:
        c = g.adquirir("receptor", "Receptor")
        g.definir_bias_tee("falso:1", True)
        dispositivo = driver.abertos["falso:1"]
        assert dispositivo.bias_tee
        c.liberar()
        _esperar(lambda: dispositivo.fechado)
        assert not dispositivo.bias_tee
        assert g.listar(atualizar=False)[0]["bias_tee"] is False
    finally:
        g.encerrar()


def test_encerrar_revoga_e_fecha(config, eventos) -> None:  # type: ignore[no-untyped-def]
    g, driver = _ger(config, eventos)
    motivos: list[str] = []
    g.adquirir("receptor", "Receptor", ao_revogar=motivos.append)
    g.encerrar()
    assert motivos and driver.abertos["falso:1"].fechado


@pytest.mark.parametrize(
    ("codigo", "esperado"),
    [
        (-3, "DONGLE_ACESSO_NEGADO"),
        (-4, "DONGLE_DESCONECTADO"),
        (-6, "DONGLE_EM_USO_EXTERNO"),
        (-12, "DRIVER_USB_INCORRETO"),
        (-99, "DONGLE_FALHA"),
    ],
)
def test_erros_libusb_traduzidos(codigo: int, esperado: str) -> None:
    erro = erro_de_libusb(codigo, "abertura")
    assert erro.codigo == esperado
    assert erro.mensagem and erro.dica
