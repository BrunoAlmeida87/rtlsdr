"""Serviço da aba Aviões: ADS-B/Mode S pelo dongle (decodificador interno) ou pela rede."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

from ...armazenamento.banco import Banco
from ...config import ArmazemConfig
from ...dispositivo.gerenciador import GerenciadorDispositivos
from ...dispositivo.stream import Assinatura
from ...erros import ErroSDR
from ...eventos import BarramentoEventos
from ...util import geo
from ..comum import ServicoAba
from .demodulador import TAXA, DemoduladorModoS
from .historico import HistoricoAvioes
from .modos import Mensagem, decodificar
from .rastreador import Aviao, Rastreador
from .rede import (
    ClienteRede,
    ServidorSaida,
    linha_avr,
    linha_sbs,
    quadro_beast,
)

log = logging.getLogger(__name__)

FREQUENCIA = 1_090_000_000
INTERVALO_HISTORICO_S = 10.0
INTERVALO_LIMPEZA_S = 3600.0


class ServicoAvioes(ServicoAba):
    consumidor = "avioes"
    nome = "Aviões"

    def __init__(
        self,
        config: ArmazemConfig,
        gerenciador: GerenciadorDispositivos,
        eventos: BarramentoEventos,
        banco: Banco,
    ) -> None:
        self.rastreador = Rastreador(self.estacao)
        self.historico = HistoricoAvioes(banco)
        self.rastreador.ao_novo_alcance = self._novo_alcance
        self._assinatura: Assinatura | None = None
        self._dsp: threading.Thread | None = None
        self._parar_dsp = threading.Event()
        self.demodulador: DemoduladorModoS | None = None
        self._cliente: ClienteRede | None = None
        self._saidas: dict[str, ServidorSaida] = {}
        self.fonte: str | None = None
        self.rede_conectada = False
        self.rede_erro: str | None = None
        self._ultimo_historico = 0.0
        self._ultima_limpeza = 0.0
        self._alcance_gravado = {r["setor"]: r["distancia_km"] for r in self.historico.alcance()}
        super().__init__(config, gerenciador, eventos)

    # ================================================================ utilidades
    def estacao(self) -> tuple[float, float] | None:
        loc = self._config.obter().localizacao
        if geo.coordenadas_validas(loc.latitude, loc.longitude):
            assert loc.latitude is not None and loc.longitude is not None
            return (loc.latitude, loc.longitude)
        return None

    def estado_extra(self) -> dict[str, Any]:
        cfg = self._config.obter().avioes
        estacao = self.estacao()
        return {
            "fonte": self.fonte or cfg.fonte,
            "rede": {
                "host": cfg.rede_host,
                "porta": cfg.rede_porta,
                "formato": cfg.rede_formato,
                "conectada": self.rede_conectada,
                "erro": self.rede_erro,
            },
            "saidas": {
                nome: {"porta": s.porta, "clientes": s.clientes, "endereco": s.endereco}
                for nome, s in self._saidas.items()
            },
            "estacao": {"lat": estacao[0], "lon": estacao[1]} if estacao else None,
            "estatisticas": self.rastreador.estatisticas(),
        }

    def mensagens_iniciais(self) -> list[dict[str, Any]]:
        return [
            self.estado_dict(),
            {"tipo": "rastros", "rastros": self.rastreador.rastros()},
            self._quadro(),
        ]

    def _quadro(self) -> dict[str, Any]:
        return {
            "tipo": "avioes",
            "instante": time.time(),
            "avioes": self.rastreador.instantaneo(),
            "estatisticas": self.rastreador.estatisticas(),
            "alcance_sessao": [round(d, 1) for d in self.rastreador.alcance],
        }

    # ================================================================ ciclo de vida
    def _iniciar_sincrono(self, forcar: bool, dispositivo: str | None) -> None:
        cfg = self._config.obter().avioes
        self.rastreador.rastro_segundos = cfg.rastro_minutos * 60.0
        self.fonte = cfg.fonte
        self.rede_erro = None
        self._abrir_saidas()
        if cfg.fonte == "rede":
            self._cliente = ClienteRede(
                cfg.rede_host,
                cfg.rede_porta,
                cfg.rede_formato,
                self._ao_mensagem_rede,
                self._ao_sbs,
                self._ao_estado_rede,
            )
            self._cliente.iniciar()
            return
        concessao = self._adquirir(forcar, dispositivo or cfg.dispositivo, FREQUENCIA, TAXA)
        self._assinatura = concessao.assinar("avioes-dsp", capacidade=48)
        self.demodulador = DemoduladorModoS()
        self._parar_dsp.clear()
        self._dsp = threading.Thread(target=self._executar_dsp, name="avioes-dsp", daemon=True)
        self._dsp.start()

    def _parar_sincrono(self) -> None:
        self._parar_dsp.set()
        dsp, self._dsp = self._dsp, None
        if dsp is not None and dsp is not threading.current_thread():
            dsp.join(timeout=3.0)
        cliente, self._cliente = self._cliente, None
        if cliente is not None:
            cliente.parar()
        self.rede_conectada = False
        for saida in self._saidas.values():
            saida.parar()
        self._saidas.clear()
        self._assinatura = None
        super()._parar_sincrono()
        self.fonte = None
        self._gravar_historico()

    def _abrir_saidas(self) -> None:
        config = self._config.obter()
        cfg = config.avioes
        endereco = "0.0.0.0" if config.acesso_remoto.ativo else "127.0.0.1"
        pedidas = [
            ("avr", cfg.saida_avr, cfg.porta_avr),
            ("sbs", cfg.saida_sbs, cfg.porta_sbs),
            ("beast", cfg.saida_beast, cfg.porta_beast),
        ]
        for nome, ligada, porta in pedidas:
            if not ligada:
                continue
            if (
                cfg.fonte == "rede"
                and porta == cfg.rede_porta
                and cfg.rede_host
                in (
                    "127.0.0.1",
                    "localhost",
                )
            ):
                continue  # evitaria ler a própria saída
            saida = ServidorSaida(nome, porta, endereco)
            try:
                saida.iniciar()
            except OSError as e:
                for aberta in self._saidas.values():
                    aberta.parar()
                self._saidas.clear()
                raise ErroSDR("PORTA_EM_USO", porta=porta) from e
            self._saidas[nome] = saida

    # ================================================================ dongle
    def _executar_dsp(self) -> None:
        assinatura = self._assinatura
        demod = self.demodulador
        if assinatura is None or demod is None:
            return
        while not self._parar_dsp.is_set():
            bloco = assinatura.obter(timeout=0.5)
            if bloco is None:
                if assinatura.encerrada:
                    return
                continue
            if bloco.taxa != TAXA:
                continue  # transição de taxa: espera os blocos certos
            try:
                encontradas = demod.processar(bloco.dados, self.rastreador.conhecidos())
            except Exception:
                log.exception("Erro no demodulador Mode S")
                continue
            if not encontradas:
                continue
            conhecidos = self.rastreador.conhecidos_set()
            agora = time.time()
            for bruto, nivel, posicao in encontradas:
                msg = decodificar(bruto, conhecidos)
                if msg is None:
                    continue
                msg.instante = agora
                msg.nivel_db = nivel
                aviao = self.rastreador.processar(msg)
                if msg.df in (11, 17, 18):
                    conhecidos.add(msg.icao)
                self._publicar_saidas(msg, aviao, posicao * 6)

    # ================================================================ rede
    def _ao_mensagem_rede(self, bruto: bytes, nivel: float | None) -> None:
        msg = decodificar(bruto, self.rastreador.conhecidos_set())
        if msg is None:
            return
        msg.instante = time.time()
        msg.nivel_db = nivel
        aviao = self.rastreador.processar(msg)
        self._publicar_saidas(msg, aviao, int(msg.instante * 12e6))

    def _ao_sbs(self, registro: dict[str, Any]) -> None:
        agora = time.time()
        aviao = self.rastreador.aviao(registro["icao"], agora)
        with self.rastreador._trava:
            aviao.ultimo = agora
            aviao.mensagens += 1
            self.rastreador.total_mensagens += 1
            self.rastreador._recentes.append(agora)
            for chave in (
                "indicativo",
                "altitude_ft",
                "velocidade_kt",
                "rumo",
                "squawk",
                "no_solo",
            ):
                if chave in registro:
                    setattr(aviao, chave, registro[chave])
            if "razao_subida_fpm" in registro:
                aviao.razao_fpm = registro["razao_subida_fpm"]
        if "lat" in registro and "lon" in registro:
            self.rastreador.aplicar_posicao(aviao, registro["lat"], registro["lon"], agora)

    def _ao_estado_rede(self, conectada: bool, erro: str | None) -> None:
        mudou = conectada != self.rede_conectada or erro != self.rede_erro
        self.rede_conectada = conectada
        self.rede_erro = erro
        if not mudou:
            return
        cfg = self._config.obter().avioes
        endereco = f"{cfg.rede_host}:{cfg.rede_porta}"
        if conectada:
            self.mensagem = None
            self._eventos.avisar(f"Aviões: conectado a {endereco}.", "info")
        else:
            self.mensagem = ErroSDR(
                "CONEXAO_REDE_FALHOU", endereco=endereco, detalhe=erro or "?"
            ).mensagem
        self.transmissor.enviar(self.estado_dict())

    # ================================================================ saídas
    def _publicar_saidas(self, msg: Mensagem, aviao: Aviao | None, relogio: int) -> None:
        if not self._saidas:
            return
        if "avr" in self._saidas:
            self._saidas["avr"].publicar(linha_avr(msg.bruto))
        if "beast" in self._saidas:
            self._saidas["beast"].publicar(quadro_beast(msg.bruto, relogio, msg.nivel_db))
        if "sbs" in self._saidas and aviao is not None:
            linha = linha_sbs(msg, aviao)
            if linha is not None:
                self._saidas["sbs"].publicar(linha)

    # ================================================================ alcance e histórico
    def _novo_alcance(self, setor: int, distancia: float, aviao: Aviao) -> None:
        if distancia > self._alcance_gravado.get(setor, 0.0):
            self._alcance_gravado[setor] = distancia
            try:
                self.historico.gravar_alcance(setor, distancia, aviao.icao_hex)
            except Exception:
                log.exception("Erro ao gravar alcance")

    def zerar_alcance(self) -> None:
        self.historico.zerar_alcance()
        self._alcance_gravado.clear()
        self.rastreador.alcance = [0.0] * len(self.rastreador.alcance)

    def _gravar_historico(self) -> None:
        with self.rastreador._trava:
            avioes = list(self.rastreador.avioes.values())
        try:
            self.historico.gravar(avioes)
        except Exception:
            log.exception("Erro ao gravar o histórico de aviões")

    def tique(self) -> None:
        agora = time.time()
        for aviao in self.rastreador.limpar(agora):
            self.historico.esquecer(aviao.icao)
        if self.transmissor.tem_clientes:
            self.transmissor.enviar(self._quadro())
        if self.rodando and agora - self._ultimo_historico >= INTERVALO_HISTORICO_S:
            self._ultimo_historico = agora
            self._gravar_historico()
        if agora - self._ultima_limpeza >= INTERVALO_LIMPEZA_S:
            self._ultima_limpeza = agora
            try:
                self.historico.limpar_antigos(self._config.obter().avioes.historico_dias)
            except Exception:
                log.exception("Erro ao limpar o histórico de aviões")
