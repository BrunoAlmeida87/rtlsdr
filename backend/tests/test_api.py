"""API HTTP/WebSocket com o dongle simulado."""

from __future__ import annotations

import json
import struct
import time

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from sdrstudio.app import criar_app
from sdrstudio.contexto import Contexto


@pytest.fixture
def cliente(contexto_sim: Contexto):  # type: ignore[no-untyped-def]
    with TestClient(criar_app(contexto_sim)) as c:
        yield c


def test_sistema_e_dispositivos(cliente: TestClient) -> None:
    r = cliente.get("/api/sistema")
    assert r.status_code == 200
    dados = r.json()
    assert dados["simulador"] is True and dados["local"] is True
    r = cliente.get("/api/dispositivos")
    ids = [d["id"] for d in r.json()["dispositivos"]]
    assert "sim:0" in ids
    assert 2_400_000 in r.json()["taxas"]


def test_host_desconhecido_e_recusado(cliente: TestClient) -> None:
    r = cliente.get("/api/sistema", headers={"Host": "site-malicioso.com"})
    assert r.status_code == 403
    assert r.json()["erro"]["codigo"] == "ORIGEM_RECUSADA"


def test_websocket_de_outra_origem_e_recusado(cliente: TestClient) -> None:
    with (
        pytest.raises(WebSocketDisconnect) as info,
        cliente.websocket_connect(
            "/ws/eventos", headers={"Origin": "http://site-malicioso.com"}
        ) as ws,
    ):
        ws.receive_text()
    assert info.value.code == 4403


def test_erro_de_validacao_em_portugues(cliente: TestClient) -> None:
    r = cliente.patch("/api/config", json={"localizacao": {"latitude": 999}})
    assert r.status_code == 400
    erro = r.json()["erro"]
    assert erro["codigo"] == "CONFIG_INVALIDA" and "latitude" in erro["mensagem"]
    r = cliente.patch("/api/config", json={"dongles": {"sim:0": {"taxa_amostragem": 123}}})
    assert r.json()["erro"]["codigo"] == "TAXA_INVALIDA"
    r = cliente.patch("/api/config", json={"acesso_remoto": {"ativo": True}})
    assert r.status_code == 400


def test_config_ida_e_volta(cliente: TestClient) -> None:
    r = cliente.patch(
        "/api/config", json={"localizacao": {"latitude": -23.55, "longitude": -46.63}}
    )
    assert r.status_code == 200
    assert cliente.get("/api/config").json()["localizacao"]["latitude"] == -23.55


def test_receptor_liga_transmite_e_desliga(cliente: TestClient) -> None:
    r = cliente.post("/api/receptor/iniciar", json={})
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "rodando"
    assert r.json()["dispositivo"]["id"] == "sim:0"
    with cliente.websocket_connect("/ws/receptor") as ws:
        primeira = json.loads(ws.receive_text())
        assert primeira["tipo"] == "estado"
        ws.send_text(
            json.dumps({"cmd": "vista", "inicio_hz": 96.5e6, "fim_hz": 98.5e6, "pontos": 500})
        )
        ws.send_text(json.dumps({"cmd": "sintonizar", "frequencia_hz": 97_500_000}))
        tipos: set[int] = set()
        medicao = None
        limite = time.monotonic() + 15
        while time.monotonic() < limite and (
            len(tipos) < 2 or medicao is None or not medicao["rds"]["ps"]
        ):
            msg = ws.receive()
            if msg.get("bytes"):
                dados = msg["bytes"]
                tipo = dados[0]
                tipos.add(tipo)
                if tipo == 1:
                    _, _, pontos, _, inicio, fim = struct.unpack_from("<BBHIdd", dados)
                    if inicio == 96.5e6:
                        assert pontos == 500 and len(dados) == 24 + 500
                elif tipo == 2:
                    _, canais, _, taxa, quadros = struct.unpack_from("<BBHII", dados)
                    assert taxa == 48_000 and len(dados) == 12 + 2 * canais * quadros
            elif msg.get("text"):
                m = json.loads(msg["text"])
                if m["tipo"] == "medicao":
                    medicao = m
        assert tipos == {1, 2}
        assert medicao is not None and medicao["rds"]["ps"] == "SIMULA97"
        assert medicao["nivel_db"] > -30
    r = cliente.post("/api/receptor/parar")
    assert r.json()["estado"] == "parado"


