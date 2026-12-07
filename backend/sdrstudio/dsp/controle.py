"""AGC de áudio, squelch e medição de nível."""

from __future__ import annotations

import numpy as np


def potencia_dbfs(x: np.ndarray) -> float:
    """Potência média em dBFS (sinal complexo de amplitude 1 = 0 dBFS)."""
    if len(x) == 0:
        return -150.0
    p = float(np.mean(x.real**2 + x.imag**2)) if np.iscomplexobj(x) else float(np.mean(x**2))
    return 10.0 * np.log10(p + 1e-15)


class AGC:
    """Controle automático de ganho por segmentos (ataque rápido, decaimento lento)."""

    def __init__(
        self,
        taxa: float,
        alvo: float = 0.3,
        ataque_ms: float = 4.0,
        decaimento_ms: float = 400.0,
        ganho_max_db: float = 70.0,
        segmento_ms: float = 1.0,
    ) -> None:
        self.alvo = alvo
        self.segmento = max(1, int(taxa * segmento_ms / 1000.0))
        seg_s = self.segmento / taxa
        self.k_ataque = 1.0 - float(np.exp(-seg_s / (ataque_ms / 1000.0)))
        self.k_decaimento = 1.0 - float(np.exp(-seg_s / (decaimento_ms / 1000.0)))
        self.ganho_max = 10 ** (ganho_max_db / 20.0)
        self.ganho = 1.0
        self._resto = np.zeros(0, dtype=np.float32)

    def processar(self, x: np.ndarray) -> np.ndarray:
        n = len(x)
        if n == 0:
            return x
        seg = self.segmento
        quantidade = -(-n // seg)
        preenchido = np.zeros(quantidade * seg, dtype=np.float32)
        preenchido[:n] = np.abs(x)
        envelopes = preenchido.reshape(quantidade, seg).max(axis=1)
        ganhos = np.empty(quantidade + 1, dtype=np.float32)
        ganhos[0] = g = self.ganho
        for i, env in enumerate(envelopes):
            desejado = min(self.alvo / max(float(env), 1e-9), self.ganho_max)
            k = self.k_ataque if desejado < g else self.k_decaimento
            g = g + (desejado - g) * k
            # Nunca deixa um pico estourar muito o alvo.
            if env * g > 1.0:
                g = 1.0 / max(float(env), 1e-9)
            ganhos[i + 1] = g
        self.ganho = g
        # Interpola o ganho amostra a amostra (sem degraus audíveis)...
        posicoes = np.arange(n, dtype=np.float32) / seg
        curva = np.interp(posicoes, np.arange(quantidade + 1, dtype=np.float32), ganhos)
        # ...mas nunca acima do que faria o pico do próprio segmento passar de 1 (sem estouro
        # quando um sinal forte aparece de repente).
        limite = np.repeat(1.0 / np.maximum(envelopes, 1e-9), seg)[:n]
        return (x * np.minimum(curva, limite)).astype(np.float32)


class Squelch:
    """Silencia o áudio quando o nível do canal fica abaixo do limiar (com histerese)."""

    def __init__(self, taxa: float, limiar_db: float = -60.0, histerese_db: float = 3.0) -> None:
        self.taxa = taxa
        self.limiar_db = limiar_db
        self.histerese_db = histerese_db
        self.ativo = False
        self.aberto = True
        self._ganho_atual = 1.0
        self._rampa = max(1, int(taxa * 0.005))  # 5 ms de rampa, sem estalos

    def avaliar(self, nivel_db: float) -> bool:
        if not self.ativo:
            self.aberto = True
            return True
        if self.aberto:
            self.aberto = nivel_db >= self.limiar_db - self.histerese_db
        else:
            self.aberto = nivel_db >= self.limiar_db
        return self.aberto

    def aplicar(self, audio: np.ndarray) -> np.ndarray:
        alvo = 1.0 if self.aberto else 0.0
        if alvo == self._ganho_atual:
            return audio if alvo == 1.0 else np.zeros_like(audio)
        n = len(audio)
        r = min(self._rampa, n)
        curva = np.full(n, alvo, dtype=np.float32)
        curva[:r] = np.linspace(self._ganho_atual, alvo, r, dtype=np.float32)
        self._ganho_atual = alvo
        if audio.ndim == 2:
            return audio * curva[:, None]
        return audio * curva
