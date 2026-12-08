"""Histórico de aviões no SQLite: quem passou em cada dia, rastros e alcance."""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

from ...armazenamento.banco import Banco
from .rastreador import SETORES, Aviao

INTERVALO_POSICAO_S = 10.0


class HistoricoAvioes:
    def __init__(self, banco: Banco) -> None:
        self._banco = banco
        self._posicao_salva: dict[int, float] = {}

    # ================================================================ escrita
    def gravar(self, avioes: list[Aviao]) -> None:
        """Atualiza o resumo do dia e grava posições (no máximo 1 a cada 10 s por avião)."""
        resumos = []
        posicoes = []
        for a in avioes:
            dia = datetime.fromtimestamp(a.ultimo).strftime("%Y-%m-%d")
            resumos.append(
                (
                    a.icao_hex,
                    dia,
                    a.primeiro,
                    a.ultimo,
                    a.indicativo,
                    a.categoria,
                    a.squawk,
                    a.pais,
                    a.altitude_ft,
                    a.distancia_km,
                    a.mensagens,
                )
            )
            salvo = self._posicao_salva.get(a.icao, 0.0)
            if (
                a.lat is not None
                and a.lon is not None
                and a.instante_posicao
                and a.instante_posicao - salvo >= INTERVALO_POSICAO_S
            ):
                self._posicao_salva[a.icao] = a.instante_posicao
                posicoes.append(
                    (
                        a.icao_hex,
                        a.instante_posicao,
                        a.lat,
                        a.lon,
                        a.altitude_ft,
                        a.velocidade_kt,
                        a.rumo,
                    )
                )
        if resumos:
            self._banco.executar_muitos(
                """
                INSERT INTO avioes_vistos (icao, dia, primeiro, ultimo, indicativo, categoria,
                    squawk, pais, altitude_max_ft, distancia_max_km, mensagens)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (icao, dia) DO UPDATE SET
                    ultimo = excluded.ultimo,
                    indicativo = COALESCE(excluded.indicativo, indicativo),
                    categoria = COALESCE(excluded.categoria, categoria),
                    squawk = COALESCE(excluded.squawk, squawk),
                    altitude_max_ft = MAX(COALESCE(altitude_max_ft, -9999),
                                          COALESCE(excluded.altitude_max_ft, -9999)),
                    distancia_max_km = MAX(COALESCE(distancia_max_km, 0),
                                           COALESCE(excluded.distancia_max_km, 0)),
                    mensagens = MAX(mensagens, excluded.mensagens)
                """,
                resumos,
            )
        if posicoes:
            self._banco.executar_muitos(
                "INSERT INTO avioes_posicoes VALUES (?, ?, ?, ?, ?, ?, ?)", posicoes
            )

    def esquecer(self, icao: int) -> None:
        self._posicao_salva.pop(icao, None)

    def limpar_antigos(self, dias: int) -> None:
        limite = time.time() - dias * 86400
        self._banco.executar("DELETE FROM avioes_posicoes WHERE instante < ?", (limite,))
        self._banco.executar("DELETE FROM avioes_vistos WHERE ultimo < ?", (limite,))

    # ================================================================ alcance
    def alcance(self) -> list[dict[str, Any]]:
        linhas = {r["setor"]: r for r in self._banco.consultar("SELECT * FROM avioes_alcance")}
        return [
            linhas.get(s, {"setor": s, "distancia_km": 0.0, "icao": None, "instante": None})
            for s in range(SETORES)
        ]

    def gravar_alcance(self, setor: int, distancia_km: float, icao: str) -> None:
        self._banco.executar(
            """
            INSERT INTO avioes_alcance (setor, distancia_km, icao, instante) VALUES (?, ?, ?, ?)
            ON CONFLICT (setor) DO UPDATE SET distancia_km = excluded.distancia_km,
                icao = excluded.icao, instante = excluded.instante
            WHERE excluded.distancia_km > avioes_alcance.distancia_km
            """,
            (setor, distancia_km, icao, time.time()),
        )

    def zerar_alcance(self) -> None:
        self._banco.executar("DELETE FROM avioes_alcance")

    # ================================================================ consultas
    def vistos(self, horas: float = 24.0, limite: int = 2000) -> list[dict[str, Any]]:
        desde = time.time() - horas * 3600
        return self._banco.consultar(
            """
            SELECT icao, MIN(primeiro) AS primeiro, MAX(ultimo) AS ultimo,
                   MAX(indicativo) AS indicativo, MAX(categoria) AS categoria,
                   MAX(squawk) AS squawk, MAX(pais) AS pais,
                   MAX(altitude_max_ft) AS altitude_max_ft,
                   MAX(distancia_max_km) AS distancia_max_km, SUM(mensagens) AS mensagens
            FROM avioes_vistos WHERE ultimo >= ?
            GROUP BY icao ORDER BY MAX(ultimo) DESC LIMIT ?
            """,
            (desde, limite),
        )

    def posicoes(self, icao: str, desde: float, ate: float) -> list[dict[str, Any]]:
        return self._banco.consultar(
            """
            SELECT instante, lat, lon, altitude_ft, velocidade_kt, rumo FROM avioes_posicoes
            WHERE icao = ? AND instante BETWEEN ? AND ? ORDER BY instante LIMIT 20000
            """,
            (icao.upper(), desde, ate),
        )

    def contagem_por_dia(self, dias: int = 30) -> list[dict[str, Any]]:
        desde = datetime.fromtimestamp(time.time() - dias * 86400).strftime("%Y-%m-%d")
        return self._banco.consultar(
            """
            SELECT dia, COUNT(*) AS avioes, MAX(distancia_max_km) AS distancia_max_km
            FROM avioes_vistos WHERE dia >= ? GROUP BY dia ORDER BY dia
            """,
            (desde,),
        )

    def contagem_por_hora(self, horas: int = 24) -> list[dict[str, Any]]:
        desde = time.time() - horas * 3600
        return self._banco.consultar(
            """
            SELECT CAST(instante / 3600 AS INTEGER) * 3600 AS hora, COUNT(DISTINCT icao) AS avioes
            FROM avioes_posicoes WHERE instante >= ? GROUP BY hora ORDER BY hora
            """,
            (desde,),
        )
