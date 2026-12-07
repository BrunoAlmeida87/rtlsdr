"""Filtros com estado (processam blocos sem estalos entre um bloco e outro).

Todos os objetos aqui guardam o "histórico" necessário para que processar um
sinal em pedaços dê exatamente o mesmo resultado que processá-lo inteiro.
"""

from __future__ import annotations

from fractions import Fraction

import numpy as np
import scipy.signal as ss
from numpy.lib.stride_tricks import sliding_window_view

MAX_TAPS = 8191


def projetar_passa_baixa(
    taxa: float,
    corte_hz: float,
    transicao_hz: float,
    atenuacao_db: float = 60.0,
    ganho: float = 1.0,
    max_taps: int = MAX_TAPS,
) -> np.ndarray:
    """FIR passa-baixa (janela de Kaiser), número ímpar de coeficientes."""
    nyq = taxa / 2.0
    corte_hz = min(max(corte_hz, 1.0), nyq * 0.999)
    largura = min(max(transicao_hz, 1.0) / nyq, 0.999)
    numtaps, beta = ss.kaiserord(atenuacao_db, largura)
    numtaps = min(max(numtaps, 5), max_taps)
    numtaps |= 1
    h = ss.firwin(numtaps, corte_hz, window=("kaiser", beta), fs=taxa)
    return (h * ganho).astype(np.float32)


def projetar_passa_faixa_complexo(
    taxa: float,
    centro_hz: float,
    largura_hz: float,
    transicao_hz: float,
    atenuacao_db: float = 60.0,
) -> np.ndarray:
    """FIR complexo que deixa passar só ``centro ± largura/2`` (frequências positivas OU negativas)."""
    h = projetar_passa_baixa(taxa, largura_hz / 2.0, transicao_hz, atenuacao_db).astype(np.float64)
    n = np.arange(len(h)) - (len(h) - 1) / 2.0
    return (h * np.exp(2j * np.pi * centro_hz * n / taxa)).astype(np.complex64)


class FiltroFIR:
    """FIR com estado; aceita entrada real ou complexa e coeficientes reais ou complexos."""

    def __init__(self, coeficientes: np.ndarray) -> None:
        self.h = np.asarray(coeficientes)
        self._hist: np.ndarray | None = None

    @property
    def atraso(self) -> float:
        return (len(self.h) - 1) / 2.0

    def reiniciar(self) -> None:
        self._hist = None

    def processar(self, x: np.ndarray) -> np.ndarray:
        n_hist = len(self.h) - 1
        tipo_saida = np.result_type(x.dtype, self.h.dtype, np.float32)
        if tipo_saida == np.float64:
            tipo_saida = np.dtype(np.float32)
        elif tipo_saida == np.complex128:
            tipo_saida = np.dtype(np.complex64)
        if n_hist == 0:
            return (x * self.h[0]).astype(tipo_saida, copy=False)
        if self._hist is None or self._hist.dtype != x.dtype:
            self._hist = np.zeros(n_hist, dtype=x.dtype)
        buf = np.concatenate((self._hist, x))
        if len(self.h) <= 48:
            y = np.convolve(buf, self.h, mode="valid")
        else:
            y = ss.oaconvolve(buf, self.h, mode="valid")
        self._hist = buf[-n_hist:]
        return y.astype(tipo_saida, copy=False)


class LinhaAtraso:
    """Atraso inteiro com estado (para alinhar sinais que passaram por filtros diferentes)."""

    def __init__(self, amostras: int) -> None:
        self.amostras = int(amostras)
        self._hist: np.ndarray | None = None

    def processar(self, x: np.ndarray) -> np.ndarray:
        if self.amostras == 0:
            return x
        if self._hist is None or self._hist.dtype != x.dtype:
            self._hist = np.zeros(self.amostras, dtype=x.dtype)
        buf = np.concatenate((self._hist, x))
        self._hist = buf[len(x) :]
        return buf[: len(x)]


