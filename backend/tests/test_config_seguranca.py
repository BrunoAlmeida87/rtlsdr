"""Configuração persistida e segurança do acesso remoto."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sdrstudio.config import ArmazemConfig
from sdrstudio.erros import ErroSDR
from sdrstudio.seguranca import (
    MAX_FALHAS,
    Seguranca,
    gerar_hash_senha,
    host_permitido,
    verificar_senha,
)


def test_padrao_e_gravacao(tmp_path: Path) -> None:
    arquivo = tmp_path / "config.json"
    armazem = ArmazemConfig(arquivo)
    assert armazem.obter().servidor.porta == 8740
    armazem.atualizar({"receptor": {"modo": "NFM"}, "interface": {"tema": "claro"}})
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    assert dados["receptor"]["modo"] == "NFM" and dados["interface"]["tema"] == "claro"
    # Mescla preserva o restante.
    assert dados["receptor"]["frequencia_hz"] == 97_500_000
    assert ArmazemConfig(arquivo).obter().receptor.modo == "NFM"


def test_validacao_com_mensagem_em_portugues(tmp_path: Path) -> None:
    armazem = ArmazemConfig(tmp_path / "c.json")
    with pytest.raises(ErroSDR) as info:
        armazem.atualizar({"localizacao": {"latitude": 123}})
    assert info.value.codigo == "CONFIG_INVALIDA"
    assert "localizacao.latitude" in info.value.mensagem
    assert armazem.obter().localizacao.latitude is None  # nada mudou


def test_arquivo_corrompido_usa_copia_de_seguranca(tmp_path: Path) -> None:
    arquivo = tmp_path / "config.json"
    armazem = ArmazemConfig(arquivo)
    armazem.atualizar({"receptor": {"modo": "AM"}})
    armazem.atualizar({"receptor": {"modo": "USB"}})  # cria .bak com AM
    arquivo.write_text("{ isto não é json", encoding="utf-8")
    recuperado = ArmazemConfig(arquivo)
    assert recuperado.obter().receptor.modo == "AM"
    assert recuperado.aviso_carga and "cópia de segurança" in recuperado.aviso_carga
    assert list(tmp_path.glob("config.corrompido-*.json"))


def test_arquivo_corrompido_sem_copia_volta_ao_padrao(tmp_path: Path) -> None:
    arquivo = tmp_path / "config.json"
    arquivo.write_text("[]", encoding="utf-8")
    armazem = ArmazemConfig(arquivo)
    assert armazem.obter().receptor.modo == "WFM"
    assert armazem.aviso_carga and "padrão" in armazem.aviso_carga


def test_interface_nunca_recebe_hash_da_senha(tmp_path: Path) -> None:
    armazem = ArmazemConfig(tmp_path / "c.json")
    armazem.modificar(
        lambda c: setattr(c.acesso_remoto, "senha_hash", gerar_hash_senha("segredo123"))
    )
    dados = armazem.obter().para_interface()
    assert "senha_hash" not in dados["acesso_remoto"]
    assert dados["acesso_remoto"]["senha_definida"] is True


def test_hash_de_senha() -> None:
    h = gerar_hash_senha("minha senha forte")
    assert h.startswith("scrypt$")
    assert verificar_senha("minha senha forte", h)
    assert not verificar_senha("outra", h)
    assert not verificar_senha("x", None)
    with pytest.raises(ErroSDR) as info:
        gerar_hash_senha("curta")
    assert info.value.codigo == "SENHA_FRACA"


def test_sessao_assinada_e_invalidada_ao_trocar_senha(tmp_path: Path) -> None:
    seg = Seguranca(tmp_path / "segredo.key")
    h1 = gerar_hash_senha("senha-numero-1")
    token = seg.criar_sessao(h1)
    assert seg.sessao_valida(token, h1)
    assert not seg.sessao_valida(token + "x", h1)
    assert not seg.sessao_valida(token, gerar_hash_senha("senha-numero-2"))
    # O segredo persiste entre reinícios: a sessão continua válida.
    assert Seguranca(tmp_path / "segredo.key").sessao_valida(token, h1)


def test_limite_de_tentativas(tmp_path: Path) -> None:
    seg = Seguranca(None)
    for _ in range(MAX_FALHAS):
        seg.verificar_bloqueio("10.0.0.5")
        seg.registrar_falha("10.0.0.5")
    with pytest.raises(ErroSDR) as info:
        seg.verificar_bloqueio("10.0.0.5")
    assert info.value.codigo == "MUITAS_TENTATIVAS"
    seg.verificar_bloqueio("10.0.0.6")  # outro endereço não é afetado


@pytest.mark.parametrize(
    ("host", "remoto", "esperado"),
    [
        ("localhost:8740", False, True),
        ("127.0.0.1:8740", False, True),
        ("[::1]:8740", False, True),
        ("192.168.0.10:8740", False, False),
        ("192.168.0.10:8740", True, True),
        ("site-malicioso.com", False, False),
        ("site-malicioso.com", True, False),
        (None, False, False),
    ],
)
def test_host_permitido(host: str | None, remoto: bool, esperado: bool) -> None:
    assert host_permitido(host, remoto) is esperado
