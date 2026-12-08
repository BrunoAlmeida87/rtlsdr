"""Infraestrutura dos decodificadores externos: catálogo, localizador, subprocesso,
instalador, servidor rtl_tcp e as abas Navios/Sensores com um decodificador falso."""

from __future__ import annotations

import asyncio
import hashlib
import io
import os
import shutil
import socket
import struct
import sys
import time
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest

from sdrstudio.config import ArmazemConfig
from sdrstudio.contexto import Contexto
from sdrstudio.decodificadores import instalador
from sdrstudio.decodificadores import localizador as modulo_localizador
from sdrstudio.decodificadores.catalogo import PROGRAMAS, PacoteWindows, Programa
from sdrstudio.decodificadores.localizador import Localizador, motivo_saida_windows
from sdrstudio.decodificadores.processo import ProcessoGerenciado
from sdrstudio.decodificadores.rtl_tcp import ServidorRtlTcp, numero_tuner
from sdrstudio.dispositivo.gerenciador import GerenciadorDispositivos
from sdrstudio.dispositivo.simulador import DriverSimulador
from sdrstudio.erros import ErroSDR
from sdrstudio.eventos import BarramentoEventos

FALSO = Path(__file__).parent / "falsos" / "decodificador_falso.py"
POSIX = sys.platform != "win32"


def esperar(condicao: Callable[[], bool], segundos: float = 10.0) -> bool:
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        if condicao():
            return True
        time.sleep(0.05)
    return condicao()


# ------------------------------------------------------------------ catálogo
def test_catalogo_tem_versoes_e_hashes_conferiveis() -> None:
    for p in PROGRAMAS.values():
        assert p.versao and p.licenca and p.site.startswith("https://")
        assert p.windows_x64 is not None
        assert p.windows_x64.url.startswith("https://github.com/")
        assert p.versao in p.windows_x64.url
        assert len(p.windows_x64.sha256) == 64
        int(p.windows_x64.sha256, 16)
        assert p.windows_x64.tamanho > 100_000


# ------------------------------------------------------------------ localizador
def _executavel(pasta: Path, nome: str) -> Path:
    alvo = pasta / nome
    texto = FALSO.read_text(encoding="utf-8").split("\n", 1)[1]
    alvo.write_text(f"#!{sys.executable}\n{texto}", encoding="utf-8")
    alvo.chmod(0o755)
    return alvo


