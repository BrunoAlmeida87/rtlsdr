"""Espectro (FFT) com média, para o gráfico de espectro e o waterfall."""

from __future__ import annotations

import numpy as np
import scipy.fft as sfft
import scipy.signal as ss

# Escala fixa usada para quantizar dB em 1 byte ao enviar para a interface.
DB_PISO = -150.0
DB_TETO = 10.0
DB_PASSO = (DB_TETO - DB_PISO) / 255.0


class AnalisadorEspectro:
    """Calcula quadros de espectro (dBFS por bin) a uma taxa de quadros aproximada.

    Em cada quadro faz até 8 FFTs sem sobreposição e tira a média da potência;
    entre quadros aplica média exponencial (``media`` = 0 desliga).
    """

    def __init__(
        self, tamanho: int = 8192, media: float = 0.6, quadros_por_segundo: float = 25.0
    ) -> None:
        self.quadros_por_segundo = quadros_por_segundo
        self.media = float(media)
        self._acumulado = 0
        self._cauda = np.zeros(0, dtype=np.complex64)
        self._potencia: np.ndarray | None = None
        self.definir_tamanho(tamanho)

    def definir_tamanho(self, tamanho: int) -> None:
        self.tamanho = int(tamanho)
        janela = ss.windows.blackmanharris(self.tamanho).astype(np.float32)
        # Normaliza para que uma senoide complexa de amplitude 1 dê 0 dBFS no pico.
        self._janela = janela / janela.sum()
        self._potencia = None

    def definir_media(self, media: float) -> None:
        self.media = float(min(max(media, 0.0), 0.98))

    def reiniciar(self) -> None:
        self._potencia = None
        self._acumulado = 0
        self._cauda = np.zeros(0, dtype=np.complex64)

    def processar(self, x: np.ndarray, taxa: float) -> list[np.ndarray]:
        """Recebe um bloco IQ; devolve zero ou mais quadros (dBFS, já com fftshift)."""
        passo = max(int(taxa / self.quadros_por_segundo), self.tamanho)
        n = self.tamanho
        guardar = 8 * n
        buf = np.concatenate((self._cauda, x)) if len(self._cauda) else x
        inicio_bloco = len(buf) - len(x)
        quadros: list[np.ndarray] = []
        fim = len(x)
        # Posições (dentro do bloco) onde fecha um quadro: a cada "passo" amostras.
        pos = max(passo - self._acumulado, 0)
        ultimo: int | None = None
        while pos <= fim:
            final = inicio_bloco + pos
            k = int(min(8, max(1, passo // n), final // n))
            if k >= 1:
                trecho = buf[final - k * n : final].reshape(k, n)
                espectro = sfft.fft(trecho * self._janela, axis=1, workers=1)
                potencia = np.mean(espectro.real**2 + espectro.imag**2, axis=0).astype(np.float32)
                if self._potencia is None or len(self._potencia) != n or self.media <= 0:
                    self._potencia = potencia
                else:
                    self._potencia = self.media * self._potencia + (1.0 - self.media) * potencia
                db = 10.0 * np.log10(np.fft.fftshift(self._potencia) + 1e-20)
                quadros.append(db.astype(np.float32))
            ultimo = pos
            pos += passo
        self._acumulado = self._acumulado + fim if ultimo is None else fim - ultimo
        self._cauda = buf[-guardar:] if len(buf) > guardar else buf
        return quadros


def recortar_vista(
    db: np.ndarray,
    centro_hz: float,
    taxa: float,
    inicio_hz: float,
    fim_hz: float,
    pontos: int,
) -> np.ndarray:
    """Recorta a faixa visível e reduz para ``pontos`` colunas (pico de cada grupo)."""
    n = len(db)
    pontos = int(max(16, min(pontos, 8192)))
    resolucao = taxa / n
    primeiro = centro_hz - taxa / 2.0
    i0 = (inicio_hz - primeiro) / resolucao
    i1 = (fim_hz - primeiro) / resolucao
    i0 = float(np.clip(i0, 0, n))
    i1 = float(np.clip(i1, 0, n))
    if i1 - i0 < 1:
        return np.full(pontos, DB_PISO, dtype=np.float32)
    bins = i1 - i0
    if bins >= pontos:
        bordas = np.linspace(i0, i1, pontos + 1)
        fim_idx = int(min(n, np.ceil(i1)))
        idx = np.clip(np.floor(bordas[:-1]).astype(np.int64), 0, fim_idx - 1)
        # Máximo dentro de cada grupo de bins (o pico não some ao reduzir).
        return np.maximum.reduceat(db[:fim_idx], idx).astype(np.float32)
    # Menos bins que colunas: vizinho mais próximo.
    pos = i0 + (np.arange(pontos) + 0.5) * bins / pontos
    idx = np.clip(np.floor(pos).astype(np.int64), 0, n - 1)
    return db[idx].astype(np.float32)


def quantizar_db(db: np.ndarray) -> np.ndarray:
    v = (db - DB_PISO) / DB_PASSO
    return np.clip(np.rint(v), 0, 255).astype(np.uint8)