class Decimador:
    """Filtro FIR + redução da taxa por um fator inteiro (forma polifásica)."""

    def __init__(self, coeficientes: np.ndarray, fator: int) -> None:
        self.h = np.asarray(coeficientes, dtype=np.float32)
        self.h_inv = self.h[::-1].copy()
        self.fator = int(fator)
        self._hist: np.ndarray | None = None
        self._fase = 0  # amostras a pular no próximo bloco antes da próxima saída

    def processar(self, x: np.ndarray) -> np.ndarray:
        n_taps = len(self.h)
        complexo = np.iscomplexobj(x)
        tipo = np.complex64 if complexo else np.float32
        x = x.astype(tipo, copy=False)
        if self._hist is None or self._hist.dtype != x.dtype:
            self._hist = np.zeros(n_taps - 1, dtype=tipo)
        buf = np.concatenate((self._hist, x))
        n = len(x)
        if n <= self._fase:
            saida = np.zeros(0, dtype=tipo)
            self._fase -= n
        else:
            janelas_inicio = self._fase
            quantidade = (n - self._fase + self.fator - 1) // self.fator
            if complexo:
                re = sliding_window_view(buf.real, n_taps)[janelas_inicio :: self.fator][
                    :quantidade
                ]
                im = sliding_window_view(buf.imag, n_taps)[janelas_inicio :: self.fator][
                    :quantidade
                ]
                saida = ((re @ self.h_inv) + 1j * (im @ self.h_inv)).astype(np.complex64)
            else:
                janelas = sliding_window_view(buf, n_taps)[janelas_inicio :: self.fator][
                    :quantidade
                ]
                saida = (janelas @ self.h_inv).astype(np.float32)
            self._fase = self._fase + quantidade * self.fator - n
        self._hist = buf[len(buf) - (n_taps - 1) :] if n_taps > 1 else buf[:0]
        return saida


