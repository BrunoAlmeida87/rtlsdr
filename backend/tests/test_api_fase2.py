"""API da fase 2: decodificadores, Aviões, Navios e Sensores."""

from __future__ import annotations

import json
import time

import pytest
from starlette.testclient import TestClient

from sdrstudio.app import criar_app
from sdrstudio.contexto import Contexto


@pytest.fixture
def cliente(contexto_sim: Contexto):  # type: ignore[no-untyped-def]
    with TestClient(criar_app(contexto_sim)) as c:
        yield c


def test_lista_de_decodificadores(cliente: TestClient) -> None:
    r = cliente.get("/api/decodificadores")
    assert r.status_code == 200
    dados = r.json()
    ids = {d["programa"]["id"] for d in dados["decodificadores"]}
    assert ids == {"ais-catcher", "rtl_433"}
    for d in dados["decodificadores"]:
        assert d["programa"]["pacote"]["sha256"]
        assert "situacao" in d and "encontrado" in d["situacao"]
    assert cliente.post("/api/decodificadores/verificar").status_code == 200
    assert cliente.get("/api/decodificadores/inexistente/instalar").status_code in (404, 405)


def test_instalar_exige_confirmacao_e_plataforma(cliente: TestClient) -> None:
    r = cliente.post("/api/decodificadores/rtl_433/instalar", json={})
    assert r.json()["erro"]["codigo"] == "CONFIRMACAO_NECESSARIA"
    r = cliente.post("/api/decodificadores/rtl_433/instalar", json={"confirmar": True})
    import sys

    if sys.platform != "win32":
        assert r.json()["erro"]["codigo"] == "INSTALACAO_NAO_SUPORTADA"


def test_caminho_do_decodificador(cliente: TestClient, tmp_path) -> None:  # type: ignore[no-untyped-def]
    r = cliente.put("/api/decodificadores/ais-catcher", json={"caminho": str(tmp_path / "x")})
    assert r.status_code == 400 and "não existe" in r.json()["erro"]["mensagem"]
    r = cliente.put(
        "/api/decodificadores/ais-catcher", json={"caminho": "", "argumentos_extras": '-p "3'}
    )
    assert r.json()["erro"]["codigo"] == "CONFIG_INVALIDA"
    r = cliente.put(
        "/api/decodificadores/ais-catcher",
        json={"caminho": str(tmp_path), "argumentos_extras": "-p 3"},
    )
    assert r.status_code == 200
    assert r.json()["caminho_configurado"] == str(tmp_path)
    assert r.json()["situacao"]["encontrado"] is False
    # O PATCH genérico não pode mudar o que é executado.
    r = cliente.patch("/api/config", json={"decodificadores": {"rtl_433": {"caminho": "/bin/sh"}}})
    assert r.status_code == 400


def test_acoes_de_decodificador_so_no_computador(
    contexto_sim: Contexto, cliente: TestClient
) -> None:
    cliente.post("/api/acesso-remoto/senha", json={"senha": "senha-boa-123"})
    cliente.put("/api/acesso-remoto", json={"ativo": True})
    app = criar_app(contexto_sim)
    with TestClient(
        app, client=("192.168.0.50", 5000), base_url="http://192.168.0.10:8740"
    ) as celular:
        celular.post("/api/sessao/entrar", json={"senha": "senha-boa-123"})
        assert celular.get("/api/decodificadores").status_code == 200
        r = celular.put("/api/decodificadores/rtl_433", json={"caminho": "/bin"})
        assert r.status_code == 403
        r = celular.post("/api/decodificadores/rtl_433/instalar", json={"confirmar": True})
        assert r.status_code == 403
    cliente.put("/api/acesso-remoto", json={"ativo": False})


