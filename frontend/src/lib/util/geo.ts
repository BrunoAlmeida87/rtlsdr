/** Geometria na esfera e escalas de cor dos mapas. */

const R_TERRA_KM = 6371.0088;
const rad = (g: number) => (g * Math.PI) / 180;
const graus = (r: number) => (r * 180) / Math.PI;

export function distanciaKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const dlat = rad(lat2 - lat1);
  const dlon = rad(lon2 - lon1);
  const a = Math.sin(dlat / 2) ** 2 + Math.cos(rad(lat1)) * Math.cos(rad(lat2)) * Math.sin(dlon / 2) ** 2;
  return 2 * R_TERRA_KM * Math.asin(Math.min(1, Math.sqrt(a)));
}

/** Ponto a `km` de distância no rumo `rumo` (graus a partir do norte). */
export function destino(lat: number, lon: number, rumo: number, km: number): [number, number] {
  const d = km / R_TERRA_KM;
  const t = rad(rumo);
  const f1 = rad(lat);
  const f2 = Math.asin(Math.sin(f1) * Math.cos(d) + Math.cos(f1) * Math.sin(d) * Math.cos(t));
  const l2 = rad(lon) + Math.atan2(Math.sin(t) * Math.sin(d) * Math.cos(f1), Math.cos(d) - Math.sin(f1) * Math.sin(f2));
  return [graus(f2), ((graus(l2) + 540) % 360) - 180];
}

/** Anéis de distância "redondos" para a escala visível (em km). */
export function aneisAlcance(maximoKm: number, quantidade = 4): number[] {
  const passos = [5, 10, 25, 50, 100, 150, 200, 250, 300, 500];
  const alvo = maximoKm / quantidade;
  const passo = passos.find((p) => p >= alvo) ?? 500;
  return Array.from({ length: quantidade }, (_, i) => (i + 1) * passo);
}

// ================================================================ cores
type RGB = [number, number, number];

function hexParaRgb(hex: string): RGB {
  const v = parseInt(hex.slice(1), 16);
  return [(v >> 16) & 255, (v >> 8) & 255, v & 255];
}

function rgbParaHex([r, g, b]: RGB): string {
  return `#${[r, g, b].map((c) => Math.round(c).toString(16).padStart(2, '0')).join('')}`;
}

/** Interpola numa lista de cores igualmente espaçadas (t de 0 a 1). */
export function interpolarCores(paradas: string[], t: number): string {
  const x = Math.min(1, Math.max(0, t)) * (paradas.length - 1);
  const i = Math.min(paradas.length - 2, Math.floor(x));
  const f = x - i;
  const a = hexParaRgb(paradas[i]);
  const b = hexParaRgb(paradas[i + 1]);
  return rgbParaHex([a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f]);
}

/**
 * Escala sequencial de altitude (variação da "plasma", de luminosidade monotônica):
 * baixo = amarelo-alaranjado, alto = roxo-azulado. Funciona com daltonismo e no mapa claro,
 * porque o ícone tem contorno escuro e a altitude também aparece no rótulo e na tabela.
 */
const PLASMA = ['#fcce25', '#f89540', '#e16462', '#b12a90', '#6a00a8', '#2a0593'];
export const ALTITUDE_MAX_FT = 45_000;
export const COR_SOLO = '#8a96a3';

export function corAltitude(ft: number | null | undefined, noSolo = false): string {
  if (noSolo) return COR_SOLO;
  if (ft === null || ft === undefined) return COR_SOLO;
  // Escala com raiz quadrada: diferencia melhor as altitudes baixas (aproximação e subida).
  const t = Math.sqrt(Math.min(ALTITUDE_MAX_FT, Math.max(0, ft)) / ALTITUDE_MAX_FT);
  return interpolarCores(PLASMA, t);
}

/** Paradas da legenda de altitude (pés). */
export const LEGENDA_ALTITUDE = [0, 2_000, 5_000, 10_000, 20_000, 30_000, 40_000];

/** Categorias de navio → variável CSS da série (cores categóricas validadas, ver app.css). */
export const CORES_NAVIO: Record<string, { cor: string; nome: string }> = {
  carga: { cor: 'var(--serie-6)', nome: 'Carga' },
  tanque: { cor: 'var(--serie-8)', nome: 'Navio-tanque' },
  passageiros: { cor: 'var(--serie-1)', nome: 'Passageiros' },
  alta_velocidade: { cor: 'var(--serie-4)', nome: 'Alta velocidade' },
  pesca: { cor: 'var(--serie-2)', nome: 'Pesca' },
  rebocador: { cor: 'var(--serie-3)', nome: 'Rebocador / serviço' },
  servico: { cor: 'var(--serie-3)', nome: 'Rebocador / serviço' },
  recreio: { cor: 'var(--serie-7)', nome: 'Recreio' },
  outros: { cor: 'var(--serie-neutra)', nome: 'Outros / não informado' },
  base: { cor: 'var(--serie-neutra)', nome: 'Estação costeira' },
  auxilio: { cor: 'var(--serie-neutra)', nome: 'Auxílio à navegação' },
  sar: { cor: 'var(--serie-5)', nome: 'Aeronave SAR' },
};

export function corNavio(categoria: string): string {
  return (CORES_NAVIO[categoria] ?? CORES_NAVIO.outros).cor;
}
