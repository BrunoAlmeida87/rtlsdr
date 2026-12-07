"""Decodificador de RDS (subportadora de 57 kHz do FM, 1187,5 bit/s).

Etapas: mistura 57 kHz → banda base, reamostra para 19 kHz (16 amostras por
bit), recupera a fase da portadora (elevando ao quadrado o sinal BPSK), filtro
casado para o pulso bifásico, escolha da fase de amostragem pela energia,
decodificação diferencial, sincronismo de blocos pela síndrome e
decodificação dos grupos 0A/0B (PS), 2A/2B (RadioText) e 4A (relógio).
"""

from __future__ import annotations

import datetime as dt

import numpy as np
import scipy.signal as ss

from ..filtros import FiltroFIR, Misturador, Reamostrador
from .rds_tabelas import POSICAO, PTY_NOMES, SINDROME, caractere, mjd_para_data, sindrome

TAXA_RDS = 19_000.0
AMOSTRAS_POR_BIT = 16

_SINDROME_PARA_TIPO = {v: k for k, v in SINDROME.items()}


class DecodificadorRDS:
    def __init__(self, taxa_mpx: float) -> None:
        self._mist = Misturador(taxa_mpx, 57_000.0)
        self._ream = Reamostrador(
            taxa_mpx, TAXA_RDS, corte_hz=2_400.0, transicao_hz=1_600.0, atenuacao_db=50.0
        )
        alfa = 1.0 - float(np.exp(-1.0 / (TAXA_RDS * 0.004)))
        self._b = np.array([alfa], dtype=np.float64)
        self._a = np.array([1.0, -(1.0 - alfa)], dtype=np.float64)
        self._zi = np.zeros(1, dtype=np.complex128)
        self._angulo_ant = 0.0
        modelo = np.concatenate((np.ones(8), -np.ones(8))).astype(np.float32)
        self._casado = FiltroFIR(modelo[::-1].copy())
        self._energia = np.zeros(AMOSTRAS_POR_BIT, dtype=np.float64)
        self._global = 0  # índice global da primeira amostra do próximo bloco
        self._ultimo = -(10**9)
        self._bit_ant = 0
        # Sincronismo de blocos
        self._reg = 0
        self._bits_total = 0
        self._pre: tuple[int, int] | None = None
        self.sincronizado = False
        self._contador = 0
        self._esperado = 0
        self._grupo: list[int | None] = [None] * 4
        self._janela_blocos = 0
        self._janela_ruins = 0
        self.blocos_bons = 0
        self.blocos_ruins = 0
        self.reiniciar_dados()

    # ------------------------------------------------------------------ dados
    def reiniciar_dados(self) -> None:
        self.pi: int | None = None
        self.pty: int | None = None
        self.tp = False
        self.ta = False
        self.ps = ""
        self.rt = ""
        self.ct: str | None = None
        self._ps_buf = [" "] * 8
        self._ps_mascara = 0
        self._rt_buf = [" "] * 64
        self._rt_ab: int | None = None
        self.grupos = 0

    def estado(self) -> dict:
        total = self.blocos_bons + self.blocos_ruins
        return {
            "sincronizado": self.sincronizado,
            "pi": f"{self.pi:04X}" if self.pi is not None else None,
            "ps": self.ps,
            "rt": self.rt,
            "pty": self.pty,
            "pty_nome": PTY_NOMES[self.pty] if self.pty is not None else None,
            "tp": self.tp,
            "ta": self.ta,
            "ct": self.ct,
            "qualidade": round(100.0 * self.blocos_bons / total) if total else 0,
        }

    # ------------------------------------------------------------------ sinal
    def processar(self, mpx: np.ndarray) -> None:
        bb = self._mist.processar(mpx.astype(np.complex64))
        s = self._ream.processar(bb)
        if len(s) == 0:
            return
        # Fase da portadora: BPSK ao quadrado elimina os dados.
        quadrado = s.astype(np.complex128) ** 2
        suave, self._zi = ss.lfilter(self._b, self._a, quadrado, zi=self._zi)
        angulo = np.unwrap(np.concatenate(([self._angulo_ant], np.angle(suave))))[1:]
        self._angulo_ant = float(angulo[-1] % (4.0 * np.pi))
        r = (s * np.exp(-0.5j * angulo)).real.astype(np.float32)
        y = self._casado.processar(r)
        self._decidir_bits(y)

    def _decidir_bits(self, y: np.ndarray) -> None:
        g0 = self._global
        n = len(y)
        mag = np.abs(y).astype(np.float64)
        fases = (g0 + np.arange(n)) % AMOSTRAS_POR_BIT
        energia_bloco = np.bincount(fases, weights=mag, minlength=AMOSTRAS_POR_BIT)
        self._energia = 0.85 * self._energia + 0.15 * energia_bloco
        melhor = int(np.argmax(self._energia))
        # Próxima decisão: na fase "melhor", pelo menos 9 amostras após a anterior.
        proximo = max(self._ultimo + 9, g0)
        proximo += (melhor - proximo) % AMOSTRAS_POR_BIT
        while proximo < g0 + n:
            bruto = 1 if y[proximo - g0] > 0 else 0
            bit = bruto ^ self._bit_ant  # decodificação diferencial
            self._bit_ant = bruto
            self._processar_bit(bit)
            self._ultimo = proximo
            proximo += AMOSTRAS_POR_BIT
        self._global = g0 + n

    # ------------------------------------------------------------------ blocos
    def _processar_bit(self, bit: int) -> None:
        self._reg = ((self._reg << 1) | bit) & 0x3FFFFFF
        self._bits_total += 1
        if not self.sincronizado:
            tipo = _SINDROME_PARA_TIPO.get(_sindrome26(self._reg))
            if tipo is None:
                return
            pos = POSICAO[tipo]
            if self._pre is not None:
                dist_bits = self._bits_total - self._pre[0]
                dist_blocos = (pos - self._pre[1]) % 4
                if (
                    dist_bits % 26 == 0
                    and dist_bits <= 26 * 6
                    and (dist_bits // 26) % 4 == dist_blocos
                ):
                    self.sincronizado = True
                    self._grupo = [None] * 4
                    self._grupo[pos] = self._reg >> 10
                    self._esperado = (pos + 1) % 4
                    self._contador = 0
                    self._janela_blocos = 0
                    self._janela_ruins = 0
                    if pos == 3:
                        self._grupo = [None] * 4
                    return
            self._pre = (self._bits_total, pos)
            return

        self._contador += 1
        if self._contador < 26:
            return
        self._contador = 0
        esperado = self._esperado
        tipo = _SINDROME_PARA_TIPO.get(_sindrome26(self._reg))
        valido = tipo is not None and POSICAO[tipo] == esperado
        if valido:
            self._grupo[esperado] = self._reg >> 10
            self.blocos_bons += 1
        else:
            self._grupo[esperado] = None
            self.blocos_ruins += 1
            self._janela_ruins += 1
        self._janela_blocos += 1
        if esperado == 3:
            self._decodificar_grupo(self._grupo)
            self._grupo = [None] * 4
        self._esperado = (esperado + 1) % 4
        if self._janela_blocos >= 50:
            if self._janela_ruins > 35:
                self.sincronizado = False
                self._pre = None
            self._janela_blocos = 0
            self._janela_ruins = 0

    def _decodificar_grupo(self, g: list[int | None]) -> None:
        a, b, c, d = g
        if a is not None:
            self.pi = a
        if b is None:
            return
        self.grupos += 1
        tipo = (b >> 12) & 0xF
        versao_b = (b >> 11) & 1
        self.tp = bool((b >> 10) & 1)
        self.pty = (b >> 5) & 0x1F
        if tipo == 0:
            self.ta = bool((b >> 4) & 1)
            if d is not None:
                endereco = b & 0x3
                self._ps_buf[2 * endereco] = caractere(d >> 8)
                self._ps_buf[2 * endereco + 1] = caractere(d & 0xFF)
                self._ps_mascara |= 1 << endereco
                if self._ps_mascara == 0xF:
                    self.ps = "".join(self._ps_buf)
                    self._ps_mascara = 0
        elif tipo == 2:
            ab = (b >> 4) & 1
            if self._rt_ab is not None and ab != self._rt_ab:
                self._rt_buf = [" "] * 64
            self._rt_ab = ab
            endereco = b & 0xF
            if versao_b == 0:
                if c is None or d is None:
                    return
                codigos = [c >> 8, c & 0xFF, d >> 8, d & 0xFF]
                inicio = 4 * endereco
            else:
                if d is None:
                    return
                codigos = [d >> 8, d & 0xFF]
                inicio = 2 * endereco
            for i, cod in enumerate(codigos):
                if cod == 0x0D:  # fim do texto
                    for j in range(inicio + i, 64):
                        self._rt_buf[j] = " "
                    break
                self._rt_buf[inicio + i] = caractere(cod)
            self.rt = "".join(self._rt_buf).rstrip()
        elif tipo == 4 and versao_b == 0 and c is not None and d is not None:
            mjd = ((b & 0x3) << 15) | (c >> 1)
            hora = ((c & 1) << 4) | (d >> 12)
            minuto = (d >> 6) & 0x3F
            sinal = -1 if (d >> 5) & 1 else 1
            meias_horas = d & 0x1F
            try:
                ano, mes, dia = mjd_para_data(mjd)
                utc = dt.datetime(ano, mes, dia, hora, minuto, tzinfo=dt.UTC)
                local = utc + dt.timedelta(minutes=30 * meias_horas * sinal)
                fuso = dt.timezone(dt.timedelta(minutes=30 * meias_horas * sinal))
                self.ct = local.replace(tzinfo=fuso).isoformat(timespec="minutes")
            except ValueError:
                pass


def _sindrome26(reg: int) -> int:
    return sindrome(reg, 26)
