/** Tipos das respostas do backend. */

export type Modo = 'WFM' | 'NFM' | 'AM' | 'USB' | 'LSB' | 'CW';
export const MODOS: Modo[] = ['WFM', 'NFM', 'AM', 'USB', 'LSB', 'CW'];

export const LARGURAS_LIMITES: Record<Modo, [number, number]> = {
  WFM: [120_000, 250_000],
  NFM: [3_000, 25_000],
  AM: [2_000, 20_000],
  USB: [500, 4_000],
  LSB: [500, 4_000],
  CW: [100, 2_000],
};

export const LARGURAS_SUGERIDAS: Record<Modo, number[]> = {
  WFM: [150_000, 180_000, 200_000, 250_000],
  NFM: [6_250, 8_330, 10_000, 12_500, 16_000, 25_000],
  AM: [3_000, 5_000, 6_000, 8_000, 10_000, 15_000],
  USB: [1_800, 2_400, 2_800, 3_000, 3_600],
  LSB: [1_800, 2_400, 2_800, 3_000, 3_600],
  CW: [100, 250, 500, 800, 1_000],
};

export interface Sistema {
  nome: string;
  versao: string;
  simulador: boolean;
  plataforma: string;
  local: boolean;
  acesso_remoto: boolean;
  enderecos_rede: string[];
  arquivo_log: string | null;
  pasta_dados: string | null;
  drivers: EstadoDriver[];
  avisos: Aviso[];
}

export interface EstadoDriver {
  tipo: string;
  ok: boolean;
  erro: { codigo: string; mensagem: string; dica?: string | null } | null;
  biblioteca?: string | null;
}

export interface Aviso {
  nivel: 'info' | 'aviso' | 'erro' | 'sucesso';
  mensagem: string;
  dica?: string | null;
  instante?: number;
}

export interface Sessao {
  autenticado: boolean;
  requer_senha: boolean;
  local: boolean;
}

export interface Dispositivo {
  id: string;
  tipo: string;
  nome: string;
  serial: string | null;
  indice: number | null;
  fabricante: string | null;
  produto: string | null;
  acessivel: boolean;
  erro: { codigo: string; mensagem: string; dica?: string | null } | null;
  aberto: boolean;
  transmitindo: boolean;
  consumidor: string | null;
  consumidor_nome: string | null;
  bias_tee: boolean;
  desconectado: boolean;
  tuner: string | null;
  ganhos_db: number[] | null;
  frequencia_hz: number | null;
  taxa_amostragem: number | null;
  ganho_db: number | null;
}

export interface ConfigDongle {
  apelido: string;
  ganho_auto: boolean;
  ganho_db: number;
  ppm: number;
  taxa_amostragem: number;
  rtl_agc: boolean;
}

export interface ListaDispositivos {
  dispositivos: Dispositivo[];
  drivers: EstadoDriver[];
  padrao: string;
  taxas: number[];
  config: Record<string, ConfigDongle>;
}

export interface Configuracao {
  versao: number;
  dispositivo_padrao: string;
  dongles: Record<string, ConfigDongle>;
  localizacao: {
    nome: string;
    latitude: number | null;
    longitude: number | null;
    altitude_m: number;
  };
  interface: { tema: 'escuro' | 'claro' | 'sistema' };
  acesso_remoto: { ativo: boolean; exigir_senha_local: boolean; senha_definida: boolean };
  servidor: { porta: number; abrir_navegador: boolean };
  receptor: {
    paleta: string;
    db_min: number;
    db_max: number;
    [chave: string]: unknown;
  };
  [chave: string]: unknown;
}

export interface Banda {
  id: string;
  nome: string;
  inicio_hz: number;
  fim_hz: number;
  frequencia_hz: number;
  modo: Modo;
  passo_hz: number;
}

export interface Memoria {
  id: number;
  nome: string;
  frequencia_hz: number;
  modo: Modo;
  largura_hz: number;
  grupo: string;
  favorito: boolean;
  criado_em: string;
}

export interface EstadoRDS {
  sincronizado: boolean;
  pi: string | null;
  ps: string | null;
  rt: string | null;
  pty: number | null;
  pty_nome: string | null;
  tp: boolean | null;
  ta: boolean | null;
  ct: string | null;
  qualidade: number;
}

export type SituacaoReceptor = 'parado' | 'iniciando' | 'rodando' | 'aguardando';

export interface EstadoReceptor {
  tipo: 'estado';
  estado: SituacaoReceptor;
  mensagem: string | null;
  vfo_hz: number;
  centro_hz: number;
  taxa: number;
  passo_hz: number;
  larguras: Record<Modo, number>;
  fft_tamanho: number;
  fft_media: number;
  db_piso: number;
  db_passo: number;
  dispositivo: { id: string; nome: string; ganho_db: number | null } | null;
  modo: Modo;
  largura_hz: number;
  squelch_ativo: boolean;
  squelch_db: number;
  agc: boolean;
  ganho_audio_db: number;
  deenfase_us: number;
  estereo: boolean;
  rds: boolean;
  cw_tom_hz: number;
}

export interface MedicaoReceptor {
  tipo: 'medicao';
  nivel_db: number;
  squelch_aberto: boolean;
  estereo: boolean;
  rds: EstadoRDS | null;
  perdas: number;
  perdas_novas: number;
}

/** Ganhos do tuner R828D (RTL-SDR Blog V4), em dB. */
export const GANHOS_R828D = [
  0, 0.9, 1.4, 2.7, 3.7, 7.7, 8.7, 12.5, 14.4, 15.7, 16.6, 19.7, 20.7, 22.9, 25.4, 28.0, 29.7,
  32.8, 33.8, 36.4, 37.2, 38.6, 40.2, 42.1, 43.4, 43.9, 44.5, 48.0, 49.6,
];
