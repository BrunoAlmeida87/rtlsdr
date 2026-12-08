/** Escalas e marcas de eixo dos gráficos em SVG. */

/** Marcas "redondas" de 1, 2, 2,5 ou 5 × 10ⁿ cobrindo [min, max]. */
export function marcasEixo(min: number, max: number, alvo = 4): number[] {
  if (!Number.isFinite(min) || !Number.isFinite(max)) return [];
  if (min === max) {
    const folga = Math.abs(min) * 0.1 || 1;
    min -= folga;
    max += folga;
  }
  const bruto = (max - min) / alvo;
  const base = 10 ** Math.floor(Math.log10(bruto));
  const passo = [1, 2, 2.5, 5, 10].map((m) => m * base).find((p) => p >= bruto) ?? 10 * base;
  const inicio = Math.floor(min / passo) * passo;
  const fim = Math.ceil(max / passo) * passo;
  const marcas: number[] = [];
  for (let v = inicio; v <= fim + passo / 2; v += passo) marcas.push(Number(v.toFixed(10)));
  return marcas;
}

const MIN = 60;
const HORA = 3600;
const DIA = 86400;

/** Marcas de tempo (instantes Unix em segundos) alinhadas ao relógio local. */
export function marcasTempo(inicio: number, fim: number, alvo = 5): { instante: number; rotulo: string }[] {
  const duracao = fim - inicio;
  if (duracao <= 0) return [];
  const passos = [5 * MIN, 10 * MIN, 15 * MIN, 30 * MIN, HORA, 2 * HORA, 3 * HORA, 6 * HORA, 12 * HORA, DIA, 2 * DIA, 7 * DIA];
  const passo = passos.find((p) => duracao / p <= alvo) ?? 7 * DIA;
  const fuso = new Date(inicio * 1000).getTimezoneOffset() * 60;
  let t = Math.ceil((inicio - fuso) / passo) * passo + fuso;
  const saida: { instante: number; rotulo: string }[] = [];
  for (; t <= fim; t += passo) {
    const d = new Date(t * 1000);
    const rotulo =
      passo >= DIA
        ? d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' })
        : d.getHours() === 0 && d.getMinutes() === 0 && duracao > 12 * HORA
          ? d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' })
          : d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
    saida.push({ instante: t, rotulo });
  }
  return saida;
}

/** Índice do ponto mais próximo de `x` numa lista ordenada (busca binária). */
export function maisProximo(lista: number[], x: number): number {
  if (lista.length === 0) return -1;
  let a = 0;
  let b = lista.length - 1;
  while (b - a > 1) {
    const m = (a + b) >> 1;
    if (lista[m] < x) a = m;
    else b = m;
  }
  return Math.abs(lista[a] - x) <= Math.abs(lista[b] - x) ? a : b;
}

/**
 * Quebra a série onde falta dado: um intervalo maior que `fator` × a mediana dos
 * intervalos (no mínimo `minimo` segundos) vira uma lacuna no traço.
 */
export function segmentar(tempos: number[], fator = 5, minimo = 600): number[][] {
  if (tempos.length === 0) return [];
  const intervalos = tempos.slice(1).map((t, i) => t - tempos[i]);
  const ordenados = [...intervalos].sort((x, y) => x - y);
  const mediana = ordenados.length ? ordenados[Math.floor(ordenados.length / 2)] : 0;
  const limite = Math.max(minimo, mediana * fator);
  const trechos: number[][] = [[0]];
  for (let i = 1; i < tempos.length; i++) {
    if (tempos[i] - tempos[i - 1] > limite) trechos.push([]);
    trechos[trechos.length - 1].push(i);
  }
  return trechos;
}
