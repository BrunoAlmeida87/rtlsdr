"""Servidor rtl_tcp interno: entrega o IQ do dongle a um decodificador externo.

Implementa o lado servidor do protocolo do ``rtl_tcp`` (osmocom):

- ao conectar, o servidor manda 12 bytes: ``"RTL0"``, tipo do tuner e número de
  ganhos (inteiros de 32 bits big-endian);
- depois, só manda amostras: bytes I,Q sem sinal, intercalados;
- o cliente manda comandos de 5 bytes: 1 byte de comando + parâmetro de 32 bits
  big-endian.

O dongle continua sendo do SDR Studio. Atendemos só frequência e taxa de
amostragem (o decodificador precisa delas); ganho, PPM, AGC e bias-tee vêm da
configuração do dongle em Configurações e os pedidos do cliente são ignorados
(o bias-tee, em especial, só liga com a confirmação do usuário).

Escuta apenas em 127.0.0.1, numa porta livre escolhida pelo sistema, e atende
um cliente por vez.
"""

from __future__ import annotations

import logging
import socket
import struct
import threading
from collections.abc import Callable

from ..config import FREQ_MAX_HZ, FREQ_MIN_HZ
from ..dispositivo.driver import NOMES_TUNER
from ..dispositivo.gerenciador import Concessao
from ..dispositivo.stream import Assinatura
from ..erros import ErroSDR

log = logging.getLogger(__name__)

CMD_FREQUENCIA = 0x01
CMD_TAXA = 0x02
NOMES_COMANDOS = {
    0x03: "modo de ganho",
    0x04: "ganho",
    0x05: "correção PPM",
    0x06: "ganho de FI",
    0x07: "modo de teste",
    0x08: "AGC do RTL2832U",
    0x09: "amostragem direta",
    0x0A: "offset tuning",
    0x0B: "cristal do RTL",
    0x0C: "cristal do tuner",
    0x0D: "ganho por índice",
    0x0E: "bias-tee",
}
TAXAS_ACEITAS = ((225_001, 300_000), (900_001, 3_200_000))


def numero_tuner(nome: str | None) -> int:
    if not nome:
        return 0
    for numero, conhecido in NOMES_TUNER.items():
        if numero and nome.upper().startswith(conhecido.upper()):
            return numero
    return 0


