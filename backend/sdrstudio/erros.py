"""Catálogo central de erros, com mensagens e dicas em português.

Toda falha que chega à interface passa por :class:`ErroSDR`, que carrega um
código estável (para a interface decidir o que fazer), uma mensagem curta e uma
dica de como resolver.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class _Modelo:
    mensagem: str
    dica: str
    status: int


DICA_ZADIG = (
    "No Windows, instale o driver WinUSB com o Zadig (veja Ajuda › Driver). "
    "Feche outros programas de rádio (SDR#, SDR++, dump1090) que possam estar usando o dongle."
)

CATALOGO: dict[str, _Modelo] = {
    "DONGLE_NAO_ENCONTRADO": _Modelo(
        "Dongle não encontrado.",
        "Verifique o cabo USB e se o driver WinUSB foi instalado com o Zadig (passo a passo em docs/driver-windows.md).",
        404,
    ),
    "DONGLE_OCUPADO": _Modelo(
        "O dongle está em uso por: {consumidor}.",
        "Pare a função que está usando o dongle ou confirme para transferi-lo.",
        409,
    ),
    "DONGLE_RESERVADO": _Modelo(
        "O dongle está reservado para {consumidor} até terminar.",
        "Aguarde o fim da tarefa agendada ou use outro dongle.",
        409,
    ),
    "DONGLE_EM_USO_EXTERNO": _Modelo(
        "O dongle está sendo usado por outro programa.",
        "Feche SDR#, SDR++, dump1090 ou outro programa que esteja com o dongle aberto.",
        409,
    ),
    "DONGLE_ACESSO_NEGADO": _Modelo(
        "Sem permissão para acessar o dongle.",
        DICA_ZADIG,
        403,
    ),
    "DRIVER_USB_INCORRETO": _Modelo(
        "O Windows está usando o driver errado para o dongle.",
        "Instale o driver WinUSB com o Zadig, na interface 'Bulk-In, Interface (Interface 0)' (passo a passo em docs/driver-windows.md).",
        500,
    ),
    "DONGLE_DESCONECTADO": _Modelo(
        "O dongle foi desconectado.",
        "Reconecte o cabo USB; o programa tenta reabrir o dongle automaticamente.",
        503,
    ),
    "DONGLE_FALHA": _Modelo(
        "Falha de comunicação com o dongle ({detalhe}).",
        "Desconecte e reconecte o dongle. Se persistir, teste outra porta USB.",
        500,
    ),
    "DRIVER_NAO_ENCONTRADO": _Modelo(
        "Biblioteca do driver RTL-SDR (rtlsdr.dll / librtlsdr) não encontrada.",
        "No Windows, reinstale o SDR Studio ou execute 'python tools/baixar_driver.py' para "
        "baixar o driver rtl-sdr-blog. No Linux, instale a librtlsdr do rtl-sdr-blog. "
        "Enquanto isso, o modo simulador continua disponível.",
        500,
    ),
    "FREQUENCIA_INVALIDA": _Modelo(
        "Frequência fora da faixa do dongle ({minimo} a {maximo}).",
        "O RTL-SDR Blog V4 recebe de 500 kHz a 1,766 GHz.",
        400,
    ),
    "TAXA_INVALIDA": _Modelo(
        "Taxa de amostragem não suportada: {taxa}.",
        "Escolha uma das taxas da lista; 2,4 MS/s é a mais estável.",
        400,
    ),
    "PARAMETRO_INVALIDO": _Modelo(
        "Valor inválido para {campo}.",
        "Confira o valor informado.",
        400,
    ),
    "RECEPTOR_PARADO": _Modelo(
        "O receptor está parado.",
        "Clique em ▶ para ligar o receptor.",
        409,
    ),
    "NAO_ENCONTRADO": _Modelo(
        "{objeto} não encontrado.",
        "Atualize a página e tente de novo.",
        404,
    ),
    "SENHA_NECESSARIA": _Modelo(
        "É preciso entrar com a senha para acessar pela rede.",
        "Digite a senha definida em Configurações › Acesso remoto.",
        401,
    ),
    "SENHA_INCORRETA": _Modelo(
        "Senha incorreta.",
        "Confira a senha. Ela pode ser trocada no computador, em Configurações › Acesso remoto.",
        401,
    ),
    "SENHA_FRACA": _Modelo(
        "A senha precisa ter pelo menos 8 caracteres.",
        "Use uma senha mais longa.",
        400,
    ),
    "SENHA_NAO_DEFINIDA": _Modelo(
        "Defina uma senha antes de ativar o acesso remoto.",
        "Por segurança, o acesso pela rede só funciona com senha.",
        400,
    ),
    "MUITAS_TENTATIVAS": _Modelo(
        "Muitas tentativas de senha.",
        "Aguarde {segundos} segundos e tente de novo.",
        429,
    ),
    "SOMENTE_LOCAL": _Modelo(
        "Esta ação só pode ser feita no próprio computador.",
        "Abra o SDR Studio no computador onde ele está instalado.",
        403,
    ),
    "ORIGEM_RECUSADA": _Modelo(
        "Acesso recusado: origem não autorizada.",
        "Abra o SDR Studio pelo endereço mostrado no ícone da bandeja.",
        403,
    ),
    "DECODIFICADOR_NAO_ENCONTRADO": _Modelo(
        "{programa} não foi encontrado.",
        "Instale em Configurações › Decodificadores (no Windows o SDR Studio baixa e confere "
        "o arquivo oficial) ou informe onde está o executável.",
        424,
    ),
    "DECODIFICADOR_FALHOU": _Modelo(
        "{programa} parou de funcionar: {detalhe}",
        "Veja o registro do decodificador nesta aba. Se o problema continuar, reinstale o "
        "programa em Configurações › Decodificadores.",
        500,
    ),
    "DECODIFICADOR_EM_USO": _Modelo(
        "Não foi possível substituir {programa}: os arquivos estão em uso.",
        "Pare a aba que usa o {programa} e tente de novo.",
        409,
    ),
    "DOWNLOAD_FALHOU": _Modelo(
        "Não foi possível baixar {programa} ({detalhe}).",
        "Confira a conexão com a internet e tente de novo. Também dá para baixar manualmente "
        "em {url}, extrair numa pasta e informar o caminho em Configurações › Decodificadores.",
        502,
    ),
    "DOWNLOAD_HASH": _Modelo(
        "O arquivo baixado de {programa} não confere com o esperado (SHA-256).",
        "O download pode ter sido corrompido ou alterado e não foi instalado. Tente de novo "
        "mais tarde; se persistir, avise o projeto.",
        502,
    ),
    "INSTALACAO_NAO_SUPORTADA": _Modelo(
        "O download automático de {programa} só existe para Windows 64 bits.",
        "Instale {programa} pelo gerenciador de pacotes ou compile a partir do código-fonte, "
        "e informe o caminho do executável em Configurações › Decodificadores.",
        400,
    ),
    "CONFIRMACAO_NECESSARIA": _Modelo(
        "É preciso confirmar o download.",
        "Leia o que será baixado e confirme na janela de confirmação.",
        400,
    ),
    "CONEXAO_REDE_FALHOU": _Modelo(
        "Não foi possível conectar a {endereco} ({detalhe}).",
        "Confira o endereço e a porta, e se o dump1090/readsb está rodando com a saída de rede "
        "ligada (Beast 30005, AVR 30002 ou SBS 30003).",
        502,
    ),
    "PORTA_EM_USO": _Modelo(
        "A porta {porta} já está em uso.",
        "Feche o programa que usa essa porta (outro dump1090, por exemplo) ou escolha outra.",
        409,
    ),
    "SEM_LOCALIZACAO": _Modelo(
        "A localização da estação não foi definida.",
        "Informe latitude e longitude em Configurações › Estação para ver distâncias e o alcance.",
        400,
    ),
    "CONFIG_INVALIDA": _Modelo(
        "Configuração inválida: {detalhe}.",
        "Corrija o valor indicado.",
        400,
    ),
    "ERRO_INTERNO": _Modelo(
        "Erro interno inesperado.",
        "Veja o arquivo de log (Configurações › Sobre) e, se puder, relate o problema.",
        500,
    ),
}


class ErroSDR(Exception):
    """Erro com código, mensagem e dica em português."""

    def __init__(self, codigo: str, *, detalhe: str | None = None, **params: Any) -> None:
        modelo = CATALOGO.get(codigo, CATALOGO["ERRO_INTERNO"])
        valores = {"detalhe": detalhe or "", **params}
        self.codigo = codigo if codigo in CATALOGO else "ERRO_INTERNO"
        self.mensagem = _formatar(modelo.mensagem, valores)
        self.dica = _formatar(modelo.dica, valores)
        self.status = modelo.status
        self.params = params
        super().__init__(self.mensagem)

    def como_dict(self) -> dict[str, Any]:
        return {"codigo": self.codigo, "mensagem": self.mensagem, "dica": self.dica}


def _formatar(texto: str, valores: dict[str, Any]) -> str:
    try:
        return texto.format(**valores)
    except (KeyError, IndexError, ValueError):
        return texto


# Códigos de erro da libusb (usados pela librtlsdr) → códigos do catálogo.
_LIBUSB_PARA_CODIGO = {
    -3: "DONGLE_ACESSO_NEGADO",  # LIBUSB_ERROR_ACCESS
    -4: "DONGLE_DESCONECTADO",  # LIBUSB_ERROR_NO_DEVICE
    -5: "DONGLE_NAO_ENCONTRADO",  # LIBUSB_ERROR_NOT_FOUND
    -6: "DONGLE_EM_USO_EXTERNO",  # LIBUSB_ERROR_BUSY
    -12: "DRIVER_USB_INCORRETO",  # LIBUSB_ERROR_NOT_SUPPORTED (Windows sem WinUSB)
}


def erro_de_libusb(codigo_libusb: int | None, contexto: str = "") -> ErroSDR:
    """Converte um código de erro da libusb num :class:`ErroSDR` legível."""
    if codigo_libusb is not None and codigo_libusb in _LIBUSB_PARA_CODIGO:
        return ErroSDR(_LIBUSB_PARA_CODIGO[codigo_libusb])
    detalhe = f"código {codigo_libusb}" if codigo_libusb is not None else "erro desconhecido"
    if contexto:
        detalhe = f"{contexto}: {detalhe}"
    return ErroSDR("DONGLE_FALHA", detalhe=detalhe)