class Reamostrador:
    """Troca de taxa por fração racional (up/down), polifásico e com estado.

    Se ``up == 1`` vira um :class:`Decimador` (mais rápido).
    """

    def __init__(
        self,
        taxa_entrada: float,
        taxa_saida: float,
        corte_hz: float | None = None,
        transicao_hz: float | None = None,
        atenuacao_db: float = 60.0,
        max_denominador: int = 4000,
    ) -> None:
        frac = Fraction(int(round(taxa_saida)), int(round(taxa_entrada))).limit_denominator(
            max_denominador
        )
        self.up = frac.numerator
        self.down = frac.denominator
        self.taxa_entrada = float(taxa_entrada)
        self.taxa_saida = float(taxa_entrada) * self.up / self.down
        menor = min(self.taxa_entrada, self.taxa_saida)
        corte = corte_hz if corte_hz is not None else menor * 0.45
        transicao = transicao_hz if transicao_hz is not None else menor * 0.1
        taxa_proto = self.taxa_entrada * self.up
        h = projetar_passa_baixa(
            taxa_proto, corte, transicao, atenuacao_db, ganho=float(self.up), max_taps=200_000
        )
        self._dec: Decimador | None = None
        if self.up == 1:
            self._dec = Decimador(h, self.down)
            return
        k = -(-len(h) // self.up)  # taps por fase (arredonda para cima)
        h_pad = np.zeros(k * self.up, dtype=np.float32)
        h_pad[: len(h)] = h
        fases = h_pad.reshape(k, self.up).T  # fases[p][j] = h[p + j*up]
        self._coef = fases[:, ::-1].copy()  # ordem da janela (mais antiga → mais nova)
        self._k = k
        self._hist: np.ndarray | None = None
        self._t = (k - 1) * self.up  # instante (na taxa "up") da próxima saída, relativo a buf[0]

    def processar(self, x: np.ndarray) -> np.ndarray:
        if self._dec is not None:
            return self._dec.processar(x)
        complexo = np.iscomplexobj(x)
        tipo = np.complex64 if complexo else np.float32
        x = x.astype(tipo, copy=False)
        k = self._k
        if self._hist is None or self._hist.dtype != x.dtype:
            self._hist = np.zeros(k - 1, dtype=tipo)
        buf = np.concatenate((self._hist, x))
        tamanho = len(buf)
        limite = tamanho * self.up - 1
        if self._t > limite:
            quantidade = 0
        else:
            quantidade = (limite - self._t) // self.down + 1
        if quantidade > 0:
            ts = self._t + self.down * np.arange(quantidade, dtype=np.int64)
            ns = ts // self.up
            ps = ts % self.up
            idx = ns[:, None] - np.arange(k - 1, -1, -1, dtype=np.int64)[None, :]
            janelas = buf[idx]
            saida = np.einsum("ij,ij->i", janelas, self._coef[ps]).astype(tipo)
        else:
            saida = np.zeros(0, dtype=tipo)
        self._t += quantidade * self.down
        avancar = tamanho - (k - 1)
        self._t -= avancar * self.up
        self._hist = buf[avancar:]
        return saida


class Interpolador:
    """Aumenta a taxa por um fator inteiro (polifásico, com estado). Usado pelo simulador."""

    def __init__(self, fator: int, taps_por_fase: int = 8, corte_rel: float = 0.42) -> None:
        self.fator = int(fator)
        if self.fator == 1:
            return
        n = taps_por_fase * self.fator
        h = ss.firwin(n, corte_rel / self.fator * 2, window=("kaiser", 7.0)) * self.fator
        # Matriz (taps × fases): coluna p = coeficientes da fase p, na ordem da janela.
        self._matriz = np.stack(
            [h[p :: self.fator][::-1] for p in range(self.fator)], axis=1
        ).astype(np.float32)
        self._k = taps_por_fase
        self._hist: np.ndarray | None = None

    def processar(self, x: np.ndarray) -> np.ndarray:
        if self.fator == 1:
            return x
        if self._hist is None or self._hist.dtype != x.dtype:
            self._hist = np.zeros(self._k - 1, dtype=x.dtype)
        buf = np.concatenate((self._hist, x))
        self._hist = buf[len(x) :]
        if np.iscomplexobj(buf):
            re = sliding_window_view(buf.real, self._k) @ self._matriz
            im = sliding_window_view(buf.imag, self._k) @ self._matriz
            saida = np.empty(re.shape, dtype=np.complex64)
            saida.real = re
            saida.imag = im
            return saida.reshape(-1)
        return (sliding_window_view(buf, self._k) @ self._matriz).astype(x.dtype).reshape(-1)


class DeEnfase:
    """De-ênfase de FM (filtro de um polo). 75 µs no Brasil/Américas, 50 µs na Europa."""

    def __init__(self, taxa: float, tau_us: float, canais: int = 1) -> None:
        self.ativo = tau_us > 0
        if not self.ativo:
            return
        a = float(np.exp(-1.0 / (taxa * tau_us * 1e-6)))
        self.b = np.array([1.0 - a], dtype=np.float64)
        self.a = np.array([1.0, -a], dtype=np.float64)
        self._zi = [np.zeros(1) for _ in range(canais)]

    def processar(self, x: np.ndarray, canal: int = 0) -> np.ndarray:
        if not self.ativo:
            return x
        y, self._zi[canal] = ss.lfilter(self.b, self.a, x, zi=self._zi[canal])
        return y.astype(np.float32)


class BloqueioDC:
    """Passa-altas de um polo para remover nível DC (ex.: após detector de AM)."""

    def __init__(self, taxa: float, corte_hz: float = 30.0) -> None:
        r = float(np.exp(-2.0 * np.pi * corte_hz / taxa))
        self.b = np.array([1.0, -1.0])
        self.a = np.array([1.0, -r])
        self._zi: np.ndarray | None = None

    def processar(self, x: np.ndarray) -> np.ndarray:
        if self._zi is None:
            self._zi = ss.lfilter_zi(self.b, self.a) * 0.0
        y, self._zi = ss.lfilter(self.b, self.a, x, zi=self._zi)
        return y.astype(x.dtype if x.dtype in (np.float32, np.complex64) else np.float32)


class Misturador:
    """Desloca o sinal em frequência (NCO) mantendo a fase contínua entre blocos.

    ``processar`` multiplica por exp(-j·2π·f·n/fs): um sinal que estava em ``+f``
    vai para 0 Hz.
    """

    def __init__(self, taxa: float, deslocamento_hz: float = 0.0) -> None:
        self.taxa = float(taxa)
        self.deslocamento_hz = float(deslocamento_hz)
        self._fase = 0.0
        self._tabela: np.ndarray | None = None
        self._chave: tuple[int, float] | None = None

    def definir(self, deslocamento_hz: float) -> None:
        self.deslocamento_hz = float(deslocamento_hz)

    def processar(self, x: np.ndarray) -> np.ndarray:
        n = len(x)
        if self.deslocamento_hz == 0.0:
            return x.astype(np.complex64, copy=False)
        w = -2.0 * np.pi * self.deslocamento_hz / self.taxa
        chave = (n, w)
        if self._chave != chave:
            self._tabela = np.exp(1j * w * np.arange(n)).astype(np.complex64)
            self._chave = chave
        assert self._tabela is not None
        y = x * self._tabela * np.complex64(np.exp(1j * self._fase))
        self._fase = float((self._fase + w * n) % (2.0 * np.pi))
        return y.astype(np.complex64, copy=False)


def bytes_para_complexo(dados: np.ndarray) -> np.ndarray:
    """uint8 intercalado (formato do RTL-SDR) → complex64 em [-1, 1]."""
    f = dados.astype(np.float32)
    f -= 127.5
    f *= 1.0 / 127.5
    return f.view(np.complex64)


def complexo_para_bytes(x: np.ndarray) -> np.ndarray:
    """complex64 em [-1, 1] → uint8 intercalado (com saturação, como o ADC real)."""
    f = np.empty(2 * len(x), dtype=np.float32)
    f[0::2] = x.real
    f[1::2] = x.imag
    f *= 127.5
    f += 127.5
    np.clip(f, 0.0, 255.0, out=f)
    return np.rint(f).astype(np.uint8)
