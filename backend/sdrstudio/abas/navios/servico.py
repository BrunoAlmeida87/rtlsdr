"""Serviço da aba Navios: AIS pelo AIS-catcher (subprocesso alimentado por rtl_tcp)."""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ...armazenamento.banco import Banco
from ...config import ArmazemConfig
from ...decodificadores.gestor import GestorDecodificadores
from ...dispositivo.gerenciador import GerenciadorDispositivos
from ...eventos import BarramentoEventos
from ...util import geo
from ..comum import ServicoDecodificadorExterno

log = logging.getLogger(__name__)

FREQUENCIA = 162_000_000
TAXA = 288_000  # a que o AIS-catcher pede pelo rtl_tcp
SEGUNDOS_ESQUECER = 30 * 60.0
INTERVALO_POSICAO_S = 30.0
INTERVALO_HISTORICO_S = 15.0

STATUS = {
    0: "Navegando com motor",
    1: "Fundeado",
    2: "Sem governo",
    3: "Manobra restrita",
    4: "Restrito pelo calado",
    5: "Atracado",
    6: "Encalhado",
    7: "Pescando",
    8: "Navegando à vela",
    14: "AIS-SART (emergência)",
}


def tipo_navio(codigo: int | None) -> tuple[str, str]:
    """(categoria para ícone/cor, descrição em português) do tipo AIS (0–99)."""
    if codigo is None or codigo <= 0:
        return "outros", "Não informado"
    especificos = {
        30: ("pesca", "Pesca"),
        31: ("rebocador", "Rebocador"),
        32: ("rebocador", "Rebocador (comboio grande)"),
        33: ("servico", "Dragagem / obras"),
        34: ("servico", "Mergulho"),
        35: ("servico", "Militar"),
        36: ("recreio", "Veleiro"),
        37: ("recreio", "Recreio"),
        50: ("servico", "Prático"),
        51: ("servico", "Busca e salvamento"),
        52: ("rebocador", "Rebocador"),
        53: ("servico", "Apoio portuário"),
        54: ("servico", "Combate à poluição"),
        55: ("servico", "Autoridade / polícia"),
        58: ("servico", "Transporte médico"),
        59: ("servico", "Não combatente"),
    }
    if codigo in especificos:
        return especificos[codigo]
    faixas = (
        (20, 29, "alta_velocidade", "Efeito solo (WIG)"),
        (40, 49, "alta_velocidade", "Alta velocidade"),
        (60, 69, "passageiros", "Passageiros"),
        (70, 79, "carga", "Carga"),
        (80, 89, "tanque", "Navio-tanque"),
        (90, 99, "outros", "Outro tipo"),
    )
    for ini, fim, categoria, nome in faixas:
        if ini <= codigo <= fim:
            return categoria, nome
    return "outros", f"Tipo {codigo}"


@dataclass
class Navio:
    mmsi: int
    primeiro: float
    ultimo: float
    mensagens: int = 0
    classe: str | None = None  # A | B | base | AtoN | SAR
    nome: str | None = None
    indicativo: str | None = None
    imo: int | None = None
    tipo: int | None = None
    status: int | None = None
    destino: str | None = None
    eta: str | None = None
    calado_m: float | None = None
    comprimento_m: int | None = None
    boca_m: int | None = None
    lat: float | None = None
    lon: float | None = None
    instante_posicao: float | None = None
    velocidade_kn: float | None = None
    rumo: float | None = None
    proa: int | None = None
    altitude_m: int | None = None
    nivel_db: float | None = None
    canal: str | None = None
    distancia_km: float | None = None
    rumo_estacao: float | None = None
    rastro: deque[tuple[float, float, float]] = field(default_factory=lambda: deque(maxlen=2000))
    posicao_salva: float = 0.0

    def como_dict(self, agora: float, com_rastro: bool = False) -> dict[str, Any]:
        categoria, tipo_texto = tipo_navio(self.tipo)
        if self.classe == "base":
            categoria, tipo_texto = "base", "Estação costeira"
        elif self.classe == "AtoN":
            categoria, tipo_texto = "auxilio", "Auxílio à navegação"
        elif self.classe == "SAR":
            categoria, tipo_texto = "sar", "Aeronave de busca e salvamento"
        d: dict[str, Any] = {
            "mmsi": self.mmsi,
            "classe": self.classe,
            "nome": self.nome,
            "indicativo": self.indicativo,
            "imo": self.imo,
            "tipo": self.tipo,
            "tipo_texto": tipo_texto,
            "categoria": categoria,
            "status": self.status,
            "status_texto": STATUS.get(self.status) if self.status is not None else None,
            "destino": self.destino,
            "eta": self.eta,
            "calado_m": self.calado_m,
            "comprimento_m": self.comprimento_m,
            "boca_m": self.boca_m,
            "lat": None if self.lat is None else round(self.lat, 5),
            "lon": None if self.lon is None else round(self.lon, 5),
            "idade_posicao": (
                None if self.instante_posicao is None else round(agora - self.instante_posicao)
            ),
            "velocidade_kn": self.velocidade_kn,
            "rumo": self.rumo,
            "proa": self.proa,
            "altitude_m": self.altitude_m,
            "nivel_db": None if self.nivel_db is None else round(self.nivel_db, 1),
            "canal": self.canal,
            "distancia_km": None if self.distancia_km is None else round(self.distancia_km, 1),
            "rumo_estacao": None if self.rumo_estacao is None else round(self.rumo_estacao),
            "mensagens": self.mensagens,
            "visto_ha": round(agora - self.ultimo),
            "primeiro": self.primeiro,
        }
        if com_rastro:
            d["rastro"] = [[round(la, 5), round(lo, 5)] for _, la, lo in self.rastro]
        return d