@pytest.mark.skipif(not POSIX, reason="executa um script com shebang")
def test_localizador_ordem_e_versao(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ais = PROGRAMAS["ais-catcher"]
    rtl = PROGRAMAS["rtl_433"]
    instalados = tmp_path / "instalados"
    loc = Localizador(instalados)
    monkeypatch.setenv("PATH", str(tmp_path / "vazio"))
    assert not loc.localizar(ais).encontrado

    # Instalado pelo SDR Studio.
    (instalados / "rtl_433").mkdir(parents=True)
    _executavel(instalados / "rtl_433", "rtl_433")
    s = loc.localizar(rtl)
    assert s.encontrado and s.origem == "instalado" and s.versao == "25.12"
    assert not s.versao_diferente

    # No PATH do sistema.
    sistema = tmp_path / "bin"
    sistema.mkdir()
    _executavel(sistema, "AIS-catcher")
    monkeypatch.setenv("PATH", str(sistema))
    s = loc.localizar(ais)
    assert s.encontrado and s.origem == "sistema" and s.versao == "v0.71"

    # Caminho configurado vence; pasta também vale.
    outra = tmp_path / "outra"
    outra.mkdir()
    _executavel(outra, "AIS-catcher")
    s = loc.localizar(ais, str(outra))
    assert s.origem == "configurado" and s.caminho == str(outra / "AIS-catcher")
    s = loc.localizar(ais, str(tmp_path / "nao-existe"))
    assert not s.encontrado and s.erro and "Nenhum executável" in s.erro


def test_localizador_arquivo_que_nao_executa(tmp_path: Path) -> None:
    falso = tmp_path / "AIS-catcher"
    falso.write_bytes(b"isto nao e um executavel")
    s = Localizador(None).localizar(PROGRAMAS["ais-catcher"], str(falso))
    assert not s.encontrado
    assert s.erro and "Não foi possível executar" in s.erro


# ------------------------------------------------------------------ subprocesso
def test_processo_entrega_linhas_e_registra_o_resto(tmp_path: Path) -> None:
    script = tmp_path / "eco.py"
    script.write_text(
        "import sys, time\n"
        "print('{\"a\": 1}', flush=True)\n"
        "print('texto qualquer', flush=True)\n"
        "print('aviso no erro', file=sys.stderr, flush=True)\n"
        "time.sleep(30)\n"
    )
    linhas: list[str] = []
    p = ProcessoGerenciado("eco", ao_linha=lambda s: linhas.append(s) or s.startswith("{"))
    p.iniciar([sys.executable, str(script)])
    try:
        assert esperar(lambda: len(p.registro()) >= 3)
        assert p.estado == "rodando" and p.pid
        assert linhas[0] == '{"a": 1}'
        textos = [r["texto"] for r in p.registro()]
        assert "texto qualquer" in textos and "aviso no erro" in textos
        assert '{"a": 1}' not in textos
    finally:
        p.parar()
    assert p.estado == "parado" and p.pid is None


def test_processo_reinicia_e_desiste(tmp_path: Path) -> None:
    script = tmp_path / "cai.py"
    script.write_text("import sys\nprint('morri', file=sys.stderr)\nsys.exit(7)\n")
    estados: list[str] = []
    p = ProcessoGerenciado("cai", esperas=(0.05,))
    p.ao_mudar = lambda: estados.append(p.estado)
    p.iniciar([sys.executable, str(script)])
    assert esperar(lambda: p.estado == "falhou", 20)
    assert p.reinicios == 4
    assert p.codigo_saida == 7
    assert "reiniciando" in estados
    assert p.mensagem and "morri" in p.mensagem
    p.parar()


def test_processo_programa_inexistente(tmp_path: Path) -> None:
    p = ProcessoGerenciado("nada")
    p.iniciar([str(tmp_path / "nao-existe")])
    assert esperar(lambda: p.estado == "falhou")
    assert p.mensagem and "Não foi possível iniciar" in p.mensagem


def test_motivo_de_saida_do_windows() -> None:
    # O Windows devolve 0xC0000135 quando falta uma DLL (ex.: Visual C++ Redistributable).
    for codigo in (0xC0000135, -1073741515):
        texto = motivo_saida_windows(codigo, "AIS-catcher")
        assert texto and "Visual C++ Redistributable" in texto
        assert "https://aka.ms/vc14/vc_redist.x64.exe" in texto
    assert "outra arquitetura" in (motivo_saida_windows(0xC000007B, "rtl_433") or "")
    for comum in (None, 0, 1, 3, 255, -11):
        assert motivo_saida_windows(comum, "x") is None


def test_processo_sem_dll_falha_sem_reiniciar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # No Linux não dá para gerar 0xC0000135; o código 9 faz o papel dele aqui.
    monkeypatch.setattr(
        "sdrstudio.decodificadores.processo.motivo_saida_windows",
        lambda codigo, nome: "falta DLL" if codigo == 9 else None,
    )
    script = tmp_path / "sem_dll.py"
    script.write_text("import sys\nsys.exit(9)\n")
    p = ProcessoGerenciado("semdll", esperas=(0.05,))
    p.iniciar([sys.executable, str(script)])
    assert esperar(lambda: p.estado == "falhou", 10)
    assert p.reinicios == 0
    assert p.mensagem == "falta DLL"
    p.parar()


def test_localizador_explica_dll_faltando(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        modulo_localizador,
        "motivo_saida_windows",
        lambda codigo, nome: f"{nome} sem DLL" if codigo == 9 else None,
    )
    pasta = tmp_path / "ais"
    pasta.mkdir()
    exe = pasta / "AIS-catcher"
    exe.write_text(f"#!{sys.executable}\nimport sys\nsys.exit(9)\n")
    exe.chmod(0o755)
    if sys.platform == "win32":
        pytest.skip("o teste usa um script com shebang")
    situacao = Localizador(None).localizar(PROGRAMAS["ais-catcher"], str(pasta))
    assert situacao.encontrado is False
    assert situacao.erro == "AIS-catcher sem DLL"


# ------------------------------------------------------------------ instalador
def _pe_x64() -> bytes:
    cab = bytearray(512)
    cab[:2] = b"MZ"
    struct.pack_into("<I", cab, 0x3C, 0x80)
    cab[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<H", cab, 0x84, 0x8664)
    return bytes(cab)


def _programa(zip_bytes: bytes, executavel: str = "prog.exe") -> Programa:
    return Programa(
        id="teste",
        nome="Teste",
        versao="1.0",
        licenca="MIT",
        site="https://example.org",
        descricao="",
        executaveis_windows=(executavel,),
        executaveis_outros=(executavel,),
        argumentos_versao=("-V",),
        padrao_versao=r"(\S+)",
        windows_x64=PacoteWindows(
            "https://example.org/x.zip",
            hashlib.sha256(zip_bytes).hexdigest(),
            len(zip_bytes),
            executavel,
        ),
        instrucoes_linux="",
    )


def _zip(arquivos: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for nome, dados in arquivos.items():
            z.writestr(nome, dados)
    return buf.getvalue()


def test_instalador_extrai_e_troca_a_pasta(tmp_path: Path) -> None:
    dados = _zip({"prog.exe": _pe_x64(), "Licenses/LICENSE": b"texto", "lib.dll": b"x"})
    destino = tmp_path / "dec" / "teste"
    destino.mkdir(parents=True)
    (destino / "velho.txt").write_text("versão antiga")
    arquivos = instalador.instalar(_programa(dados), destino, dados=dados)
    assert "prog.exe" in arquivos and "Licenses/LICENSE" in arquivos
    assert (destino / "Licenses" / "LICENSE").read_bytes() == b"texto"
    assert not (destino / "velho.txt").exists()
    assert "sha256" in (destino / "VERSAO-SDR-STUDIO.txt").read_text(encoding="utf-8")
    assert not list(tmp_path.glob("dec/*.novo")) and not list(tmp_path.glob("dec/*.antigo"))


def test_instalador_recusa_hash_errado(tmp_path: Path) -> None:
    dados = _zip({"prog.exe": _pe_x64()})
    programa = _programa(dados)
    with pytest.raises(ErroSDR) as e:
        instalador.instalar(programa, tmp_path / "t", dados=dados + b"!")
    assert e.value.codigo == "DOWNLOAD_HASH"
    assert not (tmp_path / "t").exists()


@pytest.mark.parametrize("nome", ["../fora.exe", "/abs.exe", "C:/x.exe", "a/../../b.exe"])
def test_instalador_recusa_caminho_suspeito(tmp_path: Path, nome: str) -> None:
    dados = _zip({"prog.exe": _pe_x64(), nome: b"x"})
    with pytest.raises(ErroSDR) as e:
        instalador.instalar(_programa(dados), tmp_path / "t", dados=dados)
    assert "suspeito" in e.value.mensagem
    assert not (tmp_path / "t").exists() and not (tmp_path / "fora.exe").exists()


def test_instalador_recusa_executavel_que_nao_e_x64(tmp_path: Path) -> None:
    x86 = bytearray(_pe_x64())
    struct.pack_into("<H", x86, 0x84, 0x14C)
    dados = _zip({"prog.exe": bytes(x86)})
    with pytest.raises(ErroSDR) as e:
        instalador.instalar(_programa(dados), tmp_path / "t", dados=dados)
    assert "x64" in e.value.mensagem


def test_instalacoes_em_segundo_plano(tmp_path: Path) -> None:
    eventos: list[tuple[str, dict]] = []
    inst = instalador.Instalacoes(lambda i, d: eventos.append((i, d)))
    dados = _zip({"prog.exe": _pe_x64()})
    programa = _programa(dados)

    def falso(p: Programa, destino: Path, progresso: Callable[[int, int], None]) -> list[str]:
        progresso(len(dados), len(dados))
        return instalador.instalar(p, destino, dados=dados)

    inst.iniciar(programa, tmp_path / "t", instalar_func=falso)
    assert esperar(lambda: (inst.situacao("teste") or {}).get("etapa") == "concluido")
    assert eventos[-1][1]["etapa"] == "concluido"


# ------------------------------------------------------------------ servidor rtl_tcp
@pytest.fixture
def concessao_sim():  # type: ignore[no-untyped-def]
    ger = GerenciadorDispositivos(
        [DriverSimulador(emissores=lambda: [])],
        ArmazemConfig(None),
        BarramentoEventos(),
        preferir_simulador=True,
    )
    ger.iniciar()
    c = ger.adquirir("teste", "Teste", frequencia_hz=100_000_000, taxa=1_024_000)
    yield c
    c.liberar()
    ger.encerrar()


def _ler(sock: socket.socket, n: int) -> bytes:
    dados = b""
    while len(dados) < n:
        parte = sock.recv(n - len(dados))
        assert parte, "conexão fechada"
        dados += parte
    return dados


def test_rtl_tcp_cabecalho_comandos_e_amostras(concessao_sim) -> None:  # type: ignore[no-untyped-def]
    srv = ServidorRtlTcp(concessao_sim, "teste")
    porta = srv.iniciar()
    try:
        with socket.create_connection(("127.0.0.1", porta), timeout=5) as sock:
            cab = _ler(sock, 12)
            assert cab[:4] == b"RTL0"
            tuner, ganhos = struct.unpack(">II", cab[4:])
            assert tuner == 6 and ganhos == 29  # R828D, 29 ganhos
            sock.sendall(struct.pack(">BI", 1, 162_000_000) + struct.pack(">BI", 2, 288_000))
            sock.sendall(struct.pack(">BI", 4, 400) + struct.pack(">BI", 14, 1))  # ignorados
            assert esperar(lambda: concessao_sim.parametros.taxa_amostragem == 288_000)
            p = concessao_sim.parametros
            assert p.frequencia_hz == 162_000_000
            assert p.ganho_db == pytest.approx(29.7)  # ganho continua o de Configurações
            assert concessao_sim.taxa_fixa == 288_000
            assert len(_ler(sock, 200_000)) == 200_000
            # Um segundo cliente é recusado enquanto o primeiro está conectado.
            with socket.create_connection(("127.0.0.1", porta), timeout=5) as outro:
                outro.settimeout(2)
                assert esperar(lambda: srv.conectado)
            assert srv.situacao()["conexoes"] == 1
        assert esperar(lambda: not srv.conectado)
    finally:
        srv.parar()


def test_rtl_tcp_recusa_valores_fora_da_faixa(concessao_sim) -> None:  # type: ignore[no-untyped-def]
    anotacoes: list[str] = []
    srv = ServidorRtlTcp(concessao_sim, "teste", anotacoes.append)
    srv.tratar_comando(1, 10_000)  # 10 kHz
    srv.tratar_comando(2, 5_000_000)  # 5 MS/s
    assert concessao_sim.parametros.frequencia_hz == 100_000_000
    assert concessao_sim.parametros.taxa_amostragem == 1_024_000
    assert len(anotacoes) == 2


def test_numero_do_tuner() -> None:
    assert numero_tuner("R828D") == 6
    assert numero_tuner("R828D (simulado)") == 6
    assert numero_tuner("R820T") == 5
    assert numero_tuner(None) == 0


# ------------------------------------------------------------------ abas com decodificador falso
def _usar_falso(ctx: Contexto, servico: object, nome: str, monkeypatch: pytest.MonkeyPatch) -> None:
    def montar(executavel: Path, porta: int) -> list[str]:
        args = (
            ["-t", "127.0.0.1", str(porta)]
            if nome == "ais"
            else ["-d", f"rtl_tcp:127.0.0.1:{porta}"]
        )
        return [sys.executable, str(FALSO.with_name(f"{nome}_falso.py")), *args]

    destino = FALSO.with_name(f"{nome}_falso.py")
    if not destino.exists():
        shutil.copy(FALSO, destino)
    monkeypatch.setattr(servico, "montar_comando", montar)
    monkeypatch.setattr(ctx.decodificadores, "executavel", lambda _id: FALSO)


def test_navios_com_decodificador_falso(
    contexto_sim: Contexto, monkeypatch: pytest.MonkeyPatch
) -> None:
    _usar_falso(contexto_sim, contexto_sim.navios, "ais", monkeypatch)
    contexto_sim.config.atualizar({"localizacao": {"latitude": -23.98, "longitude": -46.30}})

    async def rodar() -> None:
        await contexto_sim.navios.iniciar()
        try:
            assert await asyncio.to_thread(
                esperar, lambda: len(contexto_sim.navios.navios) == 3, 15
            )
            assert await asyncio.to_thread(
                esperar,
                lambda: all(n.nome for n in contexto_sim.navios.navios.values()),
                10,
            )
            d = contexto_sim.navios._quadro()
            navio = min(d["navios"], key=lambda n: n["mmsi"])
            assert navio["nome"] == "FALSO 1" and navio["tipo_texto"] == "Carga"
            assert navio["comprimento_m"] == 120 and navio["destino"] == "SANTOS"
            assert navio["distancia_km"] is not None
            estado = contexto_sim.navios.estado_dict()
            assert estado["estado"] == "rodando"
            assert estado["decodificador"]["rtl_tcp"]["conectado"]
            dispositivo = contexto_sim.gerenciador.listar(atualizar=False)[0]
            assert dispositivo["frequencia_hz"] == 162_000_000
            assert dispositivo["taxa_amostragem"] == 288_000
        finally:
            await contexto_sim.navios.parar()
        contexto_sim.navios._gravar()
        assert len(contexto_sim.navios.historico(1)) == 3

    asyncio.run(rodar())


def test_sensores_com_decodificador_falso(
    contexto_sim: Contexto, monkeypatch: pytest.MonkeyPatch
) -> None:
    _usar_falso(contexto_sim, contexto_sim.sensores, "rtl_433", monkeypatch)

    async def rodar() -> None:
        await contexto_sim.sensores.iniciar()
        try:
            assert await asyncio.to_thread(
                esperar, lambda: len(contexto_sim.sensores.recentes) == 2, 15
            )
        finally:
            await contexto_sim.sensores.parar()
        sensores = {s["id"]: s for s in contexto_sim.sensores.listar()}
        assert set(sensores) == {"Nexus-TH|c1|i90", "Citroen|i1a2b3c01"}
        assert sensores["Citroen|i1a2b3c01"]["tipo"] == "TPMS"
        leituras = contexto_sim.sensores.leituras("Nexus-TH|c1|i90", 1)
        assert leituras and "temperature_C" in leituras[0] and "rssi" in leituras[0]
        alterado = contexto_sim.sensores.alterar("Nexus-TH|c1|i90", "Varanda", None)
        assert alterado["apelido"] == "Varanda"
        contexto_sim.sensores.remover("Citroen|i1a2b3c01")
        assert len(contexto_sim.sensores.listar()) == 1

    asyncio.run(rodar())


def test_sensores_comando_com_mqtt(contexto_sim: Contexto) -> None:
    contexto_sim.config.atualizar(
        {
            "sensores": {
                "frequencias_mhz": [433.92, 315.0],
                "mqtt_ativo": True,
                "mqtt_host": "192.168.0.5",
                "mqtt_usuario": "casa",
                "mqtt_senha": "segredo",
            }
        }
    )
    cmd = contexto_sim.sensores.montar_comando(Path("rtl_433"), 1234)
    assert cmd[:3] == ["rtl_433", "-d", "rtl_tcp:127.0.0.1:1234"]
    assert cmd[3:9] == ["-f", "433.92M", "-f", "315M", "-H", "60"]
    assert "mqtt://192.168.0.5:1883,retain=0,base=sdrstudio,user=casa,pass=segredo" in cmd
    # A senha do MQTT nunca vai para a interface.
    assert contexto_sim.config.obter().para_interface()["sensores"]["mqtt_senha"] == ""


def test_decodificador_falha_desliga_a_aba(
    contexto_sim: Contexto, monkeypatch: pytest.MonkeyPatch
) -> None:
    _usar_falso(contexto_sim, contexto_sim.navios, "ais", monkeypatch)
    monkeypatch.setenv("SDRSTUDIO_FALSO_FALHAR", "1")
    monkeypatch.setattr(contexto_sim.navios.processo, "esperas", (0.05,))

    async def rodar() -> None:
        await contexto_sim.navios.iniciar()
        assert await asyncio.to_thread(esperar, lambda: contexto_sim.navios.estado == "erro", 20)

    asyncio.run(rodar())
    assert contexto_sim.navios.mensagem and "erro simulado" in contexto_sim.navios.mensagem
    # O dongle foi devolvido.
    assert contexto_sim.gerenciador.listar(atualizar=False)[0]["consumidor"] is None


def test_aba_sem_decodificador_instalado(
    contexto_sim: Contexto, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))

    async def rodar() -> None:
        with pytest.raises(ErroSDR) as e:
            await contexto_sim.sensores.iniciar()
        assert e.value.codigo == "DECODIFICADOR_NAO_ENCONTRADO"
        assert "rtl_433" in e.value.mensagem

    asyncio.run(rodar())
    assert contexto_sim.sensores.estado == "parado"


def test_avioes_pelo_simulador(contexto_sim: Contexto) -> None:
    contexto_sim.config.atualizar({"localizacao": {"latitude": -23.55, "longitude": -46.63}})

    async def rodar() -> None:
        await contexto_sim.avioes.iniciar()
        try:
            assert await asyncio.to_thread(
                esperar,
                lambda: contexto_sim.avioes.rastreador.estatisticas()["com_posicao"] >= 5,
                20,
            )
        finally:
            await contexto_sim.avioes.parar()

    asyncio.run(rodar())
    quadro = contexto_sim.avioes._quadro()
    com_nome = [a for a in quadro["avioes"] if a["indicativo"]]
    assert com_nome and all(a["indicativo"][:3] in ("SIM", "TST", "SDR") for a in com_nome)
    assert any(a["distancia_km"] for a in quadro["avioes"])
    assert contexto_sim.avioes.historico.vistos(1)


def test_avioes_saidas_de_rede(contexto_sim: Contexto) -> None:
    portas = []
    for _ in range(2):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        portas.append(s.getsockname()[1])
        s.close()
    contexto_sim.config.atualizar(
        {
            "avioes": {
                "saida_avr": True,
                "porta_avr": portas[0],
                "saida_beast": True,
                "porta_beast": portas[1],
            }
        }
    )

    async def rodar() -> bytes:
        await contexto_sim.avioes.iniciar()
        try:
            with socket.create_connection(("127.0.0.1", portas[0]), timeout=5) as sock:
                dados = b""
                limite = time.monotonic() + 15
                while dados.count(b"\n") < 5 and time.monotonic() < limite:
                    dados += await asyncio.to_thread(sock.recv, 4096)
                return dados
        finally:
            await contexto_sim.avioes.parar()

    dados = asyncio.run(rodar())
    linhas = [linha for linha in dados.split(b"\n") if linha]
    assert len(linhas) >= 5 and all(
        linha.startswith(b"*") and linha.endswith(b";") for linha in linhas
    )


@pytest.mark.skipif(
    not os.environ.get("SDRSTUDIO_DECODIFICADORES"),
    reason="defina SDRSTUDIO_DECODIFICADORES com a pasta dos executáveis reais",
)
def test_decodificadores_reais_com_o_simulador(contexto_sim: Contexto) -> None:
    """Roda o AIS-catcher e o rtl_433 oficiais contra o simulador (usado no CI do Windows)."""
    pasta = Path(os.environ["SDRSTUDIO_DECODIFICADORES"])
    contexto_sim.decodificadores.definir("ais-catcher", str(pasta / "ais-catcher"), "")
    contexto_sim.decodificadores.definir("rtl_433", str(pasta / "rtl_433"), "")
    for d in contexto_sim.decodificadores.listar()["decodificadores"]:
        assert d["situacao"]["encontrado"], d
        assert not d["situacao"]["versao_diferente"], d

    async def rodar() -> None:
        await contexto_sim.navios.iniciar(forcar=True)
        try:
            assert await asyncio.to_thread(
                esperar, lambda: len(contexto_sim.navios.navios) >= 6, 40
            )
        finally:
            await contexto_sim.navios.parar()
        await contexto_sim.sensores.iniciar(forcar=True)
        try:
            assert await asyncio.to_thread(
                esperar, lambda: len(contexto_sim.sensores.recentes) >= 4, 40
            )
        finally:
            await contexto_sim.sensores.parar()

    asyncio.run(rodar())
    nomes = {n.nome for n in contexto_sim.navios.navios.values()}
    assert "SIMULADOR UM" in nomes or "NAVIO TESTE" in nomes
    modelos = {s["modelo"] for s in contexto_sim.sensores.recentes.values()}
    assert modelos & {"Nexus-TH", "Citroen"}
