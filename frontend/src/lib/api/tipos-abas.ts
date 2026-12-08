/** Tipos das abas da fase 2 (Aviões, Navios, Sensores) e dos decodificadores externos. */

export type SituacaoAba = 'parado' | 'iniciando' | 'rodando' | 'erro';

export interface Posicao {
  lat: number;
  lon: number;
}

export interface EstadoAbaBase {
  tipo: 'estado';
  estado: SituacaoAba;
  mensagem: string | null;
  iniciado_em: number | null;
  dispositivo: { id: string; nome: string } | null;
}

/** Situação do processo externo (AIS-catcher, rtl_433) controlado por uma aba. */
export interface SituacaoProcesso {
  id: string;
  nome: string;
  estado: 'parado' | 'rodando' | 'reiniciando' | 'falhou';
  mensagem: string | null;
  pid: number | null;
  reinicios: number;
  codigo_saida: number | null;
  iniciado_em: number | null;
  comando: string[];
  linhas_dados: number;
  rtl_tcp: {
    porta: number | null;
    conectado: boolean;
    conexoes: number;
    bytes_enviados: number;
    blocos_perdidos: number;
  } | null;
}

export interface LinhaRegistro {
  instante: number;
  fonte: string;
  texto: string;
}

// ================================================================ Aviões
export interface Aviao {
  icao: string;
  indicativo: string | null;
  categoria: string | null;
  squawk: string | null;
  emergencia: string | null;
  altitude_ft: number | null;
  altitude_gnss_ft: number | null;
  velocidade_kt: number | null;
  rumo: number | null;
  proa: number | null;
  velocidade_ar_kt: number | null;
  razao_fpm: number | null;
  no_solo: boolean;
  lat: number | null;
  lon: number | null;
  idade_posicao: number | null;
  distancia_km: number | null;
  rumo_estacao: number | null;
  nivel_db: number | null;
  mensagens: number;
  visto_ha: number;
  primeiro: number;
  adsb: boolean;
  pais: string | null;
}

export interface EstatisticasAvioes {
  avioes: number;
  com_posicao: number;
  mensagens_total: number;
  mensagens_por_segundo: number;
  mais_distante_km: number | null;
}

export interface EstadoAvioes extends EstadoAbaBase {
  fonte: 'dongle' | 'rede';
  rede: {
    host: string;
    porta: number;
    formato: 'beast' | 'avr' | 'sbs';
    conectada: boolean;
    erro: string | null;
  };
  saidas: Record<string, { porta: number; clientes: number; endereco: string }>;
  estacao: Posicao | null;
  estatisticas: EstatisticasAvioes;
}

/** [lat, lon, altitude_ft] */
export type PontoRastro = [number, number, number | null];

export interface QuadroAvioes {
  tipo: 'avioes';
  instante: number;
  avioes: Aviao[];
  estatisticas: EstatisticasAvioes;
  alcance_sessao: number[];
}

export interface SetorAlcance {
  setor: number;
  distancia_km: number;
  icao: string | null;
  instante: number | null;
}

export interface EstatisticasAvioesHistorico {
  por_dia: { dia: string; avioes: number; distancia_max_km: number | null }[];
  por_hora: { hora: number; avioes: number }[];
  alcance: SetorAlcance[];
  alcance_sessao: number[];
  estacao: Posicao | null;
  agora: EstatisticasAvioes;
}

export interface AviaoVisto {
  icao: string;
  indicativo: string | null;
  primeiro: number;
  ultimo: number;
  mensagens: number;
  altitude_max_ft: number | null;
  distancia_max_km: number | null;
  pais: string | null;
  categoria: string | null;
  squawk: string | null;
}

export interface PosicaoHistorica {
  instante: number;
  lat: number;
  lon: number;
  altitude_ft: number | null;
  velocidade_kt: number | null;
  rumo: number | null;
}

// ================================================================ Navios
export interface Navio {
  mmsi: number;
  classe: string;
  nome: string | null;
  indicativo: string | null;
  imo: number | null;
  tipo: number | null;
  tipo_texto: string;
  categoria: string;
  status: number | null;
  status_texto: string | null;
  destino: string | null;
  eta: string | null;
  calado_m: number | null;
  comprimento_m: number | null;
  boca_m: number | null;
  lat: number | null;
  lon: number | null;
  idade_posicao: number | null;
  velocidade_kn: number | null;
  rumo: number | null;
  proa: number | null;
  altitude_m: number | null;
  distancia_km: number | null;
  rumo_estacao: number | null;
  canal: string | null;
  nivel_db: number | null;
  mensagens: number;
  visto_ha: number;
  primeiro: number;
}

