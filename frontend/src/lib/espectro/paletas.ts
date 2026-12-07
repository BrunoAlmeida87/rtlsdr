/** Paletas de cores para a cascata (tabelas de 256 cores RGBA). */

type Parada = [posicao: number, cor: string];

const DEFINICOES: Record<string, { nome: string; paradas: Parada[] }> = {
  classica: {
    nome: 'Clássica',
    paradas: [
      [0, '#000008'],
      [0.15, '#000060'],
      [0.35, '#0050ff'],
      [0.5, '#00d0ff'],
      [0.65, '#20ff40'],
      [0.8, '#ffff00'],
      [0.92, '#ff3000'],
      [1, '#ffffff'],
    ],
  },
  turbo: {
    nome: 'Turbo',
    paradas: [
      [0, '#30123b'],
      [0.1, '#4145ab'],
      [0.2, '#4675ed'],
      [0.3, '#39a2fc'],
      [0.4, '#1bcfd4'],
      [0.5, '#24eca6'],
      [0.6, '#61fc6c'],
      [0.7, '#a4fc3b'],
      [0.8, '#d1e834'],
      [0.88, '#f3c63a'],
      [0.94, '#fe9b2d'],
      [1, '#d93806'],
    ],
  },
  viridis: {
    nome: 'Viridis',
    paradas: [
      [0, '#440154'],
      [0.25, '#3b528b'],
      [0.5, '#21918c'],
      [0.75, '#5ec962'],
      [1, '#fde725'],
    ],
  },
  quente: {
    nome: 'Brasa',
    paradas: [
      [0, '#000004'],
      [0.25, '#420a68'],
      [0.5, '#932667'],
      [0.7, '#dd513a'],
      [0.85, '#fca50a'],
      [1, '#fcffa4'],
    ],
  },
  cinza: {
    nome: 'Cinza',
    paradas: [
      [0, '#000000'],
      [1, '#ffffff'],
    ],
  },
};

export const PALETAS = Object.entries(DEFINICOES).map(([id, d]) => ({ id, nome: d.nome }));

function hexParaRgb(hex: string): [number, number, number] {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

const cache = new Map<string, Uint8Array>();

/** Tabela RGBA de 256 cores (1024 bytes) para a paleta pedida. */
export function tabelaPaleta(id: string): Uint8Array {
  const existente = cache.get(id);
  if (existente) return existente;
  const paradas = (DEFINICOES[id] ?? DEFINICOES.classica).paradas;
  const tabela = new Uint8Array(256 * 4);
  for (let i = 0; i < 256; i++) {
    const t = i / 255;
    let k = 0;
    while (k < paradas.length - 2 && t > paradas[k + 1][0]) k++;
    const [p0, c0] = paradas[k];
    const [p1, c1] = paradas[k + 1];
    const f = p1 > p0 ? Math.min(1, Math.max(0, (t - p0) / (p1 - p0))) : 0;
    const a = hexParaRgb(c0);
    const b = hexParaRgb(c1);
    for (let c = 0; c < 3; c++) tabela[i * 4 + c] = Math.round(a[c] + (b[c] - a[c]) * f);
    tabela[i * 4 + 3] = 255;
  }
  cache.set(id, tabela);
  return tabela;
}

/** Cor CSS de uma posição (0–1) da paleta: usada na legenda. */
export function corCss(id: string, t: number): string {
  const tabela = tabelaPaleta(id);
  const i = Math.round(Math.min(1, Math.max(0, t)) * 255) * 4;
  return `rgb(${tabela[i]}, ${tabela[i + 1]}, ${tabela[i + 2]})`;
}
