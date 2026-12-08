"""Mensagens Mode S / ADS-B (1090 MHz): CRC, campos e posição CPR.

Referências: ICAO Anexo 10 vol. IV, DO-260B, e o livro aberto
"The 1090 Megahertz Riddle" (Junzi Sun), de onde vêm os vetores de teste.

Formatos tratados (DF = downlink format):
- 17/18: ADS-B (identificação, posição no ar e no solo, velocidade, estado/emergência);
- 11: resposta "all-call" (só o endereço — mostra que o avião está ali);
- 0/16, 4/20: altitude; 5/21: código transponder (squawk); 20/21 com BDS 2,0 (indicativo).
Nas respostas 0/4/5/16/20/21 o endereço vem misturado com a paridade (AP):
só são aceitas para aviões já vistos com CRC válido (evita lixo).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

POLINOMIO = 0x1FFF409  # x^24 + x^23 + ... (gerador do CRC Mode S)
CARACTERES = "#ABCDEFGHIJKLMNOPQRSTUVWXYZ##### ###############0123456789######"
DF_LONGOS = {16, 17, 18, 19, 20, 21, 22, 24}
DF_CONHECIDOS = {0, 4, 5, 11, 16, 17, 18, 20, 21}

CATEGORIAS_A = {
    1: "Leve (< 7 t)",
    2: "Pequeno (7–34 t)",
    3: "Grande (34–136 t)",
    4: "Grande com esteira forte (B757)",
    5: "Pesado (> 136 t)",
    6: "Alto desempenho",
    7: "Helicóptero",
}
CATEGORIAS_B = {
    1: "Planador",
    2: "Balão / dirigível",
    3: "Paraquedista",
    4: "Ultraleve / asa-delta",
    6: "Drone",
    7: "Veículo espacial",
}
CATEGORIAS_C = {1: "Veículo de emergência (solo)", 2: "Veículo de serviço (solo)", 3: "Obstáculo"}
EMERGENCIAS = {
    1: "emergência geral",
    2: "emergência médica",
    3: "pane de combustível",
    4: "falha de comunicação",
    5: "interferência ilícita",
    6: "combustível mínimo",
    7: "aeronave abatida",
}
SQUAWKS_ESPECIAIS = {
    "7500": "interferência ilícita",
    "7600": "falha de comunicação",
    "7700": "emergência",
}


# ==================================================================== CRC
def crc(dados: int, nbits: int) -> int:
    """CRC Mode S (24 bits) dos ``nbits`` de ``dados`` (bit mais significativo primeiro)."""
    r = dados << 24
    for i in range(nbits + 23, 23, -1):
        if (r >> i) & 1:
            r ^= POLINOMIO << (i - 24)
    return r & 0xFFFFFF


def _matriz_sindrome(nbits: int) -> np.ndarray:
    """H (nbits × 24): síndrome = bits @ H (mod 2). Zero = mensagem íntegra."""
    h = np.zeros((nbits, 24), dtype=np.uint8)
    for i in range(nbits):
        if i < nbits - 24:
            valor = crc(1 << (nbits - 25 - i), nbits - 24)
        else:
            valor = 1 << (nbits - 1 - i)
        for b in range(24):
            h[i, b] = (valor >> (23 - b)) & 1
    return h


H112 = _matriz_sindrome(112)
H56 = _matriz_sindrome(56)
PESOS24 = (1 << np.arange(23, -1, -1)).astype(np.int64)


def _tabela_erro_unico(h: np.ndarray) -> dict[int, int]:
    tabela = {}
    for i in range(h.shape[0]):
        tabela[int(h[i] @ PESOS24)] = i
    return tabela


# Síndrome → bit com erro (só para DF17/18; os primeiros 5 bits, o DF, não são corrigidos).
ERRO_UNICO_112 = {s: i for s, i in _tabela_erro_unico(H112).items() if i >= 5}


def sindromes(bits: np.ndarray) -> np.ndarray:
    """Síndromes de várias mensagens de mesmo tamanho (linhas de 0/1)."""
    h = H112 if bits.shape[1] == 112 else H56
    return ((bits.astype(np.int32) @ h) & 1).astype(np.int64) @ PESOS24


def sindrome(mensagem: bytes) -> int:
    nbits = len(mensagem) * 8
    valor = int.from_bytes(mensagem, "big")
    return crc(valor >> 24, nbits - 24) ^ (valor & 0xFFFFFF)


def corrigir_erro_unico(mensagem: bytes) -> bytes | None:
    """Corrige um bit errado em DF17/18 (mensagens longas), se der."""
    if len(mensagem) != 14:
        return None
    pos = ERRO_UNICO_112.get(sindrome(mensagem))
    if pos is None:
        return None
    corrigida = bytearray(mensagem)
    corrigida[pos // 8] ^= 0x80 >> (pos % 8)
    return bytes(corrigida)


def tamanho_por_df(df: int) -> int:
    """Tamanho da mensagem em bytes pelo DF (5 primeiros bits)."""
    return 14 if df in DF_LONGOS else 7


# ==================================================================== campos
def _bits(valor: int, total: int, inicio: int, tamanho: int) -> int:
    """Bits ``inicio..inicio+tamanho-1`` (1 = primeiro bit da mensagem)."""
    return (valor >> (total - (inicio - 1) - tamanho)) & ((1 << tamanho) - 1)


def altitude_ac13(ac: int) -> int | None:
    """Campo de altitude de 13 bits (DF0/4/16/20). Em pés, ou None."""
    if ac == 0:
        return None
    m = (ac >> 6) & 1
    if m:  # metros (raro)
        n = ((ac >> 7) << 6) | (ac & 0x3F)
        return int(round(n * 3.28084))
    q = (ac >> 4) & 1
    if q:
        n = ((ac >> 7) << 5) | (((ac >> 5) & 1) << 4) | (ac & 0xF)
        return n * 25 - 1000
    return altitude_gillham(ac)


def altitude_ac12(ac: int) -> int | None:
    """Campo de altitude de 12 bits das mensagens de posição (DF17)."""
    if ac == 0:
        return None
    q = (ac >> 4) & 1
    if q:
        n = ((ac >> 5) << 4) | (ac & 0xF)
        return n * 25 - 1000
    # Converte para o formato de 13 bits (insere o bit M = 0) e usa Gillham.
    return altitude_gillham(((ac & 0xFC0) << 1) | (ac & 0x3F))


def altitude_gillham(ac13: int) -> int | None:
    """Altitude em código Gillham (passos de 100 pés), de transponders antigos.

    Os 500 pés vêm de D2 D4 A1 A2 A4 B1 B2 B4 e os 100 pés de C1 C2 C4, ambos em
    código Gray (o dos 100 pés é "refletido" quando o dos 500 é ímpar)."""
    if ac13 & 0x10:  # D1 nunca é usado para altitude
        return None
    c1, a1, c2, a2, c4, a4 = ((ac13 >> s) & 1 for s in (12, 11, 10, 9, 8, 7))
    b1, b2, d2, b4, d4 = ((ac13 >> s) & 1 for s in (5, 3, 2, 1, 0))
    if not (c1 or c2 or c4):
        return None
    cem = (7 if c1 else 0) ^ (3 if c2 else 0) ^ (1 if c4 else 0)
    if cem & 5 == 5:
        cem ^= 2
    if cem > 5:
        return None
    quinhentos = 0
    for bit, mascara in (
        (d2, 0xFF),
        (d4, 0x7F),
        (a1, 0x3F),
        (a2, 0x1F),
        (a4, 0x0F),
        (b1, 0x07),
        (b2, 0x03),
        (b4, 0x01),
    ):
        if bit:
            quinhentos ^= mascara
    if quinhentos & 1:
        cem = 6 - cem
    return (quinhentos * 5 + cem - 13) * 100


def squawk_id13(idc: int) -> str:
    """Código transponder (4 dígitos octais) a partir do campo ID de 13 bits."""
    c1, a1, c2, a2, c4, a4 = ((idc >> s) & 1 for s in (12, 11, 10, 9, 8, 7))
    b1, d1, b2, d2, b4, d4 = ((idc >> s) & 1 for s in (5, 4, 3, 2, 1, 0))
    a = a4 * 4 + a2 * 2 + a1
    b = b4 * 4 + b2 * 2 + b1
    c = c4 * 4 + c2 * 2 + c1
    d = d4 * 4 + d2 * 2 + d1
    return f"{a}{b}{c}{d}"


def indicativo(valor48: int) -> str:
    return "".join(CARACTERES[(valor48 >> (42 - 6 * i)) & 0x3F] for i in range(8)).strip("# ")


# ==================================================================== CPR
def nl(lat: float) -> int:
    """Número de zonas de longitude para a latitude (tabela do DO-260B, em forma fechada)."""
    lat = abs(lat)
    if lat < 1e-9:
        return 59
    if abs(lat - 87.0) < 1e-9:
        return 2
    if lat > 87.0:
        return 1
    a = 1.0 - math.cos(math.pi / 30.0)
    b = math.cos(math.radians(lat)) ** 2
    return int(math.floor(2.0 * math.pi / math.acos(1.0 - a / b)))


def _mod(a: float, b: float) -> float:
    return a - b * math.floor(a / b)


def cpr_global(
    lat_par: int, lon_par: int, lat_impar: int, lon_impar: int, mais_recente_impar: bool
) -> tuple[float, float] | None:
    """Posição no ar a partir de um par par/ímpar (até ~10 s de diferença)."""
    escala = float(1 << 17)
    dlat0, dlat1 = 360.0 / 60.0, 360.0 / 59.0
    yz0, xz0 = lat_par / escala, lon_par / escala
    yz1, xz1 = lat_impar / escala, lon_impar / escala
    j = math.floor(59.0 * yz0 - 60.0 * yz1 + 0.5)
    lat0 = dlat0 * (_mod(j, 60) + yz0)
    lat1 = dlat1 * (_mod(j, 59) + yz1)
    if lat0 >= 270.0:
        lat0 -= 360.0
    if lat1 >= 270.0:
        lat1 -= 360.0
    if not (-90 <= lat0 <= 90 and -90 <= lat1 <= 90):
        return None
    if nl(lat0) != nl(lat1):
        return None  # par em zonas diferentes: espera o próximo
    if mais_recente_impar:
        lat, n, xz, i = lat1, nl(lat1), xz1, 1
    else:
        lat, n, xz, i = lat0, nl(lat0), xz0, 0
    ni = max(n - i, 1)
    m = math.floor(xz0 * (n - 1) - xz1 * n + 0.5)
    lon = (360.0 / ni) * (_mod(m, ni) + xz)
    if lon >= 180.0:
        lon -= 360.0
    return lat, lon


def cpr_local(
    lat_cpr: int,
    lon_cpr: int,
    impar: bool,
    ref_lat: float,
    ref_lon: float,
    superficie: bool = False,
) -> tuple[float, float]:
    """Posição a partir de uma mensagem só, perto de uma referência conhecida.

    Válida se o alvo estiver a menos de meia zona da referência (~180 NM no ar,
    ~45 NM no solo)."""
    escala = float(1 << 17)
    i = 1 if impar else 0
    total = 90.0 if superficie else 360.0
    dlat = total / (60.0 - i)
    yz = lat_cpr / escala
    j = math.floor(ref_lat / dlat) + math.floor(0.5 + _mod(ref_lat, dlat) / dlat - yz)
    lat = dlat * (j + yz)
    n = max(nl(lat) - i, 1)
    dlon = total / n
    xz = lon_cpr / escala
    m = math.floor(ref_lon / dlon) + math.floor(0.5 + _mod(ref_lon, dlon) / dlon - xz)
    lon = dlon * (m + xz)
    return lat, ((lon + 180.0) % 360.0) - 180.0


# ==================================================================== mensagens
@dataclass
class Mensagem:
    """Uma mensagem decodificada (só os campos presentes ficam preenchidos)."""

    bruto: bytes
    df: int
    icao: int
    instante: float = 0.0
    nivel_db: float | None = None
    corrigida: bool = False
    tc: int | None = None
    campos: dict[str, Any] = field(default_factory=dict)

    @property
    def icao_hex(self) -> str:
        return f"{self.icao:06X}"


def decodificar(
    bruto: bytes,
    conhecidos: set[int] | frozenset[int] = frozenset(),
    corrigir: bool = True,
) -> Mensagem | None:
    """Decodifica uma mensagem de 7 ou 14 bytes; None se for inválida/desconhecida."""
    if len(bruto) not in (7, 14):
        return None
    df = bruto[0] >> 3
    if df > 24:
        df = 24
    if tamanho_por_df(df) != len(bruto) or df not in DF_CONHECIDOS:
        return None
    nbits = len(bruto) * 8
    sind = sindrome(bruto)
    corrigida = False
    if df in (17, 18):
        if sind != 0:
            if not corrigir:
                return None
            nova = corrigir_erro_unico(bruto)
            if nova is None:
                return None
            bruto, corrigida = nova, True
        icao = int.from_bytes(bruto[1:4], "big")
    elif df == 11:
        if sind & ~0x7F:
            return None
        icao = int.from_bytes(bruto[1:4], "big")
    else:
        icao = sind  # endereço sobreposto à paridade
        if icao not in conhecidos:
            return None
    valor = int.from_bytes(bruto, "big")
    msg = Mensagem(bruto=bruto, df=df, icao=icao, corrigida=corrigida)
    c = msg.campos
    if df in (0, 4, 16, 20):
        c["altitude_ft"] = altitude_ac13(_bits(valor, nbits, 20, 13))
    if df in (4, 5, 20, 21):
        fs = _bits(valor, nbits, 6, 3)
        c["no_solo"] = fs in (1, 3)
        c["alerta"] = fs in (2, 3, 4)
        c["spi"] = fs in (4, 5)
    if df in (5, 21):
        c["squawk"] = squawk_id13(_bits(valor, nbits, 20, 13))
    if df in (20, 21):
        mb = _bits(valor, nbits, 33, 56)
        if (mb >> 48) == 0x20:
            nome = indicativo(mb & ((1 << 48) - 1))
            if nome and "#" not in nome:
                c["indicativo"] = nome
    if df in (11, 17):
        ca = _bits(valor, nbits, 6, 3)
        if ca == 4:
            c["no_solo"] = True
        elif ca == 5:
            c["no_solo"] = False
    if df in (17, 18):
        if df == 18 and _bits(valor, nbits, 6, 3) not in (0, 1, 6):
            return msg  # TIS-B/ADS-R com outro tipo de endereço: só o essencial
        _decodificar_me(msg, _bits(valor, nbits, 33, 56))
    return msg


def _decodificar_me(msg: Mensagem, me: int) -> None:
    tc = me >> 51
    msg.tc = tc
    c = msg.campos

    def b(inicio: int, tamanho: int) -> int:
        return _bits(me, 56, inicio, tamanho)

    if 1 <= tc <= 4:
        cat = b(6, 3)
        tabela = {4: CATEGORIAS_A, 3: CATEGORIAS_B, 2: CATEGORIAS_C}.get(tc, {})
        if cat in tabela:
            c["categoria"] = tabela[cat]
        c["categoria_codigo"] = f"{'DCBA'[tc - 1]}{cat}"
        nome = indicativo(me & ((1 << 48) - 1))
        if nome and "#" not in nome:
            c["indicativo"] = nome
    elif 5 <= tc <= 8:
        c["no_solo"] = True
        mov = b(6, 7)
        velocidade = _velocidade_solo(mov)
        if velocidade is not None:
            c["velocidade_kt"] = velocidade
        if b(13, 1):
            c["rumo"] = round(b(14, 7) * 360.0 / 128.0, 1)
        c["cpr"] = ("solo", b(22, 1), b(23, 17), b(40, 17))
    elif 9 <= tc <= 18 or 20 <= tc <= 22:
        c["no_solo"] = False
        alt = b(9, 12)
        if tc <= 18:
            c["altitude_ft"] = altitude_ac12(alt)
        elif alt:
            c["altitude_gnss_ft"] = int(round(alt * 3.28084))
        c["cpr"] = ("ar", b(22, 1), b(23, 17), b(40, 17))
    elif tc == 19:
        _velocidade(me, c)
    elif tc == 28:
        if b(6, 3) == 1:
            estado = b(9, 3)
            if estado:
                c["emergencia"] = EMERGENCIAS.get(estado, "emergência")
            c["squawk"] = squawk_id13(b(12, 13))


def _velocidade_solo(mov: int) -> float | None:
    if mov == 0 or mov >= 125:
        return None
    if mov == 1:
        return 0.0
    faixas = (
        (2, 8, 0.125, 0.125),
        (9, 12, 1.0, 0.5),
        (13, 38, 2.0, 1.0),
        (39, 93, 15.0, 2.0),
        (94, 108, 70.0, 5.0),
        (109, 123, 100.0, 10.0),
    )
    for ini, fim, base, passo in faixas:
        if ini <= mov <= fim:
            return base + (mov - ini) * passo
    return 175.0


def _velocidade(me: int, c: dict[str, Any]) -> None:
    def b(inicio: int, tamanho: int) -> int:
        return _bits(me, 56, inicio, tamanho)

    st = b(6, 3)
    fator = 4 if st in (2, 4) else 1
    if st in (1, 2):
        vew, vns = b(15, 10), b(26, 10)
        if vew and vns:
            vx = (vew - 1) * fator * (-1 if b(14, 1) else 1)
            vy = (vns - 1) * fator * (-1 if b(25, 1) else 1)
            c["velocidade_kt"] = round(math.hypot(vx, vy), 1)
            c["rumo"] = round((math.degrees(math.atan2(vx, vy)) + 360.0) % 360.0, 1)
    elif st in (3, 4):
        if b(14, 1):
            c["proa"] = round(b(15, 10) * 360.0 / 1024.0, 1)
        vel = b(26, 10)
        if vel:
            c["velocidade_ar_kt"] = (vel - 1) * fator
            c["tipo_velocidade_ar"] = "TAS" if b(25, 1) else "IAS"
    else:
        return
    vr = b(38, 9)
    if vr:
        c["razao_subida_fpm"] = (vr - 1) * 64 * (-1 if b(37, 1) else 1)