class ServidorRtlTcp:
    def __init__(
        self,
        concessao: Concessao,
        nome: str,
        anotar: Callable[[str], None] | None = None,
        capacidade: int = 64,
    ) -> None:
        self.concessao = concessao
        self.nome = nome
        self._anotar = anotar or (lambda texto: log.info("[rtl_tcp %s] %s", nome, texto))
        self._capacidade = capacidade
        self._servidor: socket.socket | None = None
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None
        self._cliente: socket.socket | None = None
        self._assinatura: Assinatura | None = None
        self._trava = threading.Lock()
        self._ignorados: set[int] = set()
        self.porta = 0
        self.conectado = False
        self.conexoes = 0
        self.bytes_enviados = 0

    # ================================================================ ciclo de vida
    def iniciar(self) -> int:
        servidor = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows: ninguém mais usa a porta
            servidor.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        servidor.bind(("127.0.0.1", 0))
        servidor.listen(2)
        servidor.settimeout(0.5)
        self._servidor = servidor
        self.porta = int(servidor.getsockname()[1])
        self._parar.clear()
        self._thread = threading.Thread(
            target=self._aceitar, name=f"rtl_tcp-{self.nome}", daemon=True
        )
        self._thread.start()
        return self.porta

    def parar(self) -> None:
        self._parar.set()
        self._fechar_cliente()
        servidor, self._servidor = self._servidor, None
        if servidor is not None:
            try:
                servidor.close()
            except OSError:
                pass
        thread, self._thread = self._thread, None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=3.0)

    def situacao(self) -> dict:
        assinatura = self._assinatura
        return {
            "porta": self.porta,
            "conectado": self.conectado,
            "conexoes": self.conexoes,
            "bytes_enviados": self.bytes_enviados,
            "blocos_perdidos": assinatura.perdidos if assinatura else 0,
        }

    # ================================================================ conexões
    def _aceitar(self) -> None:
        while not self._parar.is_set():
            servidor = self._servidor
            if servidor is None:
                return
            try:
                cliente, endereco = servidor.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            if endereco[0] != "127.0.0.1" or self.conectado:
                motivo = "já há um cliente" if self.conectado else "conexão externa"
                log.info("rtl_tcp %s: recusando %s (%s)", self.nome, endereco, motivo)
                cliente.close()
                continue
            self._atender(cliente)

    def _atender(self, cliente: socket.socket) -> None:
        try:
            cliente.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1 << 20)
            cliente.settimeout(10.0)
            descricao = self.concessao.descricao_dispositivo()
            cabecalho = b"RTL0" + struct.pack(
                ">II",
                numero_tuner(descricao.get("tuner")),
                len(descricao.get("ganhos_db") or []),
            )
            cliente.sendall(cabecalho)
            assinatura = self.concessao.assinar(f"rtl_tcp-{self.nome}", self._capacidade)
        except (OSError, ErroSDR) as e:
            self._anotar(f"Não foi possível atender o decodificador: {e}")
            cliente.close()
            return
        with self._trava:
            self._cliente = cliente
            self._assinatura = assinatura
            self.conectado = True
            self.conexoes += 1
        self._anotar("Decodificador conectado ao servidor rtl_tcp interno.")
        leitor = threading.Thread(
            target=self._ler_comandos, args=(cliente,), name=f"rtl_tcp-cmd-{self.nome}", daemon=True
        )
        leitor.start()
        try:
            while not self._parar.is_set() and self.conectado:
                bloco = assinatura.obter(timeout=0.5)
                if bloco is None:
                    if assinatura.encerrada:
                        break
                    continue
                cliente.sendall(memoryview(bloco.dados))
                self.bytes_enviados += len(bloco.dados)
        except OSError:
            pass
        finally:
            self._fechar_cliente()
            leitor.join(timeout=2.0)
            if not self._parar.is_set():
                self._anotar("Decodificador desconectado do servidor rtl_tcp interno.")

    def _fechar_cliente(self) -> None:
        with self._trava:
            cliente, self._cliente = self._cliente, None
            assinatura = self._assinatura
            self.conectado = False
        if assinatura is not None:
            self.concessao.cancelar_assinatura(assinatura)
        if cliente is not None:
            try:
                cliente.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            cliente.close()

    # ================================================================ comandos
    def _ler_comandos(self, cliente: socket.socket) -> None:
        buffer = b""
        while not self._parar.is_set() and self.conectado:
            try:
                dados = cliente.recv(64)
            except TimeoutError:
                continue
            except OSError:
                break
            if not dados:
                break
            buffer += dados
            while len(buffer) >= 5:
                comando, parametro = struct.unpack(">BI", buffer[:5])
                buffer = buffer[5:]
                self.tratar_comando(comando, parametro)
        with self._trava:
            self.conectado = False

    def tratar_comando(self, comando: int, parametro: int) -> None:
        try:
            if comando == CMD_FREQUENCIA:
                if not FREQ_MIN_HZ <= parametro <= FREQ_MAX_HZ:
                    self._anotar(f"Frequência pedida fora da faixa do dongle: {parametro} Hz.")
                    return
                self.concessao.aplicar(frequencia_hz=int(parametro))
                self._descartar_antigos()
            elif comando == CMD_TAXA:
                if not any(a <= parametro <= b for a, b in TAXAS_ACEITAS):
                    self._anotar(f"Taxa de amostragem pedida não suportada: {parametro}.")
                    return
                self.concessao.aplicar(taxa_amostragem=int(parametro))
                self._descartar_antigos()
            elif comando not in self._ignorados:
                self._ignorados.add(comando)
                nome = NOMES_COMANDOS.get(comando, f"comando {comando}")
                log.info(
                    "rtl_tcp %s: pedido de %s ignorado (vem de Configurações)", self.nome, nome
                )
        except ErroSDR as e:
            self._anotar(f"Comando {comando} recusado: {e.mensagem}")

    def _descartar_antigos(self) -> None:
        """Blocos na fila ainda são da sintonia anterior: não os entrega."""
        assinatura = self._assinatura
        if assinatura is not None:
            assinatura.limpar()
