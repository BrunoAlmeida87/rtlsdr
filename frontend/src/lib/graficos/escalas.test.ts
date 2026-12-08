import { describe, expect, it } from 'vitest';
import { maisProximo, marcasEixo, marcasTempo, segmentar } from './escalas';

describe('marcasEixo', () => {
  it('passos de 1, 2, 2,5 ou 5 que cobrem o intervalo', () => {
    expect(marcasEixo(0, 100, 4)).toEqual([0, 25, 50, 75, 100]);
    expect(marcasEixo(17.3, 24.8, 4)).toEqual([16, 18, 20, 22, 24, 26]);
    expect(marcasEixo(-3.2, 4.1, 4)).toEqual([-4, -2, 0, 2, 4, 6]);
  });

  it('valor único ganha uma folga em volta', () => {
    const m = marcasEixo(20, 20, 4);
    expect(m[0]).toBeLessThan(20);
    expect(m[m.length - 1]).toBeGreaterThan(20);
  });

  it('valores inválidos não geram marcas', () => {
    expect(marcasEixo(NaN, 1)).toEqual([]);
  });
});

describe('marcasTempo', () => {
  it('alinha ao relógio local e respeita a quantidade alvo', () => {
    const inicio = new Date(2026, 11, 8, 9, 7).getTime() / 1000;
    const fim = inicio + 6 * 3600;
    const marcas = marcasTempo(inicio, fim, 6);
    expect(marcas.length).toBeGreaterThanOrEqual(3);
    expect(marcas.length).toBeLessThanOrEqual(7);
    for (const m of marcas) {
      const d = new Date(m.instante * 1000);
      expect(d.getMinutes()).toBe(0);
      expect(m.instante).toBeGreaterThanOrEqual(inicio);
      expect(m.instante).toBeLessThanOrEqual(fim);
    }
  });

  it('períodos longos usam datas', () => {
    const inicio = new Date(2026, 10, 1).getTime() / 1000;
    const marcas = marcasTempo(inicio, inicio + 30 * 86400, 5);
    expect(marcas[0].rotulo).toMatch(/^\d{2}\/\d{2}$/);
  });
});

describe('maisProximo', () => {
  it('busca binária pelo ponto mais próximo', () => {
    const t = [0, 10, 20, 30];
    expect(maisProximo(t, -5)).toBe(0);
    expect(maisProximo(t, 14)).toBe(1);
    expect(maisProximo(t, 16)).toBe(2);
    expect(maisProximo(t, 99)).toBe(3);
    expect(maisProximo([], 1)).toBe(-1);
  });
});

describe('segmentar', () => {
  it('quebra a linha onde faltam leituras', () => {
    const t = [0, 60, 120, 180, 5000, 5060, 5120];
    expect(segmentar(t)).toEqual([[0, 1, 2, 3], [4, 5, 6]]);
  });

  it('série regular fica num trecho só', () => {
    const t = Array.from({ length: 50 }, (_, i) => i * 30);
    expect(segmentar(t)).toHaveLength(1);
  });
});