def test_comandos_do_receptor(cliente: TestClient) -> None:
    r = cliente.post("/api/receptor/comando", json={"cmd": "modo", "modo": "AM"})
    assert r.json()["modo"] == "AM" and r.json()["largura_hz"] == 10_000
    r = cliente.post("/api/receptor/comando", json={"cmd": "largura", "largura_hz": 999_999})
    assert r.json()["largura_hz"] == 20_000  # limitado ao máximo do modo
    r = cliente.post(
        "/api/receptor/comando", json={"cmd": "sintonizar", "frequencia_hz": 3_000_000_000}
    )
    assert r.status_code == 400 and r.json()["erro"]["codigo"] == "FREQUENCIA_INVALIDA"
    r = cliente.post("/api/receptor/comando", json={"cmd": "inexistente"})
    assert r.status_code == 400


def test_transferencia_do_dongle_pede_confirmacao(
    contexto_sim: Contexto, cliente: TestClient
) -> None:
    outra = contexto_sim.gerenciador.adquirir("avioes", "Aviões")
    r = cliente.post("/api/receptor/iniciar", json={})
    assert r.status_code == 409
    assert r.json()["erro"]["codigo"] == "DONGLE_OCUPADO"
    assert "Aviões" in r.json()["erro"]["mensagem"]
    r = cliente.post("/api/receptor/iniciar", json={"forcar": True})
    assert r.status_code == 200 and r.json()["estado"] == "rodando"
    assert not outra.ativa
    cliente.post("/api/receptor/parar")


def test_memorias_crud(cliente: TestClient) -> None:
    r = cliente.post(
        "/api/receptor/memorias",
        json={
            "nome": "Torre",
            "frequencia_hz": 118_100_000,
            "modo": "AM",
            "largura_hz": 10_000,
            "grupo": "Aviação",
        },
    )
    assert r.status_code == 201
    mem = r.json()
    r = cliente.patch(f"/api/receptor/memorias/{mem['id']}", json={"favorito": True})
    assert r.json()["favorito"] is True
    lista = cliente.get("/api/receptor/memorias").json()["memorias"]
    assert [m["nome"] for m in lista] == ["Torre"]
    assert cliente.delete(f"/api/receptor/memorias/{mem['id']}").status_code == 204
    r = cliente.delete(f"/api/receptor/memorias/{mem['id']}")
    assert r.status_code == 404 and r.json()["erro"]["codigo"] == "NAO_ENCONTRADO"
    r = cliente.post(
        "/api/receptor/memorias",
        json={"nome": "", "frequencia_hz": 1, "modo": "XX", "largura_hz": 1},
    )
    assert r.status_code == 400


def test_acesso_remoto_exige_senha(contexto_sim: Contexto, cliente: TestClient) -> None:
    r = cliente.put("/api/acesso-remoto", json={"ativo": True})
    assert r.json()["erro"]["codigo"] == "SENHA_NAO_DEFINIDA"
    assert cliente.post("/api/acesso-remoto/senha", json={"senha": "curta"}).status_code == 400
    assert (
        cliente.post("/api/acesso-remoto/senha", json={"senha": "senha-boa-123"}).status_code == 200
    )
    assert cliente.put("/api/acesso-remoto", json={"ativo": True}).status_code == 200

    app = criar_app(contexto_sim)
    with TestClient(
        app, client=("192.168.0.50", 5000), base_url="http://192.168.0.10:8740"
    ) as celular:
        assert celular.get("/api/sessao").json() == {
            "autenticado": False,
            "requer_senha": True,
            "local": False,
        }
        assert celular.get("/api/config").status_code == 401
        assert celular.get("/").status_code in (200, 503)  # a tela de login carrega
        r = celular.post("/api/sessao/entrar", json={"senha": "errada"})
        assert r.json()["erro"]["codigo"] == "SENHA_INCORRETA"
        r = celular.post("/api/sessao/entrar", json={"senha": "senha-boa-123"})
        assert r.status_code == 200
        assert celular.get("/api/config").status_code == 200
        # Ações sensíveis continuam só no computador.
        assert (
            celular.post("/api/acesso-remoto/senha", json={"senha": "outra-senha-1"}).status_code
            == 403
        )

    cliente.put("/api/acesso-remoto", json={"ativo": False})
    with TestClient(
        app, client=("192.168.0.50", 5000), base_url="http://192.168.0.10:8740"
    ) as celular:
        r = celular.get("/api/sistema")
        assert r.status_code == 403
