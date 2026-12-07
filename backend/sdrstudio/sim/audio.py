"""Fontes de áudio sintético para o simulador (melodias, "fala" e telegrafia)."""

from __future__ import annotations

import numpy as np
import scipy.signal as ss

# Notas (Hz)
NOTAS = {
    "C4": 261.63,
    "D4": 293.66,
    "E4": 329.63,
    "F4": 349.23,
    "G4": 392.00,
    "A4": 440.00,
    "B4": 493.88,
    "C5": 523.25,
    "D5": 587.33,
    "E5": 659.25,
    "G5": 783.99,
    "A5": 880.00,
}


class Melodia:
    """Sequência de notas que se repete, com ataque/decaimento suaves.

    ``frequencias_e_envelope`` permite gerar também SSB de forma exata
    (a banda lateral de um tom é uma exponencial complexa).
    """

    def __init__(
        self, notas: list[tuple[str, float]], volume: float = 0.7, harmonicos: bool = True
    ) -> None:
        self.freqs = np.array([NOTAS[n] for n, _ in notas], dtype=np.float64)
        self.duracoes = np.array([d for _, d in notas], dtype=np.float64)
        self.inicios = np.concatenate(([0.0], np.cumsum(self.duracoes)[:-1]))
        self.ciclo = float(self.duracoes.sum())
        self.volume = volume
        self.harmonicos = harmonicos
        self._t = 0.0
        self._fase = 0.0

    def _frequencias_e_envelope(
        self, n: int, taxa: float
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        t = self._t + np.arange(n) / taxa
        tc = np.mod(t, self.ciclo)
        idx = np.searchsorted(self.inicios, tc, side="right") - 1
        f = self.freqs[idx]
        dentro = tc - self.inicios[idx]
        dur = self.duracoes[idx]
        env = np.minimum(1.0, dentro / 0.01) * np.minimum(1.0, np.maximum(dur - dentro, 0.0) / 0.04)
        fase = self._fase + np.cumsum(2.0 * np.pi * f / taxa)
        self._fase = float(fase[-1] % (2.0 * np.pi))
        self._t += n / taxa
        return f, env, fase

    def gerar(self, n: int, taxa: float) -> np.ndarray:
        _, env, fase = self._frequencias_e_envelope(n, taxa)
        sinal = np.sin(fase)
        if self.harmonicos:
            # sin(2φ) = 2·sin·cos;  sin(3φ) = sin·(3 − 4·sin²)
            sinal = (
                0.75 * sinal
                + 0.4 * sinal * np.cos(fase)
                + 0.05 * sinal * (3.0 - 4.0 * sinal * sinal)
            )
        return (self.volume * env * sinal).astype(np.float32)

    def gerar_analitico(self, n: int, taxa: float) -> np.ndarray:
        """Sinal analítico (só frequências positivas): exatamente o que um transmissor USB emite."""
        _, env, fase = self._frequencias_e_envelope(n, taxa)
        return (self.volume * env * np.exp(1j * fase)).astype(np.complex64)


class Tom:
    def __init__(self, freq_hz: float, volume: float = 0.6) -> None:
        self.freq = freq_hz
        self.volume = volume
        self._fase = 0.0

    def gerar(self, n: int, taxa: float) -> np.ndarray:
        fase = self._fase + 2.0 * np.pi * self.freq * np.arange(n) / taxa
        self._fase = float((self._fase + 2.0 * np.pi * self.freq * n / taxa) % (2.0 * np.pi))
        return (self.volume * np.sin(fase)).astype(np.float32)


class Fala:
    """Ruído filtrado na faixa de voz (300–3000 Hz) com ritmo de sílabas e pausas."""

    def __init__(
        self, semente: int = 1, volume: float = 0.8, fala_s: float = 3.0, pausa_s: float = 1.5
    ) -> None:
        self._rng = np.random.default_rng(semente)
        self.volume = volume
        self.fala_s = fala_s
        self.pausa_s = pausa_s
        self._t = 0.0
        self._sos: np.ndarray | None = None
        self._zi: np.ndarray | None = None
        self._taxa: float | None = None

    def gerar(self, n: int, taxa: float) -> np.ndarray:
        if self._taxa != taxa:
            self._sos = ss.butter(4, [300.0, 3000.0], btype="bandpass", fs=taxa, output="sos")
            self._zi = np.zeros((self._sos.shape[0], 2))
            self._taxa = taxa
        assert self._sos is not None
        ruido = self._rng.standard_normal(n)
        voz, self._zi = ss.sosfilt(self._sos, ruido, zi=self._zi)
        t = self._t + np.arange(n) / taxa
        ciclo = self.fala_s + self.pausa_s
        falando = np.mod(t, ciclo) < self.fala_s
        silabas = 0.5 * (1.0 + np.sin(2.0 * np.pi * 4.0 * t)) ** 2
        self._t += n / taxa
        return (self.volume * 0.5 * voz * silabas * falando).astype(np.float32)


_MORSE = {
    "A": ".-",
    "B": "-...",
    "C": "-.-.",
    "D": "-..",
    "E": ".",
    "F": "..-.",
    "G": "--.",
    "H": "....",
    "I": "..",
    "J": ".---",
    "K": "-.-",
    "L": ".-..",
    "M": "--",
    "N": "-.",
    "O": "---",
    "P": ".--.",
    "Q": "--.-",
    "R": ".-.",
    "S": "...",
    "T": "-",
    "U": "..-",
    "V": "...-",
    "W": ".--",
    "X": "-..-",
    "Y": "-.--",
    "Z": "--..",
    "0": "-----",
    "1": ".----",
    "2": "..---",
    "3": "...--",
    "4": "....-",
    "5": ".....",
    "6": "-....",
    "7": "--...",
    "8": "---..",
    "9": "----.",
}


class Telegrafia:
    """Envelope de manipulação Morse (0 a 1, bordas suaves), repetindo uma mensagem."""

    def __init__(self, mensagem: str, ppm: float = 18.0) -> None:
        ponto = 1.2 / ppm
        eventos: list[tuple[bool, float]] = []
        for palavra in mensagem.upper().split():
            for letra in palavra:
                codigo = _MORSE.get(letra)
                if not codigo:
                    continue
                for simbolo in codigo:
                    eventos.append((True, ponto if simbolo == "." else 3 * ponto))
                    eventos.append((False, ponto))
                eventos[-1] = (False, 3 * ponto)
            eventos[-1] = (False, 7 * ponto)
        eventos.append((False, 14 * ponto))
        self._ligado = np.array([e[0] for e in eventos])
        dur = np.array([e[1] for e in eventos])
        self._inicios = np.concatenate(([0.0], np.cumsum(dur)[:-1]))
        self._fins = self._inicios + dur
        self.ciclo = float(dur.sum())
        self._t = 0.0

    def gerar(self, n: int, taxa: float) -> np.ndarray:
        t = np.mod(self._t + np.arange(n) / taxa, self.ciclo)
        idx = np.searchsorted(self._inicios, t, side="right") - 1
        ligado = self._ligado[idx]
        dentro = t - self._inicios[idx]
        resto = self._fins[idx] - t
        borda = 0.005
        env = np.where(ligado, np.minimum(1.0, np.minimum(dentro, resto) / borda), 0.0)
        self._t += n / taxa
        return env.astype(np.float32)