def test_avioes_api_e_websocket(contexto_sim: Contexto, cliente: TestClient) -> None:
    cliente.patch("/api/config", json={"localizacao": {"latitude": -23.55, "longitude": -46.63}})
    r = cliente.post("/api/avioes/iniciar", json={})
    assert r.status_code == 200 and r.json()["estado"] == "rodando"
    try:
        with cliente.websocket_connect("/ws/avioes") as ws:
            tipos = [json.loads(ws.receive_text())["tipo"] for _ in range(3)]
            assert tipos == ["estado", "rastros", "avioes"]
            limite = time.monotonic() + 20
            com_posicao = 0
            while time.monotonic() < limite and com_posicao < 3:
                msg = json.loads(ws.receive_text())
                if msg["tipo"] == "avioes":
                    com_posicao = sum(1 for a in msg["avioes"] if a["lat"] is not None)
            assert com_posicao >= 3
        estado = cliente.get("/api/avioes/estado").json()
        assert estado["estacao"] == {"lat": -23.55, "lon": -46.63}
        assert estado["dispositivo"]["id"] == "sim:0"
        # O Receptor pede o dongle: precisa confirmar a transferência.
        r = cliente.post("/api/receptor/iniciar", json={})
        assert r.json()["erro"]["codigo"] == "DONGLE_OCUPADO"
        assert "Aviões" in r.json()["erro"]["mensagem"]
    finally:
        assert cliente.post("/api/avioes/parar").json()["estado"] == "parado"
    est = cliente.get("/api/avioes/estatisticas").json()
    assert len(est["alcance"]) == 36 and any(s["distancia_km"] for s in est["alcance"])
    vistos = cliente.get("/api/avioes/historico?horas=1").json()["avioes"]
    assert vistos
    icao = vistos[0]["icao"]
    posicoes = cliente.get(f"/api/avioes/historico/{icao}").json()["posicoes"]
    assert isinstance(posicoes, list)
    assert cliente.delete("/api/avioes/alcance").status_code == 204
    assert not any(
        s["distancia_km"] for s in cliente.get("/api/avioes/estatisticas").json()["alcance"]
    )


def test_situacao_das_abas(cliente: TestClient) -> None:
    r = cliente.get("/api/abas")
    assert r.status_code == 200
    abas = r.json()["abas"]
    assert set(abas) == {"avioes", "navios", "sensores"}
    assert all(a["estado"] == "parado" for a in abas.values())
    cliente.post("/api/avioes/iniciar", json={})
    try:
        assert cliente.get("/api/abas").json()["abas"]["avioes"]["estado"] == "rodando"
        assert cliente.get("/api/abas").json()["abas"]["avioes"]["dispositivo"]["id"] == "sim:0"
    finally:
        cliente.post("/api/avioes/parar")


def test_avioes_pela_rede_sem_servidor(contexto_sim: Contexto, cliente: TestClient) -> None:
    cliente.patch(
        "/api/config",
        json={
            "avioes": {
                "fonte": "rede",
                "rede_host": "127.0.0.1",
                "rede_porta": 9,
                "rede_formato": "beast",
            }
        },
    )
    r = cliente.post("/api/avioes/iniciar", json={})
    assert r.json()["estado"] == "rodando"
    limite = time.monotonic() + 10
    while time.monotonic() < limite and not cliente.get("/api/avioes/estado").json()["mensagem"]:
        time.sleep(0.1)
    estado = cliente.get("/api/avioes/estado").json()
    assert estado["fonte"] == "rede" and estado["dispositivo"] is None
    assert "Não foi possível conectar a 127.0.0.1:9" in estado["mensagem"]
    cliente.post("/api/avioes/parar")


def test_navios_e_sensores_sem_decodificador(
    cliente: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,  # type: ignore[no-untyped-def]
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    for aba, nome in (("navios", "AIS-catcher"), ("sensores", "rtl_433")):
        r = cliente.post(f"/api/{aba}/iniciar", json={})
        assert r.status_code == 424
        erro = r.json()["erro"]
        assert erro["codigo"] == "DECODIFICADOR_NAO_ENCONTRADO" and nome in erro["mensagem"]
        assert "Configurações" in erro["dica"]
        assert cliente.get(f"/api/{aba}/estado").json()["estado"] == "parado"
        assert cliente.get(f"/api/{aba}/registro").json() == {"linhas": []}
    assert cliente.get("/api/sensores").json() == {"sensores": []}
    assert cliente.get("/api/navios/historico").json() == {"navios": []}


def test_config_fase2_e_senha_mqtt(cliente: TestClient) -> None:
    r = cliente.patch(
        "/api/config",
        json={"sensores": {"mqtt_ativo": True, "mqtt_host": "10.0.0.2", "mqtt_senha": "abc123"}},
    )
    assert r.status_code == 200
    assert r.json()["sensores"]["mqtt_senha"] == ""
    assert r.json()["sensores"]["mqtt_senha_definida"] is True
    # Enviar a senha vazia mantém a atual.
    r = cliente.patch("/api/config", json={"sensores": {"mqtt_porta": 1884, "mqtt_senha": ""}})
    assert r.json()["sensores"]["mqtt_senha_definida"] is True
    # Vírgula quebraria as opções do rtl_433: é recusada.
    r = cliente.patch("/api/config", json={"sensores": {"mqtt_usuario": "a,b"}})
    assert r.status_code == 400
    r = cliente.patch("/api/config", json={"sensores": {"frequencias_mhz": []}})
    assert r.status_code == 400
    r = cliente.patch(
        "/api/config", json={"mapa": {"url_blocos": "https://exemplo/{z}/{x}/{y}.png"}}
    )
    assert r.json()["mapa"]["url_blocos"].startswith("https://exemplo")
