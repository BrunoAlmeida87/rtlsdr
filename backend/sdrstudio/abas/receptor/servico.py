"""Serviço do Receptor: pega o dongle, roda o DSP numa thread e transmite para a interface.

Protocolo do WebSocket ``/ws/receptor``:

* Texto (JSON) do servidor: ``{"tipo": "estado", ...}`` (mudanças de estado) e
  ``{"tipo": "medicao", ...}`` (nível, squelch, estéreo, RDS — ~10 vezes/s).
* Binário do servidor (little-endian):
    - Espectro: ``<B tipo=1><B 0><H pontos><I seq><d inicio_hz><d fim_hz>`` + ``pontos`` bytes
      (dB = DB_PISO + valor × DB_PASSO).
    - Áudio:    ``<B tipo=2><B canais><H 0><I taxa><I quadros>`` + int16 intercalado.
* Texto (JSON) do cliente: comandos ``{"cmd": "...", ...}`` (ver :meth:`ServicoReceptor.comando`)
  e ``{"cmd": "vista", "inicio_hz", "fim_hz", "pontos"}``.
"""

from __future__ import annotations

import asyncio
import logging
import queue
import struct
import threading
import time
from dataclasses import asdict
from typing import Any

import numpy as np

from ...config import FREQ_MAX_HZ, FREQ_MIN_HZ, LARGURAS_LIMITES, MODOS, ArmazemConfig
from ...dispositivo.gerenciador import PRIORIDADE_INTERATIVA, Concessao, GerenciadorDispositivos
from ...dispositivo.stream import Assinatura
from ...dsp.canal import CanalReceptor, ParametrosCanal
from ...dsp.espectro import DB_PASSO, DB_PISO, AnalisadorEspectro, quantizar_db, recortar_vista
from ...dsp.filtros import bytes_para_complexo
from ...erros import ErroSDR
from ...eventos import BarramentoEventos

log = logging.getLogger(__name__)

CONSUMIDOR = "receptor"
NOME = "Receptor"
TIPO_ESPECTRO = 1
TIPO_AUDIO = 2
TAMANHOS_FFT = (1024, 2048, 4096, 8192, 16384, 32768, 65536)


class ClienteReceptor:
    def __init__(self) -> None:
        self.fila: asyncio.Queue[bytes | str] = asyncio.Queue(maxsize=96)
        self.vista: tuple[float, float, int] | None = None
        self.audio = True

    def enviar(self, mensagem: bytes | str) -> None:
        if self.fila.full():
            try:
                self.fila.get_nowait()  # descarta o mais antigo (cliente lento)
            except asyncio.QueueEmpty:
                pass
        self.fila.put_nowait(mensagem)


