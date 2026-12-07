"""Demoduladores: cada modo recupera o áudio esperado de um sinal sintético."""

from __future__ import annotations

import numpy as np
import pytest

from sdrstudio.dsp.canal import CanalReceptor, ParametrosCanal
from sdrstudio.dsp.controle import AGC, Squelch
from sdrstudio.dsp.filtros import bytes_para_complexo
from sdrstudio.sim.audio import Melodia, Tom
from sdrstudio.sim.cena import GeradorCena
from sdrstudio.sim.emissores import EmissorAM, EmissorCW, EmissorNFM, EmissorSSB, EmissorWFM

TAXA = 2_400_000
BLOCO = 65_536


def _rodar(emissores: list, params: ParametrosCanal, vfo: float, centro: float, segundos: float):
    cena = GeradorCena(emissores, ruido_dbfs=-45.0)
    canal = CanalReceptor(TAXA, params)
    canal.sintonizar(vfo, centro)
    audios, resultado = [], None
    for _ in range(int(segundos * TAXA / BLOCO)):
        resultado = canal.processar(bytes_para_complexo(cena.gerar(centro, TAXA, 30.0, BLOCO)))
        audios.append(resultado.audio)
    return np.concatenate(audios), resultado


def _freq_dominante(audio: np.ndarray, taxa: int = 48_000) -> float:
    trecho = audio[len(audio) // 3 :]
    espectro = np.abs(np.fft.rfft(trecho * np.hanning(len(trecho))))
    espectro[:5] = 0
    return float(np.fft.rfftfreq(len(trecho), 1 / taxa)[np.argmax(espectro)])


def _nivel_db(audio: np.ndarray, freq: float, taxa: int = 48_000) -> float:
    espectro = np.abs(np.fft.rfft(audio * np.hanning(len(audio))))
    freqs = np.fft.rfftfreq(len(audio), 1 / taxa)
    k = int(np.argmin(np.abs(freqs - freq)))
    return float(20 * np.log10(espectro[k - 3 : k + 4].max() + 1e-12))


def test_wfm_estereo_com_rds() -> None:
    estacao = EmissorWFM(
        "teste",
        97_500_000,
        -12.0,
        ps="SDR ÁÉÇ",
        rt="Rádio de teste ção",
        pi=0xB2A1,
        pty=10,
        esquerdo=Tom(440.0),
        direito=Tom(1_000.0),
    )
    audio, r = _rodar(
        [estacao], ParametrosCanal(modo="WFM", largura_hz=200_000), 97.5e6, 97.8e6, 4.0
    )
    assert r is not None and r.estereo
    assert audio.shape[1] == 2
    trecho = audio[-48_000:]
    esq, dir_ = trecho[:, 0], trecho[:, 1]
    # Separação estéreo: cada tom aparece forte só no seu canal (> 25 dB).
    assert _nivel_db(esq, 440) - _nivel_db(dir_, 440) > 25
    assert _nivel_db(dir_, 1000) - _nivel_db(esq, 1000) > 25
    rds = r.rds
    assert rds is not None and rds["sincronizado"]
    assert rds["pi"] == "B2A1"
    assert rds["ps"] == "SDR ÁÉÇ "
    assert rds["rt"] == "Rádio de teste ção"
    assert rds["pty_nome"] == "Música pop"


def test_wfm_mono_sem_piloto() -> None:
    estacao = EmissorWFM(
        "m", 100_000_000, -15.0, ps="MONO", rt="", pi=1, pty=0, estereo=False, esquerdo=Tom(700.0)
    )
    audio, r = _rodar(
        [estacao], ParametrosCanal(modo="WFM", largura_hz=200_000), 100e6, 100.3e6, 1.5
    )
    assert r is not None and not r.estereo
    assert abs(_freq_dominante(audio[:, 0]) - 700) < 5
    np.testing.assert_allclose(audio[:, 0], audio[:, 1])


def test_nfm_tom() -> None:
    emissor = EmissorNFM("n", 146_850_000, -20.0, Tom(1_000.0))
    audio, r = _rodar(
        [emissor], ParametrosCanal(modo="NFM", largura_hz=12_500), 146.85e6, 146.5e6, 1.0
    )
    assert abs(_freq_dominante(audio[:, 0]) - 1000) < 5
    assert r is not None and r.nivel_db > -35


def test_am_tom() -> None:
    emissor = EmissorAM("a", 118_100_000, -20.0, Tom(800.0))
    audio, _ = _rodar(
        [emissor], ParametrosCanal(modo="AM", largura_hz=10_000), 118.1e6, 118.0e6, 1.0
    )
    assert abs(_freq_dominante(audio[:, 0]) - 800) < 5


@pytest.mark.parametrize("lado", ["USB", "LSB"])
def test_ssb_tom_e_rejeicao_da_outra_banda(lado: str) -> None:
    melodia = Melodia([("A4", 10.0)], harmonicos=False)  # 440 Hz contínuo
    emissor = EmissorSSB("s", 14_230_000, -20.0, melodia, lado=lado)
    certo, _ = _rodar(
        [emissor], ParametrosCanal(modo=lado, largura_hz=2_800, agc=False), 14.23e6, 14.2e6, 1.0
    )
    assert abs(_freq_dominante(certo[:, 0]) - 440) < 5
    # Demodulando com a banda errada o tom quase some.
    outro = "LSB" if lado == "USB" else "USB"
    melodia2 = Melodia([("A4", 10.0)], harmonicos=False)
    emissor2 = EmissorSSB("s", 14_230_000, -20.0, melodia2, lado=lado)
    errado, _ = _rodar(
        [emissor2], ParametrosCanal(modo=outro, largura_hz=2_800, agc=False), 14.23e6, 14.2e6, 1.0
    )
    rms = lambda a: float(np.sqrt(np.mean(a[len(a) // 3 :] ** 2)))  # noqa: E731
    assert rms(certo) > 10 * rms(errado)


def test_cw_tom_do_bfo() -> None:
    emissor = EmissorCW("c", 7_025_000, -25.0, "TTTTTTTTTT", ppm=5)  # traços longos
    audio, _ = _rodar(
        [emissor], ParametrosCanal(modo="CW", largura_hz=500, cw_tom_hz=700), 7.025e6, 7.0e6, 2.0
    )
    assert abs(_freq_dominante(audio[:, 0]) - 700) < 10


def test_squelch_fecha_sem_sinal_e_abre_com_sinal() -> None:
    params = ParametrosCanal(modo="NFM", largura_hz=12_500, squelch_ativo=True, squelch_db=-50.0)
    silencio, r = _rodar([], params, 146.85e6, 146.5e6, 0.5)
    assert r is not None and not r.squelch_aberto
    assert np.max(np.abs(silencio[-4800:])) == 0.0
    emissor = EmissorNFM("n", 146_850_000, -20.0, Tom(1_000.0))
    _, r2 = _rodar([emissor], params, 146.85e6, 146.5e6, 0.5)
    assert r2 is not None and r2.squelch_aberto


def test_squelch_histerese() -> None:
    sq = Squelch(48_000, limiar_db=-50.0, histerese_db=3.0)
    sq.ativo = True
    assert sq.avaliar(-45.0)
    assert sq.avaliar(-52.0)  # ainda aberto (dentro da histerese)
    assert not sq.avaliar(-54.0)
    assert not sq.avaliar(-49.5 - 1.0)


def test_agc_normaliza_nivel() -> None:
    agc = AGC(48_000, alvo=0.3)
    t = np.arange(48_000) / 48_000
    fraco = (0.003 * np.sin(2 * np.pi * 500 * t)).astype(np.float32)
    saida = np.concatenate([agc.processar(fraco[i : i + 1024]) for i in range(0, len(fraco), 1024)])
    pico_final = np.max(np.abs(saida[-4800:]))
    assert 0.2 < pico_final < 0.4
    forte = (0.9 * np.sin(2 * np.pi * 500 * t[:4800])).astype(np.float32)
    saida_forte = agc.processar(forte)
    assert np.max(np.abs(saida_forte)) <= 1.0 + 1e-6
