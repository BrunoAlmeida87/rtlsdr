/** Formatação de grandezas de aviação, navegação e sensores, em português. */

const NUM = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 0 });
const NUM1 = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });

export const KM_POR_MILHA_NAUTICA = 1.852;
export const M_POR_PE = 0.3048;

export type UnidadesAviacao = 'aviacao' | 'metrico';
export type UnidadesNauticas = 'nautico' | 'metrico';

export function numero(v: number, casas = 0): string {
  if (casas === 0) return NUM.format(v);
  if (casas === 1) return NUM1.format(v);
  return v.toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas });
}

export function altitude(ft: number | null | undefined, u: UnidadesAviacao, noSolo = false): string {
  if (noSolo) return 'No solo';
  if (ft === null || ft === undefined) return '—';
  return u === 'metrico' ? `${numero(ft * M_POR_PE)} m` : `${numero(ft)} ft`;
}

export function velocidadeAviao(kt: number | null | undefined, u: UnidadesAviacao): string {
  if (kt === null || kt === undefined) return '—';
  return u === 'metrico' ? `${numero(kt * KM_POR_MILHA_NAUTICA)} km/h` : `${numero(kt)} kt`;
}

export function velocidadeNavio(kn: number | null | undefined, u: UnidadesNauticas): string {
  if (kn === null || kn === undefined) return '—';
  return u === 'metrico' ? `${numero(kn * KM_POR_MILHA_NAUTICA, 1)} km/h` : `${numero(kn, 1)} nós`;
}

export function distancia(km: number | null | undefined, u: UnidadesAviacao | UnidadesNauticas): string {
  if (km === null || km === undefined) return '—';
  if (u === 'metrico') return km < 10 ? `${numero(km, 1)} km` : `${numero(km)} km`;
  const nm = km / KM_POR_MILHA_NAUTICA;
  return nm < 10 ? `${numero(nm, 1)} NM` : `${numero(nm)} NM`;
}

export function razaoSubida(fpm: number | null | undefined, u: UnidadesAviacao): string {
  if (fpm === null || fpm === undefined) return '—';
  const sinal = fpm > 0 ? '+' : fpm < 0 ? '−' : '';
  const v = Math.abs(fpm);
  return u === 'metrico' ? `${sinal}${numero(v * M_POR_PE / 60, 1)} m/s` : `${sinal}${numero(v)} ft/min`;
}

/** Rumo em graus com o ponto cardeal: "231° SO". */
export function rumo(graus: number | null | undefined): string {
  if (graus === null || graus === undefined) return '—';
  const g = ((Math.round(graus) % 360) + 360) % 360;
  return `${g}° ${pontoCardeal(g)}`;
}

const PONTOS = ['N', 'NE', 'L', 'SE', 'S', 'SO', 'O', 'NO'];

export function pontoCardeal(graus: number): string {
  const i = Math.round((((graus % 360) + 360) % 360) / 45) % 8;
  return PONTOS[i];
}

/** "agora", "12 s", "3 min", "2 h", "5 d". */
export function ha(segundos: number | null | undefined): string {
  if (segundos === null || segundos === undefined) return '—';
  if (segundos < 2) return 'agora';
  if (segundos < 60) return `${Math.round(segundos)} s`;
  if (segundos < 3600) return `${Math.round(segundos / 60)} min`;
  if (segundos < 86400) return `${Math.round(segundos / 3600)} h`;
  return `${Math.round(segundos / 86400)} d`;
}

/** Duração legível: "1 h 05 min", "12 min", "40 s". */
export function duracao(segundos: number): string {
  const s = Math.max(0, Math.round(segundos));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (h > 0) return `${h} h ${String(m).padStart(2, '0')} min`;
  if (m > 0) return `${m} min`;
  return `${s} s`;
}

export function dataHora(instante: number | null | undefined, comSegundos = false): string {
  if (!instante) return '—';
  return new Date(instante * 1000).toLocaleString('pt-BR', {
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: comSegundos ? '2-digit' : undefined,
  });
}

export function hora(instante: number): string {
  return new Date(instante * 1000).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
}

