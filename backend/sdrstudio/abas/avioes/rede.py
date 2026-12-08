"""Entrada e saída de rede no padrão do dump1090/readsb.

Entrada (ler de outro receptor, ex.: um Raspberry Pi com readsb):
- **Beast** (porta 30005): binário, ``0x1A`` + tipo (``1`` Mode A/C, ``2`` Mode S
  curta, ``3`` Mode S longa) + relógio de 12 MHz (6 bytes) + nível (1 byte) +
  mensagem; todo byte 0x1A dentro do quadro vem duplicado.
- **AVR** (porta 30002): texto, ``*8D4840D6202CC371C32CE0576098;`` por linha
  (opcionalmente ``@`` + 12 dígitos do relógio antes da mensagem).
- **SBS/BaseStation** (porta 30003): CSV já decodificado (``MSG,3,...``).

Saída (servidores que outros programas podem ler): os mesmos três formatos.
"""

from __future__ import annotations

import logging
import socket
import threading
from collections import deque
from collections.abc import Callable
from datetime import datetime

from .modos import Mensagem

log = logging.getLogger(__name__)

ESC = 0x1A


# ==================================================================== leitura
class LeitorBeast:
    """Separa os quadros de um fluxo Beast (com o "escape" do byte 0x1A)."""

    TAMANHOS = {0x31: 2, 0x32: 7, 0x33: 14}

    def __init__(self) -> None:
        self._buf = bytearray()

    def alimentar(self, dados: bytes) -> list[tuple[bytes, float | None, int]]:
        """Devolve ``(mensagem, nível dBFS, relógio 12 MHz)`` de cada quadro Mode S completo."""
        self._buf += dados
        saida: list[tuple[bytes, float | None, int]] = []
        b = self._buf
        i = 0
        while True:
            inicio = b.find(bytes([ESC]), i)
            if inicio < 0 or inicio + 2 > len(b):
                break
            tipo = b[inicio + 1]
            if tipo == ESC:  # 0x1A 0x1A fora de quadro: lixo
                i = inicio + 2
                continue
            tamanho = self.TAMANHOS.get(tipo)
            if tamanho is None:
                i = inicio + 1
                continue
            precisa = 6 + 1 + tamanho
            corpo = bytearray()
            j = inicio + 2
            completo = False
            invalido = False
            while j < len(b):
                c = b[j]
                if c == ESC:
                    if j + 1 >= len(b):
                        break
                    if b[j + 1] != ESC:
                        invalido = True  # começou outro quadro no meio
                        break
                    j += 1
                corpo.append(c)
                j += 1
                if len(corpo) == precisa:
                    completo = True
                    break
            if invalido:
                i = j
                continue
            if not completo:
                i = inicio
                break
            relogio = int.from_bytes(corpo[:6], "big")
            nivel_byte = corpo[6]
            nivel = 20.0 * _log10(nivel_byte / 255.0) if nivel_byte else None
            if tipo != 0x31:
                saida.append((bytes(corpo[7:]), nivel, relogio))
            i = j
        del self._buf[:i]
        if len(self._buf) > 1 << 16:  # fluxo que não é Beast
            self._buf.clear()
        return saida


def _log10(x: float) -> float:
    import math

    return math.log10(max(x, 1e-12))


def ler_avr(linha: str) -> bytes | None:
    linha = linha.strip()
    if not linha.endswith(";") or linha[0] not in "*@":
        return None
    hexa = linha[1:-1]
    if linha[0] == "@":
        hexa = hexa[12:]
    if len(hexa) not in (14, 28):
        return None
    try:
        return bytes.fromhex(hexa)
    except ValueError:
        return None


def ler_sbs(linha: str) -> dict | None:
    """Campos úteis de uma linha SBS ``MSG``; None se não for uma."""
    partes = linha.strip().split(",")
    if len(partes) < 22 or partes[0] != "MSG":
        return None
    try:
        icao = int(partes[4], 16)
    except ValueError:
        return None

    def num(i: int) -> float | None:
        try:
            return float(partes[i]) if partes[i] else None
        except ValueError:
            return None

    d: dict = {"icao": icao, "tipo": partes[1]}
    if partes[10].strip():
        d["indicativo"] = partes[10].strip()
    for chave, i in (
        ("altitude_ft", 11),
        ("velocidade_kt", 12),
        ("rumo", 13),
        ("lat", 14),
        ("lon", 15),
        ("razao_subida_fpm", 16),
    ):
        v = num(i)
        if v is not None:
            d[chave] = int(v) if chave in ("altitude_ft", "razao_subida_fpm") else v
    if partes[17].strip():
        d["squawk"] = partes[17].strip()
    if partes[21] in ("-1", "1"):
        d["no_solo"] = True
    elif partes[21] == "0":
        d["no_solo"] = False
    return d