export interface EstatisticasNavios {
  navios: number;
  com_posicao: number;
  mensagens_total: number;
  mensagens_por_minuto: number;
  mais_distante_km: number | null;
}

export interface EstadoNavios extends EstadoAbaBase {
  decodificador: SituacaoProcesso;
  estacao: Posicao | null;
  estatisticas: EstatisticasNavios;
}

export interface QuadroNavios {
  tipo: 'navios';
  instante: number;
  navios: Navio[];
  estatisticas: EstatisticasNavios;
}

// ================================================================ Sensores
export interface Sensor {
  id: string;
  modelo: string;
  identificador: string | null;
  canal: string | null;
  tipo?: string | null;
  apelido?: string | null;
  oculto?: boolean;
  primeiro: number;
  ultimo: number;
  pacotes: number;
  dados: Record<string, unknown>;
  medidas: Record<string, number>;
  rssi: number | null;
  snr: number | null;
  frequencia_mhz?: number | null;
}

export interface EstadoSensores extends EstadoAbaBase {
  decodificador: SituacaoProcesso;
  frequencias_mhz: number[];
  mqtt: { ativo: boolean; host: string };
  pacotes: number;
}

export interface QuadroSensores {
  tipo: 'sensores';
  instante: number;
  recentes: Sensor[];
}

export interface Leitura {
  instante: number;
  [medida: string]: number;
}

// ================================================================ decodificadores
export interface ProgramaExterno {
  id: string;
  nome: string;
  versao: string;
  licenca: string;
  site: string;
  descricao: string;
  abas: string[];
  instrucoes_linux: string;
  pacote: { url: string; sha256: string; tamanho: number } | null;
}

export interface SituacaoDecodificador {
  id: string;
  encontrado: boolean;
  caminho: string | null;
  origem: 'configurado' | 'instalado' | 'sistema' | null;
  versao: string | null;
  versao_esperada: string;
  versao_diferente: boolean;
  erro: string | null;
}

export interface AndamentoInstalacao {
  etapa: 'baixando' | 'conferindo' | 'concluido' | 'erro';
  recebido: number;
  total: number;
  erro: { codigo: string; mensagem: string; dica?: string | null } | null;
}

export interface Decodificador {
  programa: ProgramaExterno;
  situacao: SituacaoDecodificador;
  instalacao: AndamentoInstalacao | null;
  caminho_configurado: string;
  argumentos_extras: string;
  pasta_instalacao: string | null;
  download_disponivel: boolean;
}

export interface ListaDecodificadores {
  plataforma: string;
  download_suportado: boolean;
  decodificadores: Decodificador[];
}

// ================================================================ configuração
export interface ConfigAvioes {
  dispositivo: string;
  fonte: 'dongle' | 'rede';
  rede_host: string;
  rede_porta: number;
  rede_formato: 'beast' | 'avr' | 'sbs';
  saida_avr: boolean;
  saida_sbs: boolean;
  saida_beast: boolean;
  porta_avr: number;
  porta_sbs: number;
  porta_beast: number;
  rastro_minutos: number;
  historico_dias: number;
  unidades: 'aviacao' | 'metrico';
}

export interface ConfigNavios {
  dispositivo: string;
  rastro_minutos: number;
  historico_dias: number;
  unidades: 'nautico' | 'metrico';
}

export interface ConfigSensores {
  dispositivo: string;
  frequencias_mhz: number[];
  salto_segundos: number;
  taxa_amostragem: 250000 | 1024000;
  historico_dias: number;
  esquecer_apos_horas: number;
  mqtt_ativo: boolean;
  mqtt_host: string;
  mqtt_porta: number;
  mqtt_usuario: string;
  mqtt_senha: string;
  mqtt_senha_definida: boolean;
  mqtt_topico: string;
}

export interface ConfigMapa {
  url_blocos: string;
  atribuicao: string;
}

export interface NavioVisto {
  mmsi: number;
  primeiro: number;
  ultimo: number;
  nome: string | null;
  indicativo: string | null;
  imo: number | null;
  tipo: number | null;
  classe: string | null;
  destino: string | null;
  comprimento_m: number | null;
  boca_m: number | null;
  calado_m: number | null;
  mensagens: number;
  lat: number | null;
  lon: number | null;
  distancia_max_km: number | null;
  categoria: string;
  tipo_texto: string;
}

export interface PosicaoNavio {
  instante: number;
  lat: number;
  lon: number;
  velocidade_kn: number | null;
  rumo: number | null;
}