export function bytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${numero(n / 1024)} KB`;
  return `${numero(n / (1024 * 1024), 1)} MB`;
}

/** Coordenadas em graus decimais: "23,5505° S  46,6333° O". */
export function coordenadas(lat: number | null, lon: number | null): string {
  if (lat === null || lon === null) return '—';
  const la = `${numero(Math.abs(lat), 4)}° ${lat < 0 ? 'S' : 'N'}`;
  const lo = `${numero(Math.abs(lon), 4)}° ${lon < 0 ? 'O' : 'L'}`;
  return `${la}  ${lo}`;
}

// ================================================================ sensores (rtl_433)
interface DefinicaoMedida {
  nome: string;
  unidade: string;
  casas: number;
}

/** Nomes em português das medidas mais comuns do rtl_433. */
export const MEDIDAS: Record<string, DefinicaoMedida> = {
  temperature_C: { nome: 'Temperatura', unidade: '°C', casas: 1 },
  temperature_F: { nome: 'Temperatura (°F)', unidade: '°F', casas: 1 },
  temperature_2_C: { nome: 'Temperatura 2', unidade: '°C', casas: 1 },
  temperature_1_C: { nome: 'Temperatura 1', unidade: '°C', casas: 1 },
  humidity: { nome: 'Umidade', unidade: '%', casas: 0 },
  humidity_2: { nome: 'Umidade 2', unidade: '%', casas: 0 },
  pressure_hPa: { nome: 'Pressão', unidade: 'hPa', casas: 1 },
  pressure_kPa: { nome: 'Pressão', unidade: 'kPa', casas: 1 },
  pressure_PSI: { nome: 'Pressão', unidade: 'psi', casas: 1 },
  wind_avg_km_h: { nome: 'Vento médio', unidade: 'km/h', casas: 1 },
  wind_max_km_h: { nome: 'Rajada', unidade: 'km/h', casas: 1 },
  wind_avg_m_s: { nome: 'Vento médio', unidade: 'm/s', casas: 1 },
  wind_max_m_s: { nome: 'Rajada', unidade: 'm/s', casas: 1 },
  wind_dir_deg: { nome: 'Direção do vento', unidade: '°', casas: 0 },
  rain_mm: { nome: 'Chuva acumulada', unidade: 'mm', casas: 1 },
  rain_rate_mm_h: { nome: 'Intensidade da chuva', unidade: 'mm/h', casas: 1 },
  light_lux: { nome: 'Luminosidade', unidade: 'lux', casas: 0 },
  uv: { nome: 'Índice UV', unidade: '', casas: 1 },
  uvi: { nome: 'Índice UV', unidade: '', casas: 1 },
  moisture: { nome: 'Umidade do solo', unidade: '%', casas: 0 },
  battery_ok: { nome: 'Bateria', unidade: '', casas: 0 },
  battery_V: { nome: 'Bateria', unidade: 'V', casas: 2 },
  battery_mV: { nome: 'Bateria', unidade: 'mV', casas: 0 },
  power_W: { nome: 'Potência', unidade: 'W', casas: 0 },
  energy_kWh: { nome: 'Energia', unidade: 'kWh', casas: 2 },
  current_A: { nome: 'Corrente', unidade: 'A', casas: 2 },
  voltage_V: { nome: 'Tensão', unidade: 'V', casas: 1 },
  depth_cm: { nome: 'Profundidade', unidade: 'cm', casas: 0 },
  co2_ppm: { nome: 'CO₂', unidade: 'ppm', casas: 0 },
  storm_dist_km: { nome: 'Distância da tempestade', unidade: 'km', casas: 0 },
  strike_count: { nome: 'Descargas', unidade: '', casas: 0 },
  // Qualidade da recepção (gravada junto com as leituras).
  rssi: { nome: 'Sinal (RSSI)', unidade: 'dB', casas: 1 },
  snr: { nome: 'Sinal/ruído (SNR)', unidade: 'dB', casas: 1 },
};

/** Medidas que não fazem sentido em gráfico (identificadores, contadores de canal...). */
const SEM_GRAFICO = new Set(['battery_ok', 'wind_dir_deg']);

export function definicaoMedida(chave: string): DefinicaoMedida {
  const conhecida = MEDIDAS[chave];
  if (conhecida) return conhecida;
  // Chave desconhecida: deduz a unidade pelo sufixo (ex.: "pressure_kPa").
  const partes = chave.split('_');
  const sufixo = partes.length > 1 ? partes[partes.length - 1] : '';
  const unidades: Record<string, string> = { C: '°C', F: '°F', V: 'V', W: 'W', A: 'A', mm: 'mm', km: 'km', dB: 'dB' };
  const unidade = unidades[sufixo] ?? '';
  const nome = (unidade ? partes.slice(0, -1) : partes).join(' ');
  return { nome: nome.charAt(0).toUpperCase() + nome.slice(1), unidade, casas: 1 };
}

export function formatarMedida(chave: string, valor: number): string {
  if (chave === 'battery_ok') return valor >= 1 ? 'OK' : 'Fraca';
  const d = definicaoMedida(chave);
  const texto = numero(valor, Number.isInteger(valor) && d.casas > 0 ? 0 : d.casas);
  return d.unidade ? `${texto} ${d.unidade}` : texto;
}

export function medidaTemGrafico(chave: string): boolean {
  return !SEM_GRAFICO.has(chave);
}

/** Campos que o rtl_433 marca como incertos ("maybe_...") ou de diagnóstico ficam fora dos cartões. */
export function medidaNoCartao(chave: string): boolean {
  return !chave.startsWith('maybe_') && !['battery_ok', 'temperature_F', 'rssi', 'snr', 'noise'].includes(chave);
}

/** Ordem de exibição: as medidas conhecidas primeiro, na ordem da tabela acima. */
export function ordenarMedidas(chaves: string[]): string[] {
  const ordem = Object.keys(MEDIDAS);
  return [...chaves].sort((a, b) => {
    const ia = ordem.indexOf(a);
    const ib = ordem.indexOf(b);
    if (ia >= 0 && ib >= 0) return ia - ib;
    if (ia >= 0) return -1;
    if (ib >= 0) return 1;
    return a.localeCompare(b);
  });
}
