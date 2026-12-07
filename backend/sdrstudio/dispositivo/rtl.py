"""Driver do dongle real, via pyrtlsdr + librtlsdr do fork rtl-sdr-blog.

O V4 (R828D + upconverter de HF) precisa da biblioteca do fork rtl-sdr-blog; a
librtlsdr antiga não sabe trocar as entradas de HF/VHF/UHF do V4. Por isso o
programa procura primeiro a DLL que ele mesmo distribui (pasta ``driver``) e
carrega esse arquivo pelo caminho completo, para não pegar por engano uma
``rtlsdr.dll`` antiga que esteja no PATH ou no System32.
"""

from __future__ import annotations

import ctypes
import logging
import os
import sys
import threading
import time
import types
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from ..erros import ErroSDR, erro_de_libusb
from .driver import (
    NOMES_TUNER,
    DispositivoAberto,
    Driver,
    InfoDispositivo,
    ParametrosSintonia,
    ganho_mais_proximo,
    tamanho_bloco,
)

log = logging.getLogger(__name__)

NOME_DLL = (
    "rtlsdr.dll"
    if sys.platform == "win32"
    else ("librtlsdr.dylib" if sys.platform == "darwin" else "librtlsdr.so")
)


def pastas_driver_padrao() -> list[Path]:
    """Pastas onde procurar a biblioteca distribuída com o programa."""
    pastas: list[Path] = []
    env = os.environ.get("SDRSTUDIO_DRIVER")
    if env:
        pastas.append(Path(env))
    base_congelada = getattr(sys, "_MEIPASS", None)
    if base_congelada:  # executável gerado pelo PyInstaller
        pastas.append(Path(base_congelada) / "driver")
        pastas.append(Path(sys.executable).parent / "driver")
    raiz_backend = Path(__file__).resolve().parents[2]
    pastas.append(raiz_backend / "driver")
    return pastas


class _Biblioteca:
    """Carrega o módulo ``rtlsdr`` (pyrtlsdr) apontando para a DLL certa."""

    def __init__(self, pastas: list[Path]) -> None:
        self._pastas = pastas
        self._trava = threading.Lock()
        self.modulo: Any = None
        self.caminho: str | None = None
        self.erro: ErroSDR | None = None
        self._ultima_falha = 0.0

    def carregar(self, forcar: bool = False) -> Any:
        with self._trava:
            if self.modulo is not None:
                return self.modulo
            # Depois de uma falha, só tenta de novo de tempos em tempos (ou se pedirem).
            if (
                self.erro is not None
                and not forcar
                and time.monotonic() - self._ultima_falha < 30.0
            ):
                raise self.erro
            self._preparar_carregador()
            try:
                import rtlsdr  # noqa: PLC0415 - importação tardia proposital

                self.modulo = rtlsdr
                self.erro = None
                log.info(
                    "Biblioteca librtlsdr carregada (%s)", self.caminho or "busca padrão do sistema"
                )
                return rtlsdr
            except Exception as e:  # ImportError, OSError
                if self.erro is None:
                    log.warning("Não foi possível carregar a librtlsdr: %s", e)
                self.erro = ErroSDR("DRIVER_NAO_ENCONTRADO")
                self._ultima_falha = time.monotonic()
                sys.modules.pop("pyrtlsdrlib", None)
                raise self.erro from e

    def _preparar_carregador(self) -> None:
        """Faz o pyrtlsdr carregar a DLL pelo caminho completo, se ela existir."""
        for pasta in self._pastas:
            candidato = pasta / NOME_DLL
            if not candidato.is_file():
                continue
            if sys.platform == "win32":
                try:
                    os.add_dll_directory(str(pasta))  # dependências (ex.: libusb-1.0.dll)
                except (OSError, AttributeError):
                    pass
                os.environ["PATH"] = str(pasta) + os.pathsep + os.environ.get("PATH", "")
            caminho = str(candidato)
            self.caminho = caminho

            # O pyrtlsdr tenta primeiro "import pyrtlsdrlib"; fornecemos um carregador próprio.
            modulo = types.ModuleType("pyrtlsdrlib")
            modulo.load_librtlsdr = lambda c=caminho: ctypes.CDLL(c)  # type: ignore[attr-defined]
            sys.modules["pyrtlsdrlib"] = modulo
            return