class ClienteRede:
    """Conecta a outro receptor e entrega mensagens (Beast/AVR) ou registros SBS."""

    def __init__(
        self,
        host: str,
        porta: int,
        formato: str,
        ao_mensagem: Callable[[bytes, float | None], None],
        ao_sbs: Callable[[dict], None],
        ao_estado: Callable[[bool, str | None], None],
    ) -> None:
        self.host, self.porta, self.formato = host, porta, formato
        self._ao_mensagem = ao_mensagem
        self._ao_sbs = ao_sbs
        self._ao_estado = ao_estado
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None
        self._sock: socket.socket | None = None
        self.conectado = False
        self.bytes_recebidos = 0

    def iniciar(self) -> None:
        self._parar.clear()
        self._thread = threading.Thread(target=self._executar, name="avioes-rede", daemon=True)
        self._thread.start()

    def parar(self) -> None:
        self._parar.set()
        sock = self._sock
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None

    def _executar(self) -> None:
        espera = 2.0
        while not self._parar.is_set():
            try:
                sock = socket.create_connection((self.host, self.porta), timeout=5.0)
            except OSError as e:
                self.conectado = False
                self._ao_estado(False, e.strerror or str(e))
                if self._parar.wait(espera):
                    return
                espera = min(espera * 2, 30.0)
                continue
            espera = 2.0
            self._sock = sock
            self.conectado = True
            self._ao_estado(True, None)
            try:
                self._ler(sock)
            except OSError as e:
                if not self._parar.is_set():
                    self._ao_estado(False, e.strerror or str(e))
            finally:
                self.conectado = False
                self._sock = None
                sock.close()
            if not self._parar.is_set():
                self._ao_estado(False, "conexão encerrada pelo outro lado")
                self._parar.wait(espera)

    def _ler(self, sock: socket.socket) -> None:
        sock.settimeout(1.0)
        beast = LeitorBeast()
        texto = b""
        while not self._parar.is_set():
            try:
                dados = sock.recv(65536)
            except TimeoutError:
                continue
            if not dados:
                return
            self.bytes_recebidos += len(dados)
            if self.formato == "beast":
                for mensagem, nivel, _ in beast.alimentar(dados):
                    self._ao_mensagem(mensagem, nivel)
                continue
            texto += dados
            *linhas, resto = texto.split(b"\n")
            texto = resto[-4096:]
            for bruta in linhas:
                linha = bruta.decode("ascii", errors="ignore")
                if self.formato == "avr":
                    avr = ler_avr(linha)
                    if avr is not None:
                        self._ao_mensagem(avr, None)
                else:
                    registro = ler_sbs(linha)
                    if registro is not None:
                        self._ao_sbs(registro)


# ==================================================================== escrita
def quadro_beast(mensagem: bytes, relogio_12mhz: int, nivel_db: float | None) -> bytes:
    tipo = {7: 0x32, 14: 0x33}[len(mensagem)]
    nivel = 0 if nivel_db is None else max(1, min(255, int(round(255 * 10 ** (nivel_db / 20)))))
    corpo = (relogio_12mhz & 0xFFFFFFFFFFFF).to_bytes(6, "big") + bytes([nivel]) + mensagem
    return bytes([ESC, tipo]) + corpo.replace(bytes([ESC]), bytes([ESC, ESC]))


def linha_avr(mensagem: bytes) -> bytes:
    return b"*" + mensagem.hex().upper().encode() + b";\n"


