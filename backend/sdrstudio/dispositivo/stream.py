"""Distribuição dos blocos IQ de um dispositivo para vários consumidores.

Cada consumidor recebe uma :class:`Assinatura` com fila própria. Se um
consumidor atrasar, os blocos mais antigos da fila dele são descartados (e
contados), sem atrasar os outros.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class BlocoIQ:
    dados: np.ndarray  # uint8 intercalado (I, Q, I, Q, ...)
    seq: int
    frequencia_hz: int
    taxa: int
    instante: float

    @property
    def amostras(self) -> int:
        return len(self.dados) // 2


class Assinatura:
    def __init__(self, nome: str, capacidade: int = 32) -> None:
        self.nome = nome
        self._fila: deque[BlocoIQ] = deque()
        self._capacidade = max(1, capacidade)
        self._cond = threading.Condition()
        self._encerrada = False
        self.perdidos = 0
        self.recebidos = 0
        self.motivo_encerramento: str | None = None

    def _entregar(self, bloco: BlocoIQ) -> None:
        with self._cond:
            if self._encerrada:
                return
            if len(self._fila) >= self._capacidade:
                self._fila.popleft()
                self.perdidos += 1
            self._fila.append(bloco)
            self.recebidos += 1
            self._cond.notify()

    def obter(self, timeout: float | None = None) -> BlocoIQ | None:
        """Próximo bloco, ou ``None`` se o tempo acabar ou a assinatura for encerrada."""
        limite = None if timeout is None else time.monotonic() + timeout
        with self._cond:
            while not self._fila and not self._encerrada:
                restante = None if limite is None else limite - time.monotonic()
                if restante is not None and restante <= 0:
                    return None
                self._cond.wait(restante)
            if self._fila:
                return self._fila.popleft()
            return None

    def limpar(self) -> None:
        """Descarta os blocos ainda não lidos (ex.: a sintonia acabou de mudar)."""
        with self._cond:
            self._fila.clear()

    def encerrar(self, motivo: str | None = None) -> None:
        with self._cond:
            self._encerrada = True
            self.motivo_encerramento = motivo
            self._fila.clear()
            self._cond.notify_all()

    @property
    def encerrada(self) -> bool:
        return self._encerrada

    @property
    def pendentes(self) -> int:
        with self._cond:
            return len(self._fila)


class Distribuidor:
    def __init__(self) -> None:
        self._assinaturas: list[Assinatura] = []
        self._trava = threading.Lock()
        self.seq = 0

    def assinar(self, nome: str, capacidade: int = 32) -> Assinatura:
        a = Assinatura(nome, capacidade)
        with self._trava:
            self._assinaturas.append(a)
        return a

    def remover(self, assinatura: Assinatura, motivo: str | None = None) -> None:
        assinatura.encerrar(motivo)
        with self._trava:
            if assinatura in self._assinaturas:
                self._assinaturas.remove(assinatura)

    def publicar(self, dados: np.ndarray, frequencia_hz: int, taxa: int) -> None:
        with self._trava:
            self.seq += 1
            bloco = BlocoIQ(dados, self.seq, frequencia_hz, taxa, time.monotonic())
            alvos = list(self._assinaturas)
        for a in alvos:
            a._entregar(bloco)

    def encerrar_todas(self, motivo: str | None = None) -> None:
        with self._trava:
            alvos = list(self._assinaturas)
            self._assinaturas.clear()
        for a in alvos:
            a.encerrar(motivo)

    @property
    def quantidade(self) -> int:
        with self._trava:
            return len(self._assinaturas)