class DriverRtlSdr(Driver):
    tipo = "rtlsdr"

    def __init__(self, pastas: list[Path] | None = None) -> None:
        self._bib = _Biblioteca(pastas if pastas is not None else pastas_driver_padrao())

    def redescobrir(self) -> None:
        try:
            self._bib.carregar(forcar=True)
        except ErroSDR:
            pass

    def estado(self) -> dict:
        try:
            self._bib.carregar()
        except ErroSDR as e:
            return {"tipo": self.tipo, "ok": False, "erro": e.como_dict(), "biblioteca": None}
        return {"tipo": self.tipo, "ok": True, "erro": None, "biblioteca": self._bib.caminho}

    def listar(self) -> list[InfoDispositivo]:
        try:
            mod = self._bib.carregar()
        except ErroSDR:
            return []
        lib = mod.librtlsdr
        quantidade = int(lib.rtlsdr_get_device_count())
        vistos: dict[str, int] = {}
        resultado: list[InfoDispositivo] = []
        for indice in range(quantidade):
            nome_bruto = lib.rtlsdr_get_device_name(indice)
            nome = nome_bruto.decode("utf-8", "replace") if nome_bruto else "RTL-SDR"
            fab = (ctypes.c_ubyte * 256)()
            prod = (ctypes.c_ubyte * 256)()
            ser = (ctypes.c_ubyte * 256)()
            r = lib.rtlsdr_get_device_usb_strings(indice, fab, prod, ser)
            if r != 0:
                # Normalmente: driver USB errado (Windows) ou dongle aberto por outro programa.
                erro = erro_de_libusb(r, "leitura dos dados USB")
                resultado.append(
                    InfoDispositivo(
                        id=f"rtl:indice{indice}",
                        tipo=self.tipo,
                        nome=nome,
                        indice=indice,
                        acessivel=False,
                        erro=erro.como_dict(),
                    )
                )
                continue
            fabricante = _texto(fab)
            produto = _texto(prod)
            serial = _texto(ser) or f"sem-serial-{indice}"
            base = f"rtl:{serial}"
            repeticao = vistos.get(base, 0)
            vistos[base] = repeticao + 1
            id_disp = base if repeticao == 0 else f"{base}#{repeticao}"
            resultado.append(
                InfoDispositivo(
                    id=id_disp,
                    tipo=self.tipo,
                    nome=_nome_amigavel(fabricante, produto, nome),
                    serial=serial,
                    indice=indice,
                    fabricante=fabricante,
                    produto=produto,
                )
            )
        return resultado

    def abrir(self, info: InfoDispositivo) -> DispositivoAberto:
        mod = self._bib.carregar()
        # Reencontra o índice atual pelo id (o índice muda quando se reconecta o USB).
        atual = next((d for d in self.listar() if d.id == info.id), None)
        if atual is None or atual.indice is None:
            raise ErroSDR("DONGLE_NAO_ENCONTRADO")
        if not atual.acessivel and atual.erro:
            raise ErroSDR(atual.erro["codigo"])
        try:
            sdr = mod.RtlSdr(device_index=atual.indice)
        except Exception as e:
            raise erro_de_libusb(getattr(e, "errno", None), "abertura") from e
        return DispositivoRtlSdr(atual, sdr)


def _texto(buf: Any) -> str:
    return bytes(b for b in buf if b).decode("utf-8", "replace").strip()


def _nome_amigavel(fabricante: str, produto: str, nome_lib: str) -> str:
    if "blog v4" in produto.lower():
        return "RTL-SDR Blog V4"
    if "rtlsdrblog" in fabricante.lower().replace(" ", "") or "blog v3" in produto.lower():
        return f"RTL-SDR Blog ({produto})" if produto else "RTL-SDR Blog"
    return nome_lib or produto or "RTL-SDR"


