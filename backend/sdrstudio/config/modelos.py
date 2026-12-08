"""Modelos da configuração persistida (validados com Pydantic)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

VERSAO_CONFIG = 1

Modo = Literal["WFM", "NFM", "AM", "USB", "LSB", "CW"]
MODOS: tuple[Modo, ...] = ("WFM", "NFM", "AM", "USB", "LSB", "CW")

# Faixa de sintonia do RTL-SDR Blog V4 (R828D + upconverter de HF embutido).
FREQ_MIN_HZ = 500_000
FREQ_MAX_HZ = 1_766_000_000

# Taxas oferecidas na interface. O RTL2832U aceita 225–300 kS/s e 0,9–3,2 MS/s;
# acima de 2,4 MS/s pode haver perda de amostras dependendo do USB.
TAXAS_AMOSTRAGEM = (
    1_024_000,
    1_200_000,
    1_440_000,
    1_600_000,
    1_800_000,
    1_920_000,
    2_048_000,
    2_400_000,
    2_560_000,
    2_880_000,
    3_200_000,
)
TAXA_PADRAO = 2_400_000

LARGURAS_PADRAO: dict[str, int] = {
    "WFM": 200_000,
    "NFM": 12_500,
    "AM": 10_000,
    "USB": 2_800,
    "LSB": 2_800,
    "CW": 500,
}
LARGURAS_LIMITES: dict[str, tuple[int, int]] = {
    "WFM": (120_000, 250_000),
    "NFM": (3_000, 25_000),
    "AM": (2_000, 20_000),
    "USB": (500, 4_000),
    "LSB": (500, 4_000),
    "CW": (100, 2_000),
}


class _Base(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True)


class ConfigDongle(_Base):
    apelido: str = Field(default="", max_length=60)
    ganho_auto: bool = False
    ganho_db: float = Field(default=29.7, ge=0.0, le=60.0)
    ppm: int = Field(default=0, ge=-200, le=200)
    taxa_amostragem: int = TAXA_PADRAO
    rtl_agc: bool = False


class ConfigLocalizacao(_Base):
    nome: str = Field(default="", max_length=80)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    altitude_m: float = Field(default=0.0, ge=-500.0, le=9000.0)


class ConfigInterface(_Base):
    tema: Literal["escuro", "claro", "sistema"] = "escuro"


class ConfigAcessoRemoto(_Base):
    ativo: bool = False
    senha_hash: str | None = None
    exigir_senha_local: bool = False


class ConfigServidor(_Base):
    porta: int = Field(default=8740, ge=1024, le=65535)
    abrir_navegador: bool = True


class ConfigSimulador(_Base):
    listar: bool = True
    ruido_dbfs: float = Field(default=-35.0, ge=-80.0, le=-10.0)


class ConfigReceptor(_Base):
    dispositivo: str = "auto"
    frequencia_hz: int = Field(default=97_500_000, ge=FREQ_MIN_HZ, le=FREQ_MAX_HZ)
    centro_hz: int = Field(default=97_500_000, ge=FREQ_MIN_HZ, le=FREQ_MAX_HZ)
    modo: Modo = "WFM"
    larguras: dict[str, int] = Field(default_factory=lambda: dict(LARGURAS_PADRAO))
    passo_hz: int = Field(default=100_000, ge=1, le=10_000_000)
    squelch_ativo: bool = False
    squelch_db: float = Field(default=-60.0, ge=-130.0, le=0.0)
    agc: bool = True
    ganho_audio_db: float = Field(default=0.0, ge=-30.0, le=60.0)
    deenfase_us: Literal[0, 50, 75] = 75
    estereo: bool = True
    rds: bool = True
    cw_tom_hz: int = Field(default=700, ge=300, le=1500)
    fft_tamanho: Literal[1024, 2048, 4096, 8192, 16384, 32768, 65536] = 8192
    fft_media: float = Field(default=0.6, ge=0.0, le=0.98)
    paleta: str = Field(default="classica", max_length=30)
    db_min: float = Field(default=-105.0, ge=-160.0, le=0.0)
    db_max: float = Field(default=-25.0, ge=-150.0, le=20.0)


class ConfigDecodificador(_Base):
    """Só pode ser alterada no próprio computador (define o que é executado)."""

    caminho: str = Field(default="", max_length=500)
    argumentos_extras: str = Field(default="", max_length=500)


class ConfigMapa(_Base):
    url_blocos: str = Field(
        default="https://tile.openstreetmap.org/{z}/{x}/{y}.png", max_length=300
    )
    atribuicao: str = Field(
        default='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
        max_length=300,
    )


HOST_RE = r"^[A-Za-z0-9.\-:\[\]]{0,255}$"


class ConfigAvioes(_Base):
    dispositivo: str = "auto"
    fonte: Literal["dongle", "rede"] = "dongle"
    rede_host: str = Field(default="127.0.0.1", max_length=255, pattern=HOST_RE)
    rede_porta: int = Field(default=30005, ge=1, le=65535)
    rede_formato: Literal["beast", "avr", "sbs"] = "beast"
    saida_avr: bool = False
    saida_sbs: bool = False
    saida_beast: bool = False
    porta_avr: int = Field(default=30002, ge=1024, le=65535)
    porta_sbs: int = Field(default=30003, ge=1024, le=65535)
    porta_beast: int = Field(default=30005, ge=1024, le=65535)
    rastro_minutos: int = Field(default=15, ge=1, le=180)
    historico_dias: int = Field(default=7, ge=1, le=365)
    unidades: Literal["aviacao", "metrico"] = "aviacao"


class ConfigNavios(_Base):
    dispositivo: str = "auto"
    rastro_minutos: int = Field(default=120, ge=5, le=1440)
    historico_dias: int = Field(default=30, ge=1, le=365)
    unidades: Literal["nautico", "metrico"] = "nautico"


class ConfigSensores(_Base):
    dispositivo: str = "auto"
    frequencias_mhz: list[float] = Field(
        default_factory=lambda: [433.92], min_length=1, max_length=4
    )
    salto_segundos: int = Field(default=60, ge=10, le=3600)
    taxa_amostragem: Literal[250_000, 1_024_000] = 250_000
    historico_dias: int = Field(default=30, ge=1, le=365)
    esquecer_apos_horas: int = Field(default=24, ge=1, le=720)
    mqtt_ativo: bool = False
    mqtt_host: str = Field(default="", max_length=255, pattern=HOST_RE)
    mqtt_porta: int = Field(default=1883, ge=1, le=65535)
    mqtt_usuario: str = Field(default="", max_length=100, pattern=r"^[^,\s]*$")
    mqtt_senha: str = Field(default="", max_length=200, pattern=r"^[^,\s]*$")
    mqtt_topico: str = Field(default="sdrstudio", max_length=100, pattern=r"^[A-Za-z0-9_\-/]+$")


class Configuracao(_Base):
    versao: int = VERSAO_CONFIG
    dispositivo_padrao: str = "auto"
    dongles: dict[str, ConfigDongle] = Field(default_factory=dict)
    localizacao: ConfigLocalizacao = Field(default_factory=ConfigLocalizacao)
    interface: ConfigInterface = Field(default_factory=ConfigInterface)
    acesso_remoto: ConfigAcessoRemoto = Field(default_factory=ConfigAcessoRemoto)
    servidor: ConfigServidor = Field(default_factory=ConfigServidor)
    simulador: ConfigSimulador = Field(default_factory=ConfigSimulador)
    receptor: ConfigReceptor = Field(default_factory=ConfigReceptor)
    mapa: ConfigMapa = Field(default_factory=ConfigMapa)
    avioes: ConfigAvioes = Field(default_factory=ConfigAvioes)
    navios: ConfigNavios = Field(default_factory=ConfigNavios)
    sensores: ConfigSensores = Field(default_factory=ConfigSensores)
    decodificadores: dict[str, ConfigDecodificador] = Field(default_factory=dict)

    def decodificador(self, id_programa: str) -> ConfigDecodificador:
        return self.decodificadores.get(id_programa) or ConfigDecodificador()

    def dongle(self, id_dispositivo: str) -> ConfigDongle:
        """Configuração de um dongle (valores padrão se ainda não houver)."""
        return self.dongles.get(id_dispositivo) or ConfigDongle()

    def para_interface(self) -> dict:
        """Versão segura para enviar ao navegador (sem o hash da senha)."""
        dados = self.model_dump()
        dados["acesso_remoto"].pop("senha_hash", None)
        dados["acesso_remoto"]["senha_definida"] = self.acesso_remoto.senha_hash is not None
        dados["sensores"]["mqtt_senha_definida"] = bool(self.sensores.mqtt_senha)
        dados["sensores"]["mqtt_senha"] = ""
        return dados
