"""Gerenciador de dispositivos: quem está usando cada dongle, e como transferi-lo.

Regras:
- Cada dongle tem no máximo uma *concessão* ativa (um dono: Receptor, Aviões...).
- Liberação sob demanda: o dongle só troca de dono quando outra função precisa
  dele. Pedidos interativos de mesma prioridade transferem o dongle se o
  usuário confirmar (``forcar=True``); tarefas agendadas têm prioridade maior e
  não são interrompidas por pedidos interativos.
- O dono pode ter vários assinantes do mesmo fluxo IQ (ex.: ouvir e gravar).
- Ao ficar sem dono, o dongle fica aberto alguns segundos (troca rápida entre
  abas) e depois é fechado, com o bias-tee desligado.
- Se o dongle for desconectado, a concessão continua; o gerenciador tenta
  reabrir pelo número de série e retoma o fluxo sozinho.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from ..config import FREQ_MAX_HZ, FREQ_MIN_HZ, ArmazemConfig
from ..erros import ErroSDR
from ..eventos import BarramentoEventos
from .driver import DispositivoAberto, Driver, InfoDispositivo, ParametrosSintonia
from .stream import Assinatura, Distribuidor

log = logging.getLogger(__name__)

PRIORIDADE_INTERATIVA = 10
PRIORIDADE_AGENDADA = 50
SEGUNDOS_OCIOSO_ANTES_DE_FECHAR = 5.0
INTERVALO_RECONEXAO = 2.0

AoRevogar = Callable[[str], None]
AoErro = Callable[[ErroSDR], None]
AoReconectar = Callable[[], None]


class Concessao:
    """Direito de uso exclusivo de um dongle por uma função do programa."""

    def __init__(
        self,
        gerenciador: GerenciadorDispositivos,
        dispositivo_id: str,
        consumidor: str,
        nome: str,
        prioridade: int,
        ao_revogar: AoRevogar | None,
        ao_erro: AoErro | None,
        ao_reconectar: AoReconectar | None,
    ) -> None:
        self._ger = gerenciador
        self.dispositivo_id = dispositivo_id
        self.consumidor = consumidor
        self.nome = nome
        self.prioridade = prioridade
        self.ao_revogar = ao_revogar
        self.ao_erro = ao_erro
        self.ao_reconectar = ao_reconectar
        self.ativa = True
        # Taxa pedida pela função (ex.: 2 MS/s para ADS-B). Mudanças da taxa em
        # Configurações não a alteram; sem ela, vale a taxa configurada no dongle.
        self.taxa_fixa: int | None = None

    @property
    def parametros(self) -> ParametrosSintonia:
        return self._ger._parametros(self)

    def aplicar(self, **mudancas: object) -> ParametrosSintonia:
        return self._ger._aplicar(self, mudancas)

    def assinar(self, nome: str, capacidade: int = 32) -> Assinatura:
        return self._ger._assinar(self, nome, capacidade)

    def cancelar_assinatura(self, assinatura: Assinatura) -> None:
        self._ger._cancelar_assinatura(self, assinatura)

    def liberar(self) -> None:
        self._ger.liberar(self)

    def descricao_dispositivo(self) -> dict:
        return self._ger._descricao(self.dispositivo_id)


@dataclass
class _Slot:
    info: InfoDispositivo
    driver: Driver
    distribuidor: Distribuidor = field(default_factory=Distribuidor)
    aberto: DispositivoAberto | None = None
    concessao: Concessao | None = None
    params: ParametrosSintonia | None = None
    bias_tee: bool = False
    desconectado: bool = False
    precisa_fechar: bool = False
    fechar_em: float | None = None
    ultima_tentativa: float = 0.0


class GerenciadorDispositivos:
    def __init__(
        self,
        drivers: list[Driver],
        config: ArmazemConfig,
        eventos: BarramentoEventos,
        preferir_simulador: bool = False,
    ) -> None:
        self._drivers = drivers
        self._config = config
        self._eventos = eventos
        self.preferir_simulador = preferir_simulador
        self._slots: dict[str, _Slot] = {}
        self._trava = threading.RLock()
        self._parar = threading.Event()
        self._vigia: threading.Thread | None = None

    # ================================================================ ciclo de vida
    def iniciar(self) -> None:
        self._atualizar_lista()
        self._parar.clear()
        self._vigia = threading.Thread(target=self._vigiar, name="vigia-dispositivos", daemon=True)
        self._vigia.start()

    def encerrar(self) -> None:
        self._parar.set()
        if self._vigia is not None:
            self._vigia.join(timeout=3.0)
        callbacks: list[Callable[[], None]] = []
        with self._trava:
            for slot in self._slots.values():
                if slot.concessao is not None:
                    c = slot.concessao
                    c.ativa = False
                    slot.concessao = None
                    slot.distribuidor.encerrar_todas("encerrando")
                    if c.ao_revogar:
                        callbacks.append(lambda c=c: c.ao_revogar("O programa está encerrando."))  # type: ignore[misc]
                self._fechar_slot(slot)
        for cb in callbacks:
            _chamar_seguro(cb)

    # ================================================================ listagem
    def listar(self, atualizar: bool = True, redescobrir: bool = False) -> list[dict]:
        if redescobrir:
            for driver in self._drivers:
                driver.redescobrir()
        if atualizar:
            self._atualizar_lista()
        with self._trava:
            return [self._descricao(i) for i in self._slots]

    def estado_drivers(self) -> list[dict]:
        return [d.estado() for d in self._drivers]

    def _descricao(self, dispositivo_id: str) -> dict:
        with self._trava:
            slot = self._slots.get(dispositivo_id)
            if slot is None:
                return {}
            d = slot.info.como_dict()
            aberto = slot.aberto
            d.update(
                {
                    "aberto": aberto is not None,
                    "transmitindo": bool(aberto and aberto.transmitindo),
                    "consumidor": slot.concessao.consumidor if slot.concessao else None,
                    "consumidor_nome": slot.concessao.nome if slot.concessao else None,
                    "bias_tee": slot.bias_tee,
                    "desconectado": slot.desconectado,
                    "tuner": aberto.tuner if aberto else None,
                    "ganhos_db": aberto.ganhos_db if aberto else None,
                    "frequencia_hz": slot.params.frequencia_hz if slot.params else None,
                    "taxa_amostragem": slot.params.taxa_amostragem if slot.params else None,
                    "ganho_db": slot.params.ganho_db if slot.params else None,
                }
            )
            return d

    def _atualizar_lista(self) -> None:
        encontrados: list[tuple[InfoDispositivo, Driver]] = []
        for driver in self._drivers:
            try:
                for info in driver.listar():
                    encontrados.append((info, driver))
            except Exception:
                log.exception("Erro ao listar dispositivos (%s)", driver.tipo)
        mudou = False
        with self._trava:
            indices_abertos = {
                (s.driver.tipo, s.info.indice) for s in self._slots.values() if s.aberto is not None
            }
            ids = set()
            for info, driver in encontrados:
                # No Windows, um dongle aberto por nós aparece como "inacessível" na listagem.
                if not info.acessivel and (driver.tipo, info.indice) in indices_abertos:
                    continue
                ids.add(info.id)
                slot = self._slots.get(info.id)
                if slot is None:
                    self._slots[info.id] = _Slot(info=info, driver=driver)
                    mudou = True
                elif slot.aberto is None:
                    if slot.info != info:
                        slot.info = info
                        mudou = True
            for i in list(self._slots):
                slot = self._slots[i]
                if i not in ids and slot.aberto is None and slot.concessao is None:
                    del self._slots[i]
                    mudou = True
        if mudou:
            self._eventos.publicar("dispositivos")

    # ================================================================ concessões
    def adquirir(
        self,
        consumidor: str,
        nome: str,
        prioridade: int = PRIORIDADE_INTERATIVA,
        preferencia: str = "auto",
        frequencia_hz: int | None = None,
        taxa: int | None = None,
        forcar: bool = False,
        ao_revogar: AoRevogar | None = None,
        ao_erro: AoErro | None = None,
        ao_reconectar: AoReconectar | None = None,
    ) -> Concessao:
        """Obtém um dongle. Pode bloquear (abertura USB): chame fora do loop asyncio."""
        if frequencia_hz is not None:
            _validar_frequencia(frequencia_hz)
        if not self._slots:
            self._atualizar_lista()
        revogar_depois: list[Callable[[], None]] = []
        with self._trava:
            slot = self._escolher(consumidor, nome, prioridade, preferencia, forcar)
            anterior = slot.concessao
            if anterior is not None:
                anterior.ativa = False
                slot.concessao = None
                slot.distribuidor.encerrar_todas("transferido")
                if anterior.consumidor != consumidor:
                    mensagem = f"{anterior.nome} parou: o dongle foi transferido para {nome}."
                    if anterior.ao_revogar:
                        revogar_depois.append(lambda c=anterior, m=mensagem: c.ao_revogar(m))  # type: ignore[misc]
                    self._eventos.avisar(mensagem, "info")
            if slot.desconectado:
                raise ErroSDR("DONGLE_DESCONECTADO")
            if slot.aberto is None:
                slot.aberto = slot.driver.abrir(slot.info)
                if slot.bias_tee:
                    slot.aberto.definir_bias_tee(True)
            cfg = self._config.obter().dongle(slot.info.id)
            base = slot.params
            params = ParametrosSintonia(
                frequencia_hz=int(frequencia_hz or (base.frequencia_hz if base else 100_000_000)),
                taxa_amostragem=int(taxa or cfg.taxa_amostragem),
                ganho_db=None if cfg.ganho_auto else cfg.ganho_db,
                ppm=cfg.ppm,
                rtl_agc=cfg.rtl_agc,
            )
            try:
                slot.params = slot.aberto.aplicar(params)
            except ErroSDR:
                self._fechar_slot(slot)
                raise
            concessao = Concessao(
                self, slot.info.id, consumidor, nome, prioridade, ao_revogar, ao_erro, ao_reconectar
            )
            concessao.taxa_fixa = int(taxa) if taxa else None
            slot.concessao = concessao
            slot.fechar_em = None
            self._iniciar_fluxo(slot)
        for cb in revogar_depois:
            _chamar_seguro(cb)
        log.info("Dongle %s concedido para %s", slot.info.id, nome)
        self._eventos.publicar("dispositivos")
        return concessao

    def _escolher(
        self, consumidor: str, nome: str, prioridade: int, preferencia: str, forcar: bool
    ) -> _Slot:
        if preferencia and preferencia != "auto":
            slot = self._slots.get(preferencia)
            if slot is None:
                self._atualizar_lista()
                slot = self._slots.get(preferencia)
            if slot is None:
                raise ErroSDR("DONGLE_NAO_ENCONTRADO")
            self._verificar_ocupacao(slot, consumidor, prioridade, forcar)
            return slot
        candidatos = self._candidatos_auto()
        if not candidatos:
            raise ErroSDR("DONGLE_NAO_ENCONTRADO")
        # 1º: o mesmo consumidor já tem um dongle; 2º: um livre; 3º: um ocupado (transferência).
        for slot in candidatos:
            if slot.concessao is not None and slot.concessao.consumidor == consumidor:
                return slot
        for slot in candidatos:
            if slot.concessao is None:
                return slot
        ocupado = min(candidatos, key=lambda s: s.concessao.prioridade if s.concessao else 0)
        self._verificar_ocupacao(ocupado, consumidor, prioridade, forcar)
        return ocupado

    def _candidatos_auto(self) -> list[_Slot]:
        padrao = self._config.obter().dispositivo_padrao
        acessiveis = [s for s in self._slots.values() if s.info.acessivel and not s.desconectado]
        reais = [s for s in acessiveis if s.info.tipo != "simulador"]
        simulados = [s for s in acessiveis if s.info.tipo == "simulador"]
        ordem = (simulados + reais) if self.preferir_simulador else list(reais)
        # Dongle padrão escolhido em Configurações (pode ser o simulador) vem primeiro.
        escolhido = self._slots.get(padrao) if padrao and padrao != "auto" else None
        if escolhido is not None and escolhido.info.acessivel and not escolhido.desconectado:
            ordem = [escolhido] + [s for s in ordem if s is not escolhido]
        return ordem

    def _verificar_ocupacao(
        self, slot: _Slot, consumidor: str, prioridade: int, forcar: bool
    ) -> None:
        atual = slot.concessao
        if atual is None or atual.consumidor == consumidor:
            if not slot.info.acessivel and slot.info.erro:
                raise ErroSDR(slot.info.erro["codigo"])
            return
        if atual.prioridade > prioridade:
            raise ErroSDR("DONGLE_RESERVADO", consumidor=atual.nome)
        if not forcar:
            raise ErroSDR("DONGLE_OCUPADO", consumidor=atual.nome)

    def liberar(self, concessao: Concessao, motivo: str | None = None) -> None:
        with self._trava:
            slot = self._slots.get(concessao.dispositivo_id)
            concessao.ativa = False
            if slot is None or slot.concessao is not concessao:
                return
            slot.concessao = None
            slot.distribuidor.encerrar_todas(motivo or "liberado")
            if slot.aberto is not None:
                slot.aberto.parar()
            slot.fechar_em = time.monotonic() + SEGUNDOS_OCIOSO_ANTES_DE_FECHAR
        log.info("Dongle %s liberado por %s", concessao.dispositivo_id, concessao.nome)
        self._eventos.publicar("dispositivos")

    # ---------------------------------------------------------------- uso da concessão
    def _slot_da_concessao(self, concessao: Concessao) -> _Slot:
        slot = self._slots.get(concessao.dispositivo_id)
        if slot is None or slot.concessao is not concessao or not concessao.ativa:
            raise ErroSDR("DONGLE_OCUPADO", consumidor="outra função")
        return slot

    def _parametros(self, concessao: Concessao) -> ParametrosSintonia:
        with self._trava:
            slot = self._slot_da_concessao(concessao)
            assert slot.params is not None
            return slot.params

    def _aplicar(self, concessao: Concessao, mudancas: dict) -> ParametrosSintonia:
        if "frequencia_hz" in mudancas:
            _validar_frequencia(int(mudancas["frequencia_hz"]))
        with self._trava:
            slot = self._slot_da_concessao(concessao)
            assert slot.params is not None
            novo = slot.params.com(**mudancas)
            if "taxa_amostragem" in mudancas:
                concessao.taxa_fixa = int(mudancas["taxa_amostragem"])  # type: ignore[call-overload,unused-ignore]
            if slot.aberto is None:  # desconectado: aplica quando reconectar
                slot.params = novo
                return novo
            slot.params = slot.aberto.aplicar(novo)
            return slot.params

    def _assinar(self, concessao: Concessao, nome: str, capacidade: int) -> Assinatura:
        with self._trava:
            slot = self._slot_da_concessao(concessao)
            return slot.distribuidor.assinar(nome, capacidade)

    def _cancelar_assinatura(self, concessao: Concessao, assinatura: Assinatura) -> None:
        with self._trava:
            slot = self._slots.get(concessao.dispositivo_id)
            if slot is not None:
                slot.distribuidor.remover(assinatura)

    # ================================================================ ajustes do dongle
    def definir_bias_tee(self, dispositivo_id: str, ligado: bool) -> None:
        with self._trava:
            slot = self._slots.get(dispositivo_id)
            if slot is None:
                raise ErroSDR("DONGLE_NAO_ENCONTRADO")
            if slot.aberto is not None:
                slot.aberto.definir_bias_tee(ligado)
            slot.bias_tee = bool(ligado)
        estado = "ligado" if ligado else "desligado"
        self._eventos.avisar(
            f"Bias-tee {estado} em {slot.info.nome}.", "aviso" if ligado else "info"
        )
        self._eventos.publicar("dispositivos")

    def reaplicar_config(self) -> None:
        """Reaplica ganho, PPM, taxa e AGC dos dongles abertos (após mudar a configuração)."""
        config = self._config.obter()
        with self._trava:
            for slot in self._slots.values():
                if slot.aberto is None or slot.params is None:
                    continue
                cfg = config.dongle(slot.info.id)
                fixa = slot.concessao.taxa_fixa if slot.concessao else None
                novo = slot.params.com(
                    taxa_amostragem=fixa or cfg.taxa_amostragem,
                    ganho_db=None if cfg.ganho_auto else cfg.ganho_db,
                    ppm=cfg.ppm,
                    rtl_agc=cfg.rtl_agc,
                )
                try:
                    slot.params = slot.aberto.aplicar(novo)
                except ErroSDR as e:
                    self._eventos.avisar(e.mensagem, "erro")
        self._eventos.publicar("dispositivos")

    def testar(self, dispositivo_id: str) -> dict:
        """Abre o dongle (se estiver livre), lê o tuner e os ganhos e fecha de novo."""
        with self._trava:
            slot = self._slots.get(dispositivo_id)
            if slot is None:
                self._atualizar_lista()
                slot = self._slots.get(dispositivo_id)
            if slot is None:
                raise ErroSDR("DONGLE_NAO_ENCONTRADO")
            if slot.aberto is not None:
                return {
                    "ok": True,
                    "tuner": slot.aberto.tuner,
                    "ganhos_db": slot.aberto.ganhos_db,
                    "em_uso": True,
                }
            aberto = slot.driver.abrir(slot.info)
            try:
                return {
                    "ok": True,
                    "tuner": aberto.tuner,
                    "ganhos_db": aberto.ganhos_db,
                    "em_uso": False,
                }
            finally:
                aberto.fechar()

    # ================================================================ fluxo e erros
    def _iniciar_fluxo(self, slot: _Slot) -> None:
        assert slot.aberto is not None

        def ao_receber(dados: object) -> None:
            p = slot.params
            if p is not None:
                slot.distribuidor.publicar(dados, p.frequencia_hz, p.taxa_amostragem)  # type: ignore[arg-type]

        def ao_erro(erro: ErroSDR) -> None:
            self._ao_erro_leitura(slot, erro)

        slot.aberto.iniciar(ao_receber, ao_erro)

    def _ao_erro_leitura(self, slot: _Slot, erro: ErroSDR) -> None:
        with self._trava:
            if slot.desconectado:
                return
            slot.desconectado = True
            slot.precisa_fechar = True
            slot.ultima_tentativa = time.monotonic()
            concessao = slot.concessao
        self._eventos.avisar(
            f"{slot.info.nome}: {erro.mensagem} Tentando reconectar…", "erro", codigo=erro.codigo
        )
        if concessao is not None and concessao.ao_erro:
            _chamar_seguro(lambda: concessao.ao_erro(erro))  # type: ignore[misc]
        self._eventos.publicar("dispositivos")

    def _fechar_slot(self, slot: _Slot) -> None:
        aberto = slot.aberto
        slot.aberto = None
        slot.precisa_fechar = False
        slot.fechar_em = None
        if aberto is not None:
            try:
                aberto.fechar()
            except Exception:
                log.exception("Erro ao fechar %s", slot.info.id)
        slot.bias_tee = False

    def _vigiar(self) -> None:
        while not self._parar.wait(0.5):
            agora = time.monotonic()
            reconectar: list[_Slot] = []
            mudou = False
            with self._trava:
                for slot in list(self._slots.values()):
                    if slot.precisa_fechar:
                        aberto, slot.aberto = slot.aberto, None
                        slot.precisa_fechar = False
                        if aberto is not None:
                            _chamar_seguro(aberto.fechar)
                        mudou = True
                    if (
                        slot.concessao is None
                        and slot.aberto is not None
                        and slot.fechar_em is not None
                        and agora >= slot.fechar_em
                    ):
                        log.info("Fechando dongle ocioso %s", slot.info.id)
                        self._fechar_slot(slot)
                        mudou = True
                    if slot.desconectado and agora - slot.ultima_tentativa >= INTERVALO_RECONEXAO:
                        slot.ultima_tentativa = agora
                        reconectar.append(slot)
            for slot in reconectar:
                if self._tentar_reconectar(slot):
                    mudou = True
            if mudou:
                self._eventos.publicar("dispositivos")

    def _tentar_reconectar(self, slot: _Slot) -> bool:
        try:
            presentes = {i.id: i for i in slot.driver.listar()}
        except Exception:
            return False
        info = presentes.get(slot.info.id)
        if info is None or not info.acessivel:
            return False
        with self._trava:
            if not slot.desconectado:
                return False
            try:
                slot.info = info
                slot.aberto = slot.driver.abrir(info)
                if slot.params is not None:
                    slot.params = slot.aberto.aplicar(slot.params)
                if slot.bias_tee:
                    slot.aberto.definir_bias_tee(True)
            except ErroSDR as e:
                log.info("Reconexão de %s falhou: %s", slot.info.id, e.mensagem)
                if slot.aberto is not None:
                    _chamar_seguro(slot.aberto.fechar)
                    slot.aberto = None
                return False
            slot.desconectado = False
            concessao = slot.concessao
            if concessao is not None:
                self._iniciar_fluxo(slot)
            else:
                slot.fechar_em = time.monotonic() + SEGUNDOS_OCIOSO_ANTES_DE_FECHAR
        self._eventos.avisar(f"{slot.info.nome} reconectado.", "info")
        if concessao is not None and concessao.ao_reconectar:
            _chamar_seguro(concessao.ao_reconectar)
        return True


def _validar_frequencia(frequencia_hz: int) -> None:
    if not FREQ_MIN_HZ <= frequencia_hz <= FREQ_MAX_HZ:
        raise ErroSDR("FREQUENCIA_INVALIDA", minimo="500 kHz", maximo="1,766 GHz")


def _chamar_seguro(func: Callable[[], object]) -> None:
    try:
        func()
    except Exception:
        log.exception("Erro em callback do gerenciador de dispositivos")