class DispositivoRtlSdr(DispositivoAberto):
    def __init__(self, info: InfoDispositivo, sdr: Any) -> None:
        self.info = info
        self._sdr = sdr
        self._trava = threading.RLock()
        self._thread: threading.Thread | None = None
        self._parando = False
        self._params: ParametrosSintonia | None = None
        try:
            tipo_tuner = int(sdr.get_tuner_type())
        except Exception:
            tipo_tuner = 0
        self.tuner = NOMES_TUNER.get(tipo_tuner, "desconhecido")
        self.ganhos_db = [g / 10.0 for g in getattr(sdr, "gain_values", [])]

    # ------------------------------------------------------------ configuração
    def aplicar(self, params: ParametrosSintonia) -> ParametrosSintonia:
        with self._trava:
            antes = self._params
            try:
                if antes is None or antes.taxa_amostragem != params.taxa_amostragem:
                    self._sdr.set_sample_rate(params.taxa_amostragem)
                if antes is None or antes.ppm != params.ppm:
                    # A librtlsdr devolve erro se o valor não mudou; por isso o "if".
                    if params.ppm != 0 or antes is not None:
                        self._sdr.set_freq_correction(params.ppm)
                if antes is None or antes.frequencia_hz != params.frequencia_hz:
                    self._sdr.set_center_freq(params.frequencia_hz)
                ganho_efetivo: float | None
                if params.ganho_db is None:
                    self._sdr.set_gain("auto")
                    ganho_efetivo = None
                else:
                    ganho_efetivo = ganho_mais_proximo(self.ganhos_db, params.ganho_db)
                    self._sdr.set_gain(ganho_efetivo)
                if antes is None or antes.rtl_agc != params.rtl_agc:
                    self._sdr.set_agc_mode(params.rtl_agc)
            except ErroSDR:
                raise
            except Exception as e:
                raise erro_de_libusb(getattr(e, "errno", None), "configuração do tuner") from e
            efetivo = params.com(ganho_db=ganho_efetivo)
            self._params = efetivo
            return efetivo

    def definir_bias_tee(self, ligado: bool) -> None:
        with self._trava:
            try:
                self._sdr.set_bias_tee(bool(ligado))
            except AttributeError as e:
                raise ErroSDR(
                    "DONGLE_FALHA", detalhe="esta versão do driver não controla o bias-tee"
                ) from e
            except Exception as e:
                raise erro_de_libusb(getattr(e, "errno", None), "bias-tee") from e

    # ------------------------------------------------------------ transmissão
    def iniciar(
        self,
        ao_receber: Callable[[np.ndarray], None],
        ao_erro: Callable[[ErroSDR], None],
    ) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        taxa = self._params.taxa_amostragem if self._params else 2_400_000
        num_bytes = 2 * tamanho_bloco(taxa)
        self._parando = False

        def callback(valores: Any, _contexto: Any) -> None:
            if self._parando:
                return
            ao_receber(np.frombuffer(valores, dtype=np.uint8).copy())

        def executar() -> None:
            try:
                self._sdr.read_bytes_async(callback, num_bytes)
            except Exception as e:
                if not self._parando:
                    log.error("Leitura do dongle interrompida: %s", e)
                    ao_erro(erro_de_libusb(getattr(e, "errno", -4), "leitura"))
                return
            if not self._parando:
                # read_async retornou sem pedido de parada: dongle removido.
                ao_erro(ErroSDR("DONGLE_DESCONECTADO"))

        self._thread = threading.Thread(
            target=executar, name=f"leitura-{self.info.id}", daemon=True
        )
        self._thread.start()

    def parar(self) -> None:
        thread = self._thread
        if thread is None:
            return
        self._parando = True
        try:
            self._sdr.cancel_read_async()
        except Exception as e:
            log.debug("cancel_read_async: %s", e)
        thread.join(timeout=3.0)
        if thread.is_alive():
            log.warning("A leitura do dongle não terminou a tempo")
        self._thread = None

    def fechar(self) -> None:
        self.parar()
        with self._trava:
            try:
                self._sdr.set_bias_tee(False)
            except Exception:
                pass
            try:
                self._sdr.close()
            except Exception as e:
                log.debug("close: %s", e)

    @property
    def transmitindo(self) -> bool:
        return self._thread is not None and self._thread.is_alive()
