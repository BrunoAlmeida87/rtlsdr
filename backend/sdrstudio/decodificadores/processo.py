"""Subprocesso controlado: iniciar/parar, registro das mensagens e reinício automático.

- A saída padrão é lida linha a linha e entregue a ``ao_linha``; se ela devolver
  ``False`` (não era dado), a linha vai para o registro do decodificador.
- A saída de erro vai sempre para o registro (últimas linhas em memória e log).
- Se o programa terminar sozinho, ele é reiniciado com espera crescente
  (1, 2, 5, 10, 30 s). Muitas quedas seguidas em pouco tempo = estado "falhou",
  com as últimas mensagens dele na explicação.
- No Windows, os processos entram num *Job Object* com
  ``KILL_ON_JOB_CLOSE``: se o SDR Studio fechar de repente (ou for morto pelo
  Gerenciador de Tarefas), o Windows encerra os decodificadores junto.
"""

from __future__ import annotations

import logging
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import IO, Any

from .localizador import CRIAR_SEM_JANELA, motivo_saida_windows

log = logging.getLogger(__name__)

ESPERAS_REINICIO = (1.0, 2.0, 5.0, 10.0, 30.0)
MAX_QUEDAS = 5
JANELA_QUEDAS_S = 120.0
TEMPO_ESTAVEL_S = 60.0

AoLinha = Callable[[str], bool]


class ProcessoGerenciado:
    def __init__(
        self,
        nome: str,
        ao_linha: AoLinha | None = None,
        ao_mudar: Callable[[], None] | None = None,
        linhas_registro: int = 400,
        esperas: tuple[float, ...] = ESPERAS_REINICIO,
    ) -> None:
        self.nome = nome
        self.ao_linha = ao_linha
        self.ao_mudar = ao_mudar
        self.esperas = esperas
        self._registro: deque[dict[str, Any]] = deque(maxlen=linhas_registro)
        self._trava = threading.Lock()
        self._parar = threading.Event()
        self._supervisor: threading.Thread | None = None
        self._proc: subprocess.Popen[bytes] | None = None
        self._comando: list[str] = []
        self._pasta: Path | None = None
        self.estado = "parado"  # parado | rodando | reiniciando | falhou
        self.mensagem: str | None = None
        self.reinicios = 0
        self.codigo_saida: int | None = None
        self.iniciado_em: float | None = None
        self._quedas: deque[float] = deque()

    # ================================================================ controle
    def iniciar(self, comando: list[str], pasta: Path | None = None) -> None:
        self.parar()
        with self._trava:
            self._comando = list(comando)
            self._pasta = pasta
            self._parar.clear()
            self._quedas.clear()
            self.reinicios = 0
            self.codigo_saida = None
            self.mensagem = None
            self._supervisor = threading.Thread(
                target=self._supervisionar, name=f"proc-{self.nome}", daemon=True
            )
            self._supervisor.start()

    def parar(self, tempo_limite: float = 5.0) -> None:
        self._parar.set()
        with self._trava:
            supervisor, self._supervisor = self._supervisor, None
            proc = self._proc
        if proc is not None:
            _encerrar(proc, tempo_limite)
        if supervisor is not None and supervisor is not threading.current_thread():
            supervisor.join(timeout=tempo_limite + 2.0)
        self._mudar("parado", None)

    @property
    def pid(self) -> int | None:
        proc = self._proc
        return proc.pid if proc is not None and proc.poll() is None else None

    @property
    def ativo(self) -> bool:
        return self.estado in ("rodando", "reiniciando")

    def situacao(self) -> dict[str, Any]:
        return {
            "estado": self.estado,
            "mensagem": self.mensagem,
            "pid": self.pid,
            "reinicios": self.reinicios,
            "codigo_saida": self.codigo_saida,
            "iniciado_em": self.iniciado_em,
            "comando": list(self._comando),
        }

    def registro(self, limite: int = 200) -> list[dict[str, Any]]:
        with self._trava:
            itens = list(self._registro)
        return itens[-limite:]

    def anotar(self, texto: str, fonte: str = "sdrstudio") -> None:
        with self._trava:
            self._registro.append({"instante": time.time(), "fonte": fonte, "texto": texto})

    # ================================================================ interno
    def _mudar(self, estado: str, mensagem: str | None) -> None:
        mudou = (estado, mensagem) != (self.estado, self.mensagem)
        self.estado = estado
        self.mensagem = mensagem
        if mudou and self.ao_mudar is not None:
            try:
                self.ao_mudar()
            except Exception:
                log.exception("Erro no aviso de mudança de %s", self.nome)

    def _supervisionar(self) -> None:
        tentativa = 0
        while not self._parar.is_set():
            try:
                proc = self._abrir()
            except OSError as e:
                motivo = e.strerror or str(e)
                self.anotar(f"Não foi possível iniciar: {motivo}")
                self._mudar("falhou", f"Não foi possível iniciar {self.nome}: {motivo}.")
                return
            inicio = time.monotonic()
            self.iniciado_em = time.time()
            self._mudar("rodando", None)
            leitores = [
                threading.Thread(
                    target=self._ler, args=(proc.stdout, "saida"), daemon=True, name="proc-saida"
                ),
                threading.Thread(
                    target=self._ler, args=(proc.stderr, "erro"), daemon=True, name="proc-erro"
                ),
            ]
            for t in leitores:
                t.start()
            codigo = proc.wait()
            for t in leitores:
                t.join(timeout=2.0)
            with self._trava:
                self._proc = None
            self.codigo_saida = codigo
            if self._parar.is_set():
                return
            agora = time.monotonic()
            if agora - inicio >= TEMPO_ESTAVEL_S:
                tentativa = 0
                self._quedas.clear()
            self._quedas.append(agora)
            while self._quedas and agora - self._quedas[0] > JANELA_QUEDAS_S:
                self._quedas.popleft()
            self.anotar(f"{self.nome} terminou (código {codigo}).")
            sem_abrir = motivo_saida_windows(codigo, self.nome)
            if sem_abrir:
                # Falta de DLL não se resolve reiniciando.
                self.anotar(sem_abrir)
                self._mudar("falhou", sem_abrir)
                return
            if len(self._quedas) >= MAX_QUEDAS:
                ultimas = [r["texto"] for r in self.registro(8) if r["fonte"] != "sdrstudio"]
                detalhe = f" Últimas mensagens: {' | '.join(ultimas[-3:])}" if ultimas else ""
                self._mudar(
                    "falhou",
                    f"{self.nome} parou {len(self._quedas)} vezes em pouco tempo "
                    f"(código {codigo}).{detalhe}",
                )
                return
            espera = self.esperas[min(tentativa, len(self.esperas) - 1)]
            tentativa += 1
            self.reinicios += 1
            self._mudar("reiniciando", f"{self.nome} parou (código {codigo}); reiniciando…")
            log.warning(
                "%s terminou com código %s; reiniciando em %.0f s", self.nome, codigo, espera
            )
            if self._parar.wait(espera):
                return

    def _abrir(self) -> subprocess.Popen[bytes]:
        self.anotar("Iniciando: " + " ".join(_citar(a) for a in self._comando))
        proc = subprocess.Popen(
            self._comando,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(self._pasta) if self._pasta else None,
            creationflags=CRIAR_SEM_JANELA,
            bufsize=0,
        )
        _vincular_ao_programa(proc)
        with self._trava:
            self._proc = proc
        return proc

    def _ler(self, fluxo: IO[bytes] | None, fonte: str) -> None:
        if fluxo is None:
            return
        try:
            for bruto in iter(fluxo.readline, b""):
                linha = bruto.decode("utf-8", errors="replace").rstrip("\r\n")
                if not linha:
                    continue
                consumida = False
                if fonte == "saida" and self.ao_linha is not None:
                    try:
                        consumida = bool(self.ao_linha(linha))
                    except Exception:
                        log.exception("Erro ao tratar a saída de %s", self.nome)
                if not consumida:
                    self.anotar(linha, fonte)
                    log.debug("[%s] %s", self.nome, linha)
        except (OSError, ValueError):
            pass
        finally:
            try:
                fluxo.close()
            except OSError:
                pass


