"""Serviço da aba Sensores: rtl_433 (subprocesso alimentado por rtl_tcp).

Cada sensor é identificado por modelo + ID + canal (como o rtl_433 faz). As
leituras numéricas vão para o banco (para os gráficos); repetições do mesmo
pacote (os sensores transmitem várias vezes seguidas) são gravadas uma vez só.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path
from typing import Any

from ...armazenamento.banco import Banco
from ...config import ArmazemConfig
from ...decodificadores.gestor import GestorDecodificadores
from ...dispositivo.gerenciador import GerenciadorDispositivos
from ...erros import ErroSDR
from ...eventos import BarramentoEventos
from ..comum import ServicoDecodificadorExterno

log = logging.getLogger(__name__)

# Campos que descrevem o pacote, não a medida (não viram gráfico).
METADADOS = {
    "time",
    "model",
    "id",
    "channel",
    "subtype",
    "type",
    "mic",
    "mod",
    "freq",
    "freq1",
    "freq2",
    "rssi",
    "snr",
    "noise",
    "protocol",
    "flags",
    "state",
    "repeat",
    "code",
    "sequence_num",
    "message_type",
    "msg_type",
    "status",
    "button",
}
SEGUNDOS_REPETICAO = 5.0
MAX_PONTOS = 1500


def chave_sensor(dados: dict[str, Any]) -> str:
    partes = [str(dados.get("model", "?"))]
    for campo in ("subtype", "channel", "id"):
        if campo in dados:
            partes.append(f"{campo[0]}{dados[campo]}")
    return "|".join(partes)


def medidas(dados: dict[str, Any]) -> dict[str, float]:
    """Só os valores numéricos de medida (temperatura, umidade, pressão...)."""
    saida: dict[str, float] = {}
    for chave, valor in dados.items():
        if chave in METADADOS or isinstance(valor, bool):
            continue
        if isinstance(valor, (int, float)):
            saida[chave] = float(valor)
    if "temperature_F" in saida and "temperature_C" not in saida:
        saida["temperature_C"] = round((saida["temperature_F"] - 32) * 5 / 9, 2)
    return saida


class ServicoSensores(ServicoDecodificadorExterno):
    consumidor = "sensores"
    nome = "Sensores"
    id_programa = "rtl_433"

    def __init__(
        self,
        config: ArmazemConfig,
        gerenciador: GerenciadorDispositivos,
        eventos: BarramentoEventos,
        decodificadores: GestorDecodificadores,
        banco: Banco,
    ) -> None:
        self._banco = banco
        self._trava_sensores = threading.RLock()
        self.recentes: dict[str, dict[str, Any]] = {}
        self._ultima_gravada: dict[str, tuple[float, dict[str, float]]] = {}
        self.total_pacotes = 0
        self._ultima_limpeza = 0.0
        self._mudou = True
        super().__init__(config, gerenciador, eventos, decodificadores)

    # ================================================================ decodificador
    def sintonia_inicial(self) -> tuple[int, int]:
        cfg = self._config.obter().sensores
        return int(round(cfg.frequencias_mhz[0] * 1e6)), cfg.taxa_amostragem

    def preferencia_dispositivo(self) -> str:
        return self._config.obter().sensores.dispositivo

    def montar_comando(self, executavel: Path, porta: int) -> list[str]:
        cfg = self._config.obter().sensores
        comando = [str(executavel), "-d", f"rtl_tcp:127.0.0.1:{porta}"]
        for f in cfg.frequencias_mhz:
            comando += ["-f", f"{f:.6f}".rstrip("0").rstrip(".") + "M"]
        if len(cfg.frequencias_mhz) > 1:
            comando += ["-H", str(cfg.salto_segundos)]
        comando += ["-s", str(cfg.taxa_amostragem)]
        # autolevel: ajusta o limiar ao ruído (sem ele, sensores fracos são ignorados).
        comando += ["-Y", "autolevel", "-M", "level", "-M", "protocol", "-F", "json", "-F", "log"]
        if cfg.mqtt_ativo and cfg.mqtt_host:
            host = f"[{cfg.mqtt_host}]" if ":" in cfg.mqtt_host else cfg.mqtt_host
            destino = f"mqtt://{host}:{cfg.mqtt_porta},retain=0,base={cfg.mqtt_topico}"
            if cfg.mqtt_usuario:
                destino += f",user={cfg.mqtt_usuario}"
            if cfg.mqtt_senha:
                destino += f",pass={cfg.mqtt_senha}"
            comando += ["-F", destino]
        return comando

    def _iniciar_sincrono(self, forcar: bool, dispositivo: str | None) -> None:
        cfg = self._config.obter().sensores
        for f in cfg.frequencias_mhz:
            if not 24.0 <= f <= 1766.0:
                raise ErroSDR("FREQUENCIA_INVALIDA", minimo="24 MHz", maximo="1766 MHz")
        super()._iniciar_sincrono(forcar, dispositivo)

    # ================================================================ pacotes
    def tratar_json(self, dados: dict[str, Any]) -> None:
        if "model" not in dados:
            return
        agora = time.time()
        chave = chave_sensor(dados)
        valores = medidas(dados)
        with self._trava_sensores:
            self.total_pacotes += 1
            anterior = self.recentes.get(chave)
            item = {
                "id": chave,
                "modelo": dados.get("model"),
                "identificador": None if dados.get("id") is None else str(dados.get("id")),
                "canal": None if dados.get("channel") is None else str(dados.get("channel")),
                "tipo": dados.get("type"),
                "ultimo": agora,
                "primeiro": anterior["primeiro"] if anterior else agora,
                "pacotes": (anterior["pacotes"] if anterior else 0) + 1,
                "dados": dados,
                "medidas": valores,
                "rssi": dados.get("rssi"),
                "snr": dados.get("snr"),
                "frequencia_mhz": dados.get("freq") or dados.get("freq1"),
            }
            self.recentes[chave] = item
            self._mudou = True
            gravada = self._ultima_gravada.get(chave)
            repetida = (
                gravada is not None
                and agora - gravada[0] < SEGUNDOS_REPETICAO
                and gravada[1] == valores
            )
            if not repetida:
                self._ultima_gravada[chave] = (agora, valores)
        if repetida:
            return
        novo = anterior is None
        try:
            self._gravar(item, valores, agora)
        except Exception:
            log.exception("Erro ao gravar leitura de sensor")
        if novo:
            self.transmissor.enviar({"tipo": "novo_sensor", "sensor": self._publico(item)})

    def _gravar(self, item: dict[str, Any], valores: dict[str, float], agora: float) -> None:
        self._banco.executar(
            """
            INSERT INTO sensores (id, modelo, identificador, canal, tipo, primeiro, ultimo,
                leituras, ultimo_dado)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
            ON CONFLICT (id) DO UPDATE SET ultimo = excluded.ultimo,
                leituras = leituras + 1, ultimo_dado = excluded.ultimo_dado,
                tipo = COALESCE(excluded.tipo, tipo)
            """,
            (
                item["id"],
                item["modelo"],
                item["identificador"],
                item["canal"],
                item["tipo"],
                agora,
                agora,
                json.dumps(item["dados"], ensure_ascii=False),
            ),
        )
        extra = {k: item[k] for k in ("rssi", "snr") if isinstance(item.get(k), (int, float))}
        if valores or extra:
            self._banco.executar(
                "INSERT INTO sensores_leituras (sensor, instante, dados) VALUES (?, ?, ?)",
                (item["id"], agora, json.dumps({**valores, **extra})),
            )

    # ================================================================ consultas
    @staticmethod
    def _publico(item: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in item.items() if k != "dados"} | {"dados": item["dados"]}

    def listar(self) -> list[dict[str, Any]]:
        """Todos os sensores conhecidos (banco + o que chegou nesta sessão)."""
        linhas = self._banco.consultar("SELECT * FROM sensores ORDER BY ultimo DESC")
        with self._trava_sensores:
            recentes = dict(self.recentes)
        saida = []
        for linha in linhas:
            ultimo_dado = json.loads(linha.pop("ultimo_dado") or "{}")
            recente = recentes.get(linha["id"])
            linha["oculto"] = bool(linha["oculto"])
            linha["dados"] = recente["dados"] if recente else ultimo_dado
            linha["medidas"] = medidas(linha["dados"])
            linha["rssi"] = linha["dados"].get("rssi")
            linha["snr"] = linha["dados"].get("snr")
            linha["pacotes"] = recente["pacotes"] if recente else 0
            saida.append(linha)
        return saida

    def leituras(self, sensor: str, horas: float) -> list[dict[str, Any]]:
        desde = time.time() - horas * 3600
        linhas = self._banco.consultar(
            "SELECT instante, dados FROM sensores_leituras WHERE sensor = ? AND instante >= ? "
            "ORDER BY instante",
            (sensor, desde),
        )
        passo = max(1, len(linhas) // MAX_PONTOS)
        return [
            {"instante": linha["instante"], **json.loads(linha["dados"])}
            for linha in linhas[::passo]
        ]

    def alterar(self, sensor: str, apelido: str | None, oculto: bool | None) -> dict[str, Any]:
        if not self._banco.consultar("SELECT id FROM sensores WHERE id = ?", (sensor,)):
            raise ErroSDR("NAO_ENCONTRADO", objeto="Sensor")
        if apelido is not None:
            self._banco.executar(
                "UPDATE sensores SET apelido = ? WHERE id = ?", (apelido.strip()[:60], sensor)
            )
        if oculto is not None:
            self._banco.executar(
                "UPDATE sensores SET oculto = ? WHERE id = ?", (1 if oculto else 0, sensor)
            )
        self._mudou = True
        return next(s for s in self.listar() if s["id"] == sensor)

    def remover(self, sensor: str) -> None:
        self._banco.executar("DELETE FROM sensores_leituras WHERE sensor = ?", (sensor,))
        self._banco.executar("DELETE FROM sensores WHERE id = ?", (sensor,))
        with self._trava_sensores:
            self.recentes.pop(sensor, None)
            self._ultima_gravada.pop(sensor, None)
        self._mudou = True

    # ================================================================ interface
    def estado_extra(self) -> dict[str, Any]:
        extra = super().estado_extra()
        cfg = self._config.obter().sensores
        extra["frequencias_mhz"] = cfg.frequencias_mhz
        extra["mqtt"] = {"ativo": cfg.mqtt_ativo and bool(cfg.mqtt_host), "host": cfg.mqtt_host}
        extra["pacotes"] = self.total_pacotes
        return extra

    def _quadro(self) -> dict[str, Any]:
        with self._trava_sensores:
            recentes = [self._publico(i) for i in self.recentes.values()]
        return {"tipo": "sensores", "instante": time.time(), "recentes": recentes}

    def mensagens_iniciais(self) -> list[dict[str, Any]]:
        return [self.estado_dict(), self._quadro()]

    def tique(self) -> None:
        agora = time.time()
        if self._mudou and self.transmissor.tem_clientes:
            self._mudou = False
            self.transmissor.enviar(self._quadro())
        if agora - self._ultima_limpeza >= 3600:
            self._ultima_limpeza = agora
            limite = agora - self._config.obter().sensores.historico_dias * 86400
            try:
                self._banco.executar("DELETE FROM sensores_leituras WHERE instante < ?", (limite,))
            except Exception:
                log.exception("Erro ao limpar leituras antigas")