def linha_sbs(msg: Mensagem, aviao: object) -> bytes | None:
    """Linha BaseStation para a mensagem (formato do dump1090)."""
    c = msg.campos
    tipo: int | None = None
    if msg.df in (17, 18):
        tc = msg.tc or 0
        if 1 <= tc <= 4:
            tipo = 1
        elif 5 <= tc <= 8:
            tipo = 2
        elif 9 <= tc <= 18 or 20 <= tc <= 22:
            tipo = 3
        elif tc == 19:
            tipo = 4
    elif msg.df in (4, 20):
        tipo = 5
    elif msg.df in (5, 21):
        tipo = 6
    elif msg.df == 11:
        tipo = 8
    if tipo is None:
        return None
    agora = datetime.now()
    data = agora.strftime("%Y/%m/%d")
    hora = agora.strftime("%H:%M:%S.") + f"{agora.microsecond // 1000:03d}"
    campos = [""] * 22
    campos[0:10] = ["MSG", str(tipo), "1", "1", msg.icao_hex, "1", data, hora, data, hora]
    if tipo == 1:
        campos[10] = c.get("indicativo", "")
    if tipo in (2, 3, 5, 7) and c.get("altitude_ft") is not None:
        campos[11] = str(c["altitude_ft"])
    if tipo in (2, 4):
        if c.get("velocidade_kt") is not None:
            campos[12] = f"{c['velocidade_kt']:.0f}"
        if c.get("rumo") is not None:
            campos[13] = f"{c['rumo']:.0f}"
    if tipo in (2, 3):
        lat = getattr(aviao, "lat", None)
        lon = getattr(aviao, "lon", None)
        instante = getattr(aviao, "instante_posicao", None)
        if lat is None or lon is None or instante != msg.instante:
            return None  # posição ainda não resolvida (falta o par CPR)
        campos[14], campos[15] = f"{lat:.5f}", f"{lon:.5f}"
    if tipo == 4 and c.get("razao_subida_fpm") is not None:
        campos[16] = str(c["razao_subida_fpm"])
    if tipo == 6 and c.get("squawk"):
        campos[17] = c["squawk"]
    if tipo in (5, 6):
        campos[18] = campos[19] = campos[20] = "0"
    if c.get("no_solo") is not None:
        campos[21] = "-1" if c["no_solo"] else "0"
    return (",".join(campos) + "\r\n").encode("ascii", errors="replace")


class ServidorSaida:
    """Servidor TCP que repassa bytes a todos os clientes conectados."""

    def __init__(self, nome: str, porta: int, endereco: str = "127.0.0.1") -> None:
        self.nome = nome
        self.porta = porta
        self.endereco = endereco
        self._sock: socket.socket | None = None
        self._clientes: list[socket.socket] = []
        self._fila: deque[bytes] = deque(maxlen=20_000)
        self._cond = threading.Condition()
        self._parar = threading.Event()
        self._threads: list[threading.Thread] = []

    def iniciar(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((self.endereco, self.porta))
        except OSError:
            sock.close()
            raise
        sock.listen(8)
        sock.settimeout(0.5)
        self._sock = sock
        self._parar.clear()
        self._threads = [
            threading.Thread(target=self._aceitar, name=f"saida-{self.nome}", daemon=True),
            threading.Thread(target=self._enviar, name=f"envio-{self.nome}", daemon=True),
        ]
        for t in self._threads:
            t.start()

    def parar(self) -> None:
        self._parar.set()
        with self._cond:
            self._cond.notify_all()
        if self._sock is not None:
            self._sock.close()
            self._sock = None
        for t in self._threads:
            t.join(timeout=2.0)
        for c in self._clientes:
            c.close()
        self._clientes.clear()

    @property
    def clientes(self) -> int:
        return len(self._clientes)

    def publicar(self, dados: bytes) -> None:
        if not self._clientes:
            return
        with self._cond:
            self._fila.append(dados)
            self._cond.notify()

    def _aceitar(self) -> None:
        while not self._parar.is_set():
            sock = self._sock
            if sock is None:
                return
            try:
                cliente, endereco = sock.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            cliente.settimeout(2.0)
            log.info("Saída %s: cliente %s conectado", self.nome, endereco)
            self._clientes.append(cliente)

    def _enviar(self) -> None:
        while not self._parar.is_set():
            with self._cond:
                while not self._fila and not self._parar.is_set():
                    self._cond.wait(0.5)
                lote = b"".join(self._fila)
                self._fila.clear()
            if not lote:
                continue
            for cliente in list(self._clientes):
                try:
                    cliente.sendall(lote)
                except OSError:
                    self._clientes.remove(cliente)
                    cliente.close()
