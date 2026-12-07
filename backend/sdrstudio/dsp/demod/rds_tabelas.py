"""Tabelas e códigos do RDS (IEC 62106), compartilhados pelo decodificador e pelo simulador."""

from __future__ import annotations

POLINOMIO = 0x5B9  # g(x) = x^10 + x^8 + x^7 + x^5 + x^4 + x^3 + 1

# Palavras de deslocamento (offset words) de cada bloco.
OFFSET = {"A": 0x0FC, "B": 0x198, "C": 0x168, "Cp": 0x350, "D": 0x1B4}
# Posição de cada tipo de bloco dentro do grupo.
POSICAO = {"A": 0, "B": 1, "C": 2, "Cp": 2, "D": 3}


def sindrome(mensagem: int, bits: int) -> int:
    """Resto de (mensagem · x^10) dividido por g(x)."""
    reg = 0
    for i in range(bits, 0, -1):
        reg = (reg << 1) | ((mensagem >> (i - 1)) & 1)
        if reg & (1 << 10):
            reg ^= POLINOMIO
    for _ in range(10):
        reg <<= 1
        if reg & (1 << 10):
            reg ^= POLINOMIO
    return reg & 0x3FF


# Síndrome que um bloco válido de cada tipo produz (derivada das palavras de deslocamento).
SINDROME = {tipo: sindrome(off, 26) for tipo, off in OFFSET.items()}


def montar_bloco(dado: int, tipo: str) -> int:
    """Bloco de 26 bits: 16 de dados + 10 de verificação (com o offset do tipo)."""
    dado &= 0xFFFF
    return (dado << 10) | (sindrome(dado, 16) ^ OFFSET[tipo])


# Conjunto de caracteres do RDS (tabela G0 da EBU). 0x20–0x7E ≈ ASCII.
_ALTOS = (
    "áàéèíìóòúùÑÇŞβ¡Ĳ"  # 0x80
    "âäêëîïôöûüñçşğıĳ"  # 0x90
    "ªα©‰Ğěňőπ€£$←↑→↓"  # 0xA0
    "º¹²³±İńűµ¿÷°¼½¾§"  # 0xB0
    "ÁÀÉÈÍÌÓÒÚÙŘČŠŽĐĿ"  # 0xC0
    "ÂÄÊËÎÏÔÖÛÜřčšžđŀ"  # 0xD0
    "ÃÅÆŒŷÝÕØÞŊŔĆŚŹŦð"  # 0xE0
    "ãåæœŵýõøþŋŕćśźŧ "  # 0xF0
)
assert len(_ALTOS) == 128


def caractere(codigo: int) -> str:
    if 0x20 <= codigo <= 0x7E:
        return chr(codigo)
    if codigo >= 0x80:
        return _ALTOS[codigo - 0x80]
    return " "


_INVERSA = {c: 0x80 + i for i, c in enumerate(_ALTOS) if c != " "}


def codificar_texto(texto: str, tamanho: int) -> list[int]:
    """Texto → códigos RDS, completado com espaços até ``tamanho``."""
    codigos = []
    for c in texto[:tamanho]:
        if 0x20 <= ord(c) <= 0x7E:
            codigos.append(ord(c))
        else:
            codigos.append(_INVERSA.get(c, 0x20))
    codigos += [0x20] * (tamanho - len(codigos))
    return codigos


# Tipos de programa (PTY) — tabela RDS (Europa / IEC 62106).
PTY_NOMES = (
    "Sem tipo definido",
    "Notícias",
    "Atualidades",
    "Informação",
    "Esporte",
    "Educação",
    "Teatro",
    "Cultura",
    "Ciência",
    "Variedades",
    "Música pop",
    "Rock",
    "Música leve",
    "Clássica leve",
    "Clássica",
    "Outras músicas",
    "Meteorologia",
    "Finanças",
    "Infantil",
    "Assuntos sociais",
    "Religião",
    "Participação do ouvinte",
    "Viagem",
    "Lazer",
    "Jazz",
    "Country",
    "Música nacional",
    "Antigas",
    "Folclore",
    "Documentário",
    "Teste de alarme",
    "Alarme",
)


def mjd_para_data(mjd: int) -> tuple[int, int, int]:
    """Data juliana modificada → (ano, mês, dia)."""
    yl = int((mjd - 15078.2) / 365.25)
    ml = int((mjd - 14956.1 - int(yl * 365.25)) / 30.6001)
    dia = mjd - 14956 - int(yl * 365.25) - int(ml * 30.6001)
    k = 1 if ml in (14, 15) else 0
    return yl + k + 1900, ml - 1 - k * 12, dia


def data_para_mjd(ano: int, mes: int, dia: int) -> int:
    lv = 1 if mes in (1, 2) else 0
    return 14956 + dia + int((ano - 1900 - lv) * 365.25) + int((mes + 1 + lv * 12) * 30.6001)
