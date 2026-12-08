"""Dongle simulado: gera IQ sintético em tempo real, com a mesma interface do dongle real."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

import numpy as np

from ..config.modelos import FREQ_MAX_HZ, FREQ_MIN_HZ
from ..erros import ErroSDR
from ..sim.cena import GeradorCena
from ..sim.cenario import Referencia, cenario_completo
from ..sim.emissores import Emissor
from .driver import (
    GANHOS_R828D_DECIMOS,
    DispositivoAberto,
    Driver,
    InfoDispositivo,
    ParametrosSintonia,
    ganho_mais_proximo,
    tamanho_bloco,
)

log = logging.getLogger(__name__)

ID_SIMULADOR = "sim:0"


class DriverSimulador(Driver):
    tipo = "simulador"

    def __init__(
        self,
        ruido_dbfs: float = -35.0,
        emissores: Callable[[], list[Emissor]] | None = None,
        referencia: Referencia | None = None,
    ) -> None:
        self.ruido_dbfs = ruido_dbfs
        self._fabrica_emissores = emissores
        self._referencia = referencia

    def listar(self) -> list[InfoDispositivo]:
        return [
            InfoDispositivo(
                id=ID_SIMULADOR,
                tipo=self.tipo,
                nome="Simulador",
                serial="SIMULADOR",
                fabricante="SDR Studio",
                produto="Dongle simulado (R828D)",
            )
        ]

    def abrir(self, info: InfoDispositivo) -> DispositivoAberto:
        if self._fabrica_emissores is not None:
            emissores = self._fabrica_emissores()
        else:
            emissores = cenario_completo(self._referencia)
        return DispositivoSimulado(info, GeradorCena(emissores, self.ruido_dbfs))


class DispositivoSimulado(DispositivoAberto):
    def __init__(self, info: InfoDispositivo, cena: GeradorCena) -> None:
        self.info = info
        self.cena = cena
        self.tuner = "R828D (simulado)"
        self.ganhos_db = [g / 10.0 for g in GANHOS_R828D_DECIMOS]
        self.bias_tee = False
        self._params: ParametrosSintonia | None = None
        self._thread: threading.Thread | None = None
        self._parar = threading.Event()
        self._trava = threading.Lock()

    def aplicar(self, params: ParametrosSintonia) -> ParametrosSintonia:
        if not FREQ_MIN_HZ <= params.frequencia_hz <= FREQ_MAX_HZ:
            raise ErroSDR("FREQUENCIA_INVALIDA", minimo="500 kHz", maximo="1,766 GHz")
        if not (
            225_001 <= params.taxa_amostragem <= 300_000
            or 900_001 <= params.taxa_amostragem <= 3_200_000
        ):
            raise ErroSDR("TAXA_INVALIDA", taxa=f"{params.taxa_amostragem / 1e6:.3f} MS/s")
        ganho = (
            None if params.ganho_db is None else ganho_mais_proximo(self.ganhos_db, params.ganho_db)
        )
        efetivo = params.com(ganho_db=ganho)
        with self._trava:
            self._params = efetivo
        return efetivo

    def definir_bias_tee(self, ligado: bool) -> None:
        self.bias_tee = bool(ligado)
        log.info("Simulador: bias-tee %s", "ligado" if ligado else "desligado")

    def iniciar(
        self, ao_receber: Callable[[np.ndarray], None], ao_erro: Callable[[ErroSDR], None]
    ) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._parar.clear()

        def executar() -> None:
            proximo = time.monotonic()
            try:
                while not self._parar.is_set():
                    with self._trava:
                        p = self._params
                    if p is None:
                        time.sleep(0.05)
                        proximo = time.monotonic()
                        continue
                    n = tamanho_bloco(p.taxa_amostragem)
                    dados = self.cena.gerar(p.frequencia_hz, p.taxa_amostragem, p.ganho_db, n)
                    ao_receber(dados)
                    proximo += n / p.taxa_amostragem
                    espera = proximo - time.monotonic()
                    if espera > 0:
                        self._parar.wait(espera)
                    elif espera < -1.0:
                        proximo = time.monotonic()  # atrasou demais: recomeça o relógio
            except Exception as e:  # pragma: no cover - defensivo
                log.exception("Erro no simulador")
                ao_erro(ErroSDR("DONGLE_FALHA", detalhe=str(e)))

        self._thread = threading.Thread(target=executar, name="simulador", daemon=True)
        self._thread.start()

    def parar(self) -> None:
        self._parar.set()
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None

    def fechar(self) -> None:
        self.parar()
        self.bias_tee = False

    @property
    def transmitindo(self) -> bool:
        return self._thread is not None and self._thread.is_alive()