def _texto(valor: Any) -> str | None:
    if not isinstance(valor, str):
        return None
    limpo = valor.replace("@", " ").strip()
    return limpo or None


class ServicoNavios(ServicoDecodificadorExterno):
    consumidor = "navios"
    nome = "Navios"
    id_programa = "ais-catcher"

    def __init__(
        self,
        config: ArmazemConfig,
        gerenciador: GerenciadorDispositivos,
        eventos: BarramentoEventos,
        decodificadores: GestorDecodificadores,
        banco: Banco,
    ) -> None:
        self._banco = banco
        self.navios: dict[int, Navio] = {}
        self._trava_navios = threading.RLock()
        self._recentes: deque[float] = deque()
        self.total_mensagens = 0
        self._ultimo_historico = 0.0
        self._ultima_limpeza = 0.0
        super().__init__(config, gerenciador, eventos, decodificadores)

    # ================================================================ decodificador
    def sintonia_inicial(self) -> tuple[int, int]:
        return FREQUENCIA, TAXA

    def preferencia_dispositivo(self) -> str:
        return self._config.obter().navios.dispositivo

    def montar_comando(self, executavel: Path, porta: int) -> list[str]:
        # -o 5: uma linha JSON por mensagem, com todos os campos decodificados.
        return [str(executavel), "-t", "127.0.0.1", str(porta), "-o", "5"]

    def estacao(self) -> tuple[float, float] | None:
        loc = self._config.obter().localizacao
        if geo.coordenadas_validas(loc.latitude, loc.longitude):
            assert loc.latitude is not None and loc.longitude is not None
            return (loc.latitude, loc.longitude)
        return None

    # ================================================================ mensagens
    def tratar_json(self, dados: dict[str, Any]) -> None:
        mmsi = dados.get("mmsi")
        tipo = dados.get("type")
        if not isinstance(mmsi, int) or not isinstance(tipo, int) or mmsi <= 0:
            return
        agora = time.time()
        with self._trava_navios:
            self.total_mensagens += 1
            self._recentes.append(agora)
            navio = self.navios.get(mmsi)
            if navio is None:
                navio = Navio(mmsi=mmsi, primeiro=agora, ultimo=agora)
                self.navios[mmsi] = navio
            navio.ultimo = agora
            navio.mensagens += 1
            if isinstance(dados.get("signalpower"), (int, float)):
                navio.nivel_db = float(dados["signalpower"])
            if isinstance(dados.get("channel"), str):
                navio.canal = dados["channel"]
            self._aplicar(navio, tipo, dados, agora)

    def _aplicar(self, n: Navio, tipo: int, d: dict[str, Any], agora: float) -> None:
        if tipo in (1, 2, 3):
            n.classe = n.classe or "A"
            if isinstance(d.get("status"), int):
                n.status = d["status"]
            self._movimento(n, d, agora)
        elif tipo in (18, 19):
            n.classe = "B"
            self._movimento(n, d, agora)
            if tipo == 19:
                self._estaticos(n, d)
        elif tipo == 27:
            if isinstance(d.get("status"), int):
                n.status = d["status"]
            self._movimento(n, d, agora)
        elif tipo == 4:
            n.classe = "base"
            n.nome = n.nome or "Estação costeira"
            self._movimento(n, d, agora)
        elif tipo == 9:
            n.classe = "SAR"
            if isinstance(d.get("alt"), int) and d["alt"] < 4095:
                n.altitude_m = d["alt"]
            self._movimento(n, d, agora)
        elif tipo == 21:
            n.classe = "AtoN"
            n.nome = _texto(d.get("name")) or n.nome
            self._movimento(n, d, agora)
        elif tipo == 5:
            n.classe = "A"
            self._estaticos(n, d)
        elif tipo == 24:
            n.classe = "B"
            self._estaticos(n, d)

    def _movimento(self, n: Navio, d: dict[str, Any], agora: float) -> None:
        lat, lon = d.get("lat"), d.get("lon")
        if (
            isinstance(lat, (int, float))
            and isinstance(lon, (int, float))
            and abs(lat) <= 90
            and abs(lon) <= 180
            and not (lat == 0 and lon == 0)
        ):
            n.lat, n.lon, n.instante_posicao = float(lat), float(lon), agora
            if not n.rastro or agora - n.rastro[-1][0] >= 10:
                n.rastro.append((agora, n.lat, n.lon))
                minutos = self._config.obter().navios.rastro_minutos
                while n.rastro and agora - n.rastro[0][0] > minutos * 60:
                    n.rastro.popleft()
            estacao = self.estacao()
            if estacao is not None:
                n.distancia_km = geo.distancia_km(*estacao, n.lat, n.lon)
                n.rumo_estacao = geo.rumo_graus(*estacao, n.lat, n.lon)
        velocidade = d.get("speed")
        if isinstance(velocidade, (int, float)) and 0 <= velocidade < 102.2:
            n.velocidade_kn = round(float(velocidade), 1)
        rumo = d.get("course")
        if isinstance(rumo, (int, float)) and 0 <= rumo < 360:
            n.rumo = round(float(rumo), 1)
        proa = d.get("heading")
        if isinstance(proa, int) and 0 <= proa < 360:
            n.proa = proa

    def _estaticos(self, n: Navio, d: dict[str, Any]) -> None:
        n.nome = _texto(d.get("shipname")) or n.nome
        n.indicativo = _texto(d.get("callsign")) or n.indicativo
        n.destino = _texto(d.get("destination")) or n.destino
        if isinstance(d.get("imo"), int) and d["imo"] > 0:
            n.imo = d["imo"]
        if isinstance(d.get("shiptype"), int) and d["shiptype"] > 0:
            n.tipo = d["shiptype"]
        if isinstance(d.get("draught"), (int, float)) and d["draught"] > 0:
            n.calado_m = float(d["draught"])
        proa, popa = d.get("to_bow"), d.get("to_stern")
        bb, be = d.get("to_port"), d.get("to_starboard")
        if isinstance(proa, int) and isinstance(popa, int) and proa + popa > 0:
            n.comprimento_m = proa + popa
        if isinstance(bb, int) and isinstance(be, int) and bb + be > 0:
            n.boca_m = bb + be
        mes, dia, hora, minuto = (d.get(k) for k in ("month", "day", "hour", "minute"))
        if all(isinstance(v, int) for v in (mes, dia, hora, minuto)) and mes and dia:
            n.eta = f"{dia:02d}/{mes:02d} {hora:02d}:{minuto:02d} UTC"

    # ================================================================ interface
    def estado_extra(self) -> dict[str, Any]:
        extra = super().estado_extra()
        estacao = self.estacao()
        extra["estacao"] = {"lat": estacao[0], "lon": estacao[1]} if estacao else None
        extra["estatisticas"] = self.estatisticas()
        return extra

    def estatisticas(self) -> dict[str, Any]:
        agora = time.time()
        with self._trava_navios:
            while self._recentes and agora - self._recentes[0] > 60.0:
                self._recentes.popleft()
            distancias = [n.distancia_km for n in self.navios.values() if n.distancia_km]
            return {
                "navios": len(self.navios),
                "com_posicao": sum(1 for n in self.navios.values() if n.lat is not None),
                "mensagens_total": self.total_mensagens,
                "mensagens_por_minuto": len(self._recentes),
                "mais_distante_km": round(max(distancias), 1) if distancias else None,
            }

    def instantaneo(self) -> list[dict[str, Any]]:
        agora = time.time()
        with self._trava_navios:
            return [n.como_dict(agora) for n in self.navios.values()]

    def rastros(self) -> dict[str, list[list[float]]]:
        with self._trava_navios:
            return {
                str(n.mmsi): [[round(la, 5), round(lo, 5)] for _, la, lo in n.rastro]
                for n in self.navios.values()
                if n.rastro
            }

    def _quadro(self) -> dict[str, Any]:
        return {
            "tipo": "navios",
            "instante": time.time(),
            "navios": self.instantaneo(),
            "estatisticas": self.estatisticas(),
        }

    def mensagens_iniciais(self) -> list[dict[str, Any]]:
        return [
            self.estado_dict(),
            {"tipo": "rastros", "rastros": self.rastros()},
            self._quadro(),
        ]

    # ================================================================ histórico
    def tique(self) -> None:
        agora = time.time()
        with self._trava_navios:
            for mmsi in [m for m, n in self.navios.items() if agora - n.ultimo > SEGUNDOS_ESQUECER]:
                del self.navios[mmsi]
        if self.transmissor.tem_clientes:
            self.transmissor.enviar(self._quadro())
        if agora - self._ultimo_historico >= INTERVALO_HISTORICO_S:
            self._ultimo_historico = agora
            self._gravar()
        if agora - self._ultima_limpeza >= 3600:
            self._ultima_limpeza = agora
            limite = agora - self._config.obter().navios.historico_dias * 86400
            try:
                self._banco.executar("DELETE FROM navios_posicoes WHERE instante < ?", (limite,))
                self._banco.executar("DELETE FROM navios WHERE ultimo < ?", (limite,))
            except Exception:
                log.exception("Erro ao limpar o histórico de navios")

    def _gravar(self) -> None:
        resumos = []
        posicoes = []
        with self._trava_navios:
            for n in self.navios.values():
                if n.ultimo < self._ultimo_historico - INTERVALO_HISTORICO_S * 2:
                    continue
                resumos.append(
                    (
                        n.mmsi,
                        n.primeiro,
                        n.ultimo,
                        n.nome,
                        n.indicativo,
                        n.imo,
                        n.tipo,
                        n.classe,
                        n.destino,
                        n.comprimento_m,
                        n.boca_m,
                        n.calado_m,
                        n.mensagens,
                        n.lat,
                        n.lon,
                        n.distancia_km,
                    )
                )
                if (
                    n.lat is not None
                    and n.lon is not None
                    and n.instante_posicao
                    and n.instante_posicao - n.posicao_salva >= INTERVALO_POSICAO_S
                ):
                    n.posicao_salva = n.instante_posicao
                    posicoes.append(
                        (n.mmsi, n.instante_posicao, n.lat, n.lon, n.velocidade_kn, n.rumo)
                    )
        try:
            if resumos:
                self._banco.executar_muitos(
                    """
                    INSERT INTO navios (mmsi, primeiro, ultimo, nome, indicativo, imo, tipo, classe,
                        destino, comprimento_m, boca_m, calado_m, mensagens, lat, lon,
                        distancia_max_km)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (mmsi) DO UPDATE SET
                        ultimo = excluded.ultimo,
                        nome = COALESCE(excluded.nome, nome),
                        indicativo = COALESCE(excluded.indicativo, indicativo),
                        imo = COALESCE(excluded.imo, imo),
                        tipo = COALESCE(excluded.tipo, tipo),
                        classe = COALESCE(excluded.classe, classe),
                        destino = COALESCE(excluded.destino, destino),
                        comprimento_m = COALESCE(excluded.comprimento_m, comprimento_m),
                        boca_m = COALESCE(excluded.boca_m, boca_m),
                        calado_m = COALESCE(excluded.calado_m, calado_m),
                        mensagens = mensagens + 1,
                        lat = COALESCE(excluded.lat, lat),
                        lon = COALESCE(excluded.lon, lon),
                        distancia_max_km = MAX(COALESCE(distancia_max_km, 0),
                                               COALESCE(excluded.distancia_max_km, 0))
                    """,
                    resumos,
                )
            if posicoes:
                self._banco.executar_muitos(
                    "INSERT INTO navios_posicoes VALUES (?, ?, ?, ?, ?, ?)", posicoes
                )
        except Exception:
            log.exception("Erro ao gravar o histórico de navios")

    def historico(self, horas: float) -> list[dict[str, Any]]:
        desde = time.time() - horas * 3600
        linhas = self._banco.consultar(
            "SELECT * FROM navios WHERE ultimo >= ? ORDER BY ultimo DESC LIMIT 5000", (desde,)
        )
        for linha in linhas:
            categoria, texto = tipo_navio(linha.get("tipo"))
            linha["categoria"], linha["tipo_texto"] = categoria, texto
        return linhas

    def posicoes(self, mmsi: int, desde: float, ate: float) -> list[dict[str, Any]]:
        return self._banco.consultar(
            """
            SELECT instante, lat, lon, velocidade_kn, rumo FROM navios_posicoes
            WHERE mmsi = ? AND instante BETWEEN ? AND ? ORDER BY instante LIMIT 20000
            """,
            (mmsi, desde, ate),
        )
