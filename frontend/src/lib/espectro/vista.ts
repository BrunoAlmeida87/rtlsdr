/** Matemática da janela visível do espectro (zoom, deslocamento, conversões). */

export interface Vista {
  inicio: number;
  fim: number;
}

export const largura = (v: Vista) => v.fim - v.inicio;
export const centro = (v: Vista) => (v.inicio + v.fim) / 2;

export function freqParaX(f: number, v: Vista, pixels: number): number {
  return ((f - v.inicio) / (v.fim - v.inicio)) * pixels;
}

export function xParaFreq(x: number, v: Vista, pixels: number): number {
  return v.inicio + (x / pixels) * (v.fim - v.inicio);
}

/** Mantém a vista dentro dos limites (a faixa que o dongle está recebendo). */
export function limitarVista(v: Vista, limites: Vista, larguraMin = 1_000): Vista {
  const maxima = largura(limites);
  let l = Math.min(maxima, Math.max(Math.min(larguraMin, maxima), largura(v)));
  let inicio = centro(v) - l / 2;
  if (inicio < limites.inicio) inicio = limites.inicio;
  if (inicio + l > limites.fim) inicio = limites.fim - l;
  if (l >= maxima) {
    inicio = limites.inicio;
    l = maxima;
  }
  return { inicio, fim: inicio + l };
}

/** Zoom mantendo a frequência sob o cursor (`ancora`) no mesmo lugar da tela. */
export function zoomVista(
  v: Vista,
  fator: number,
  ancora: number,
  limites: Vista,
  larguraMin = 1_000,
): Vista {
  const nova = largura(v) / fator;
  const proporcao = (ancora - v.inicio) / largura(v);
  const inicio = ancora - proporcao * nova;
  return limitarVista({ inicio, fim: inicio + nova }, limites, larguraMin);
}

export function deslocarVista(v: Vista, deltaHz: number, limites: Vista): Vista {
  return limitarVista({ inicio: v.inicio + deltaHz, fim: v.fim + deltaHz }, limites, 0);
}

export function vistasIguais(a: Vista, b: Vista, tolerancia = 0.5): boolean {
  return Math.abs(a.inicio - b.inicio) <= tolerancia && Math.abs(a.fim - b.fim) <= tolerancia;
}

/**
 * Reamostra uma linha do espectro de uma faixa de frequências para outra.
 * Ao reduzir, usa o máximo do intervalo (não some com sinais estreitos); fora da faixa de
 * origem, preenche com 0 (piso).
 */
export function reamostrarLinha(
  valores: Uint8Array,
  origem: Vista,
  destino: Vista,
  saida: Uint8Array,
): void {
  const n = valores.length;
  const m = saida.length;
  if (n === 0 || m === 0) return;
  const hzPorOrigem = (origem.fim - origem.inicio) / n;
  const hzPorDestino = (destino.fim - destino.inicio) / m;
  if (vistasIguais(origem, destino, hzPorDestino * 0.01) && n === m) {
    saida.set(valores);
    return;
  }
  for (let j = 0; j < m; j++) {
    const f0 = destino.inicio + j * hzPorDestino;
    const f1 = f0 + hzPorDestino;
    let a = Math.floor((f0 - origem.inicio) / hzPorOrigem);
    let b = Math.ceil((f1 - origem.inicio) / hzPorOrigem);
    if (b <= 0 || a >= n) {
      saida[j] = 0;
      continue;
    }
    a = Math.max(0, a);
    b = Math.min(n, Math.max(b, a + 1));
    let maior = 0;
    for (let k = a; k < b; k++) if (valores[k] > maior) maior = valores[k];
    saida[j] = maior;
  }
}