class ServicoReceptor:
    def __init__(
        self,
        config: ArmazemConfig,
        gerenciador: GerenciadorDispositivos,
        eventos: BarramentoEventos,
    ) -> None:
        self._config = config
        self._ger = gerenciador
        self._eventos = eventos
        self._loop: asyncio.AbstractEventLoop | None = None
        self._clientes: set[ClienteReceptor] = set()
        self._concessao: Concessao | None = None
        self._assinatura: Assinatura | None = None
        self._thread: threading.Thread | None = None
        self._parar_evt = threading.Event()
        self._comandos: queue.SimpleQueue[tuple[str, Any]] = queue.SimpleQueue()
        self._trava = threading.RLock()
        self._salvar_handle: asyncio.TimerHandle | None = None
        self._seq_espectro = 0
        self.estado = "parado"
        self.mensagem: str | None = None

        r = config.obter().receptor
        self.vfo_hz = r.frequencia_hz
        self.centro_hz = r.centro_hz
        self.passo_hz = r.passo_hz
        self.larguras = dict(r.larguras)
        self.params = ParametrosCanal(
            modo=r.modo,
            largura_hz=self.larguras.get(r.modo, 10_000),
            squelch_ativo=r.squelch_ativo,
            squelch_db=r.squelch_db,
            agc=r.agc,
            ganho_audio_db=r.ganho_audio_db,
            deenfase_us=r.deenfase_us,
            estereo=r.estereo,
            rds=r.rds,
            cw_tom_hz=r.cw_tom_hz,
        )
        self.fft_tamanho: int = r.fft_tamanho
        self.fft_media = r.fft_media
        self.taxa = config.obter().dongle("auto").taxa_amostragem
        self._ultima_medicao: dict[str, Any] = {}

    # ================================================================ ciclo de vida
    def vincular_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    @property
    def rodando(self) -> bool:
        return self.estado in ("rodando", "aguardando")

    def estado_dict(self) -> dict[str, Any]:
        dispositivo = self._concessao.descricao_dispositivo() if self._concessao else None
        return {
            "tipo": "estado",
            "estado": self.estado,
            "mensagem": self.mensagem,
            "vfo_hz": self.vfo_hz,
            "centro_hz": self.centro_hz,
            "taxa": self.taxa,
            "passo_hz": self.passo_hz,
            "larguras": self.larguras,
            "fft_tamanho": self.fft_tamanho,
            "fft_media": self.fft_media,
            "db_piso": DB_PISO,
            "db_passo": DB_PASSO,
            "dispositivo": (
                {
                    "id": dispositivo.get("id"),
                    "nome": dispositivo.get("nome"),
                    "ganho_db": dispositivo.get("ganho_db"),
                }
                if dispositivo
                else None
            ),
            **asdict(self.params),
        }

    async def iniciar(self, forcar: bool = False, dispositivo: str | None = None) -> dict[str, Any]:
        if self.rodando and self._concessao is not None and self._concessao.ativa:
            return self.estado_dict()
        preferencia = dispositivo or self._config.obter().receptor.dispositivo
        self._mudar_estado("iniciando", None)
        try:
            concessao = await asyncio.to_thread(
                self._ger.adquirir,
                CONSUMIDOR,
                NOME,
                PRIORIDADE_INTERATIVA,
                preferencia,
                self.centro_hz,
                None,
                forcar,
                self._ao_revogar,
                self._ao_erro,
                self._ao_reconectar,
            )
        except ErroSDR as e:
            self._mudar_estado("parado", e.mensagem)
            raise
        with self._trava:
            self._concessao = concessao
            p = concessao.parametros
            self.centro_hz = p.frequencia_hz
            self.taxa = p.taxa_amostragem
            self._ajustar_vfo_na_janela()
            self._assinatura = concessao.assinar("receptor-dsp", capacidade=24)
            self._parar_evt.clear()
            self._thread = threading.Thread(
                target=self._executar_dsp, name="receptor-dsp", daemon=True
            )
            self._thread.start()
        self._mudar_estado("rodando", None)
        return self.estado_dict()

    async def parar(self) -> dict[str, Any]:
        await asyncio.to_thread(self._parar_sincrono)
        self._mudar_estado("parado", None)
        return self.estado_dict()

    def _parar_sincrono(self) -> None:
        with self._trava:
            concessao, self._concessao = self._concessao, None
            self._parar_evt.set()
            thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(timeout=3.0)
        if concessao is not None:
            concessao.liberar()

    def encerrar(self) -> None:
        self._parar_sincrono()

    # ---------------------------------------------------------------- callbacks do gerenciador
    def _ao_revogar(self, motivo: str) -> None:
        with self._trava:
            self._concessao = None
            self._parar_evt.set()
        self._mudar_estado("parado", motivo)

    def _ao_erro(self, erro: ErroSDR) -> None:
        self._mudar_estado("aguardando", f"{erro.mensagem} Tentando reconectar…")

    def _ao_reconectar(self) -> None:
        self._mudar_estado("rodando", None)

    def _mudar_estado(self, estado: str, mensagem: str | None) -> None:
        self.estado = estado
        self.mensagem = mensagem
        self._no_loop(self._transmitir_texto, self._json(self.estado_dict()))
        self._eventos.publicar("receptor", estado=estado, mensagem=mensagem)

    # ================================================================ comandos
    def comando(self, dados: dict[str, Any]) -> dict[str, Any]:
        """Aplica um comando da interface. Pode chamar o driver (USB): use fora do loop."""
        cmd = dados.get("cmd")
        mudou_canal: dict[str, Any] = {}
        with self._trava:
            if cmd == "sintonizar":
                self.vfo_hz = _frequencia(dados.get("frequencia_hz"))
                if not self._vfo_na_janela():
                    self._retunar(self.vfo_hz)
            elif cmd == "centro":
                self._retunar(_frequencia(dados.get("frequencia_hz")))
                self._ajustar_vfo_na_janela()
            elif cmd == "modo":
                modo = dados.get("modo")
                if modo not in MODOS:
                    raise ErroSDR("PARAMETRO_INVALIDO", campo="modo")
                self.params.modo = modo
                self.params.largura_hz = self.larguras.get(modo, 10_000)
                mudou_canal = {"modo": modo, "largura_hz": self.params.largura_hz}
            elif cmd == "largura":
                minimo, maximo = LARGURAS_LIMITES[self.params.modo]
                largura = int(_numero(dados.get("largura_hz"), "largura"))
                largura = max(minimo, min(maximo, largura))
                self.params.largura_hz = largura
                self.larguras[self.params.modo] = largura
                mudou_canal = {"largura_hz": largura}
            elif cmd == "squelch":
                if "ativo" in dados:
                    self.params.squelch_ativo = bool(dados["ativo"])
                if "db" in dados:
                    self.params.squelch_db = float(
                        max(-130.0, min(0.0, _numero(dados["db"], "squelch")))
                    )
                mudou_canal = {
                    "squelch_ativo": self.params.squelch_ativo,
                    "squelch_db": self.params.squelch_db,
                }
            elif cmd == "audio":
                if "agc" in dados:
                    self.params.agc = bool(dados["agc"])
                if "ganho_audio_db" in dados:
                    self.params.ganho_audio_db = float(
                        max(-30.0, min(60.0, _numero(dados["ganho_audio_db"], "ganho")))
                    )
                if "deenfase_us" in dados:
                    if dados["deenfase_us"] not in (0, 50, 75):
                        raise ErroSDR("PARAMETRO_INVALIDO", campo="de-ênfase")
                    self.params.deenfase_us = int(dados["deenfase_us"])
                if "estereo" in dados:
                    self.params.estereo = bool(dados["estereo"])
                if "rds" in dados:
                    self.params.rds = bool(dados["rds"])
                if "cw_tom_hz" in dados:
                    self.params.cw_tom_hz = int(
                        max(300, min(1500, _numero(dados["cw_tom_hz"], "tom CW")))
                    )
                mudou_canal = {
                    k: getattr(self.params, k)
                    for k in ("agc", "ganho_audio_db", "deenfase_us", "estereo", "rds", "cw_tom_hz")
                }
            elif cmd == "fft":
                if "tamanho" in dados:
                    if dados["tamanho"] not in TAMANHOS_FFT:
                        raise ErroSDR("PARAMETRO_INVALIDO", campo="tamanho da FFT")
                    self.fft_tamanho = int(dados["tamanho"])
                if "media" in dados:
                    self.fft_media = float(max(0.0, min(0.98, _numero(dados["media"], "média"))))
                self._comandos.put(("fft", (self.fft_tamanho, self.fft_media)))
            elif cmd == "passo":
                self.passo_hz = int(
                    max(1, min(10_000_000, _numero(dados.get("passo_hz"), "passo")))
                )
            else:
                raise ErroSDR("PARAMETRO_INVALIDO", campo="comando")
        if mudou_canal:
            self._comandos.put(("canal", mudou_canal))
        self._agendar_salvamento()
        estado = self.estado_dict()
        self._no_loop(self._transmitir_texto, self._json(estado))
        return estado

    def _vfo_na_janela(self) -> bool:
        margem = self.taxa * 0.45 - self.params.largura_hz / 2.0
        return abs(self.vfo_hz - self.centro_hz) <= max(margem, 0)

    def _ajustar_vfo_na_janela(self) -> None:
        if not self._vfo_na_janela():
            self.vfo_hz = self.centro_hz

    def _retunar(self, centro: int) -> None:
        self.centro_hz = centro
        if self._concessao is not None and self._concessao.ativa:
            efetivo = self._concessao.aplicar(frequencia_hz=centro)
            self.centro_hz = efetivo.frequencia_hz
            self.taxa = efetivo.taxa_amostragem

    def _agendar_salvamento(self) -> None:
        loop = self._loop
        if loop is None:
            self._salvar()
            return

        def agendar() -> None:
            if self._salvar_handle is not None:
                self._salvar_handle.cancel()
            self._salvar_handle = loop.call_later(1.0, self._salvar)

        self._no_loop(agendar)

    def _salvar(self) -> None:
        p = self.params
        try:
            self._config.atualizar(
                {
                    "receptor": {
                        "frequencia_hz": int(self.vfo_hz),
                        "centro_hz": int(self.centro_hz),
                        "modo": p.modo,
                        "larguras": self.larguras,
                        "passo_hz": self.passo_hz,
                        "squelch_ativo": p.squelch_ativo,
                        "squelch_db": p.squelch_db,
                        "agc": p.agc,
                        "ganho_audio_db": p.ganho_audio_db,
                        "deenfase_us": p.deenfase_us,
                        "estereo": p.estereo,
                        "rds": p.rds,
                        "cw_tom_hz": p.cw_tom_hz,
                        "fft_tamanho": self.fft_tamanho,
                        "fft_media": self.fft_media,
                    }
                }
            )
        except ErroSDR as e:
            log.warning("Não foi possível salvar o estado do receptor: %s", e.mensagem)

    # ================================================================ clientes
    def adicionar_cliente(self) -> ClienteReceptor:
        cliente = ClienteReceptor()
        self._clientes.add(cliente)
        cliente.enviar(self._json(self.estado_dict()))
        return cliente

    def remover_cliente(self, cliente: ClienteReceptor) -> None:
        self._clientes.discard(cliente)

    def _transmitir_texto(self, texto: str) -> None:
        for c in list(self._clientes):
            c.enviar(texto)

    def _no_loop(self, func: Any, *args: Any) -> None:
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        try:
            if _no_thread_do_loop(loop):
                func(*args)
            else:
                loop.call_soon_threadsafe(func, *args)
        except RuntimeError:
            pass

    @staticmethod
    def _json(dados: dict[str, Any]) -> str:
        import json

        return json.dumps(dados, ensure_ascii=False)

    # ================================================================ DSP (thread própria)
    def _executar_dsp(self) -> None:
        assinatura = self._assinatura
        assert assinatura is not None
        canal: CanalReceptor | None = None
        espectro = AnalisadorEspectro(self.fft_tamanho, self.fft_media)
        ultimo_envio_medicao = 0.0
        perdas_ant = 0
        try:
            while not self._parar_evt.is_set():
                # Comandos pendentes da interface
                while True:
                    try:
                        tipo, valor = self._comandos.get_nowait()
                    except queue.Empty:
                        break
                    if tipo == "canal" and canal is not None:
                        canal.atualizar(**valor)
                    elif tipo == "fft":
                        tamanho, media = valor
                        if tamanho != espectro.tamanho:
                            espectro.definir_tamanho(tamanho)
                        espectro.definir_media(media)
                bloco = assinatura.obter(timeout=0.5)
                if bloco is None:
                    if assinatura.encerrada:
                        break
                    continue
                if canal is None or canal.taxa_entrada != bloco.taxa:
                    with self._trava:
                        params = ParametrosCanal(**asdict(self.params))
                    canal = CanalReceptor(bloco.taxa, params)
                    espectro.reiniciar()
                    if self.taxa != bloco.taxa:
                        # Taxa mudou (Configurações): a interface precisa da nova janela.
                        self.taxa = bloco.taxa
                        self._no_loop(self._transmitir_texto, self._json(self.estado_dict()))
                canal.sintonizar(self.vfo_hz, bloco.frequencia_hz)
                iq = bytes_para_complexo(bloco.dados)
                quadros = espectro.processar(iq, bloco.taxa)
                resultado = canal.processar(iq)
                audio = np.ascontiguousarray((resultado.audio * 32767.0).astype(np.int16))
                cab = struct.pack("<BBHII", TIPO_AUDIO, audio.shape[1], 0, 48_000, audio.shape[0])
                pacote_audio = cab + audio.tobytes()
                medicao = None
                agora = time.monotonic()
                if agora - ultimo_envio_medicao >= 0.1:
                    ultimo_envio_medicao = agora
                    perdas = assinatura.perdidos
                    medicao = {
                        "tipo": "medicao",
                        "nivel_db": round(resultado.nivel_db, 1),
                        "squelch_aberto": resultado.squelch_aberto,
                        "estereo": resultado.estereo,
                        "rds": resultado.rds,
                        "perdas": perdas,
                        "perdas_novas": perdas - perdas_ant,
                    }
                    perdas_ant = perdas
                self._no_loop(
                    self._despachar, quadros, bloco.frequencia_hz, bloco.taxa, pacote_audio, medicao
                )
        except Exception:
            log.exception("Erro no processamento do receptor")
            self._mudar_estado("parado", "Erro interno no processamento do sinal (veja o log).")

    def _despachar(
        self,
        quadros: list[np.ndarray],
        centro: float,
        taxa: float,
        pacote_audio: bytes,
        medicao: dict[str, Any] | None,
    ) -> None:
        for db in quadros:
            self._seq_espectro += 1
            for cliente in list(self._clientes):
                inicio, fim, pontos = cliente.vista or (centro - taxa / 2, centro + taxa / 2, 1024)
                valores = quantizar_db(recortar_vista(db, centro, taxa, inicio, fim, pontos))
                cab = struct.pack(
                    "<BBHIdd", TIPO_ESPECTRO, 0, len(valores), self._seq_espectro, inicio, fim
                )
                cliente.enviar(cab + valores.tobytes())
        for cliente in list(self._clientes):
            if cliente.audio:
                cliente.enviar(pacote_audio)
        if medicao is not None:
            texto = self._json(medicao)
            for cliente in list(self._clientes):
                cliente.enviar(texto)


def _no_thread_do_loop(loop: asyncio.AbstractEventLoop) -> bool:
    try:
        return asyncio.get_running_loop() is loop
    except RuntimeError:
        return False


def _numero(valor: Any, campo: str) -> float:
    try:
        return float(valor)
    except (TypeError, ValueError) as e:
        raise ErroSDR("PARAMETRO_INVALIDO", campo=campo) from e


def _frequencia(valor: Any) -> int:
    f = int(round(_numero(valor, "frequência")))
    if not FREQ_MIN_HZ <= f <= FREQ_MAX_HZ:
        raise ErroSDR("FREQUENCIA_INVALIDA", minimo="500 kHz", maximo="1,766 GHz")
    return f