def _encerrar(proc: subprocess.Popen[bytes], tempo_limite: float) -> None:
    if proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=tempo_limite)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            log.error("O processo %s não terminou", proc.pid)
    except OSError:
        pass


def _citar(argumento: str) -> str:
    return f'"{argumento}"' if " " in argumento else argumento


# ==================================================================== Windows: Job Object
_job: Any = None
_trava_job = threading.Lock()


def _vincular_ao_programa(proc: subprocess.Popen[bytes]) -> None:
    """No Windows, garante que o processo morra junto com o SDR Studio."""
    if sys.platform != "win32":
        return
    global _job
    try:
        with _trava_job:
            if _job is None:
                _job = _criar_job()
            if _job:
                _kernel32().AssignProcessToJobObject(_job, int(proc._handle))  # type: ignore[attr-defined,unused-ignore]
    except Exception:
        log.debug("Não foi possível vincular o processo ao Job Object", exc_info=True)


def _kernel32() -> Any:
    import ctypes
    from ctypes import wintypes

    k = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined,unused-ignore]
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    k.SetInformationJobObject.restype = wintypes.BOOL
    k.SetInformationJobObject.argtypes = (
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    )
    k.AssignProcessToJobObject.restype = wintypes.BOOL
    k.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    return k


def _criar_job() -> Any:
    import ctypes
    from ctypes import wintypes

    class Basico(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class ContadoresES(ctypes.Structure):
        _fields_ = [
            (n, ctypes.c_uint64)
            for n in (
                "ReadOperationCount",
                "WriteOperationCount",
                "OtherOperationCount",
                "ReadTransferCount",
                "WriteTransferCount",
                "OtherTransferCount",
            )
        ]

    class Estendido(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", Basico),
            ("IoInfo", ContadoresES),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    k = _kernel32()
    job = k.CreateJobObjectW(None, None)
    if not job:
        return False
    info = Estendido()
    info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    # 9 = JobObjectExtendedLimitInformation
    if not k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
        return False
    return job
