import { describe, expect, it } from 'vitest';
import { deslocarVista, freqParaX, reamostrarLinha, xParaFreq, zoomVista } from './vista';

const limites = { inicio: 96.3e6, fim: 98.7e6 };

describe('vista', () => {
  it('converte pixel ↔ frequência', () => {
    expect(freqParaX(97.5e6, limites, 1000)).toBeCloseTo(500);
    expect(xParaFreq(250, limites, 1000)).toBeCloseTo(96.9e6);
  });

  it('zoom mantém a âncora no lugar', () => {
    const ancora = 97.0e6;
    const antes = freqParaX(ancora, limites, 1000);
    const v = zoomVista(limites, 4, ancora, limites);
    expect(v.fim - v.inicio).toBeCloseTo(600_000);
    expect(freqParaX(ancora, v, 1000)).toBeCloseTo(antes);
  });

  it('não sai dos limites nem passa do zoom mínimo/máximo', () => {
    const v = zoomVista(limites, 0.1, 97e6, limites);
    expect(v).toEqual(limites);
    const minima = zoomVista(limites, 1e6, 97e6, limites, 5_000);
    expect(minima.fim - minima.inicio).toBeCloseTo(5_000);
    const pequena = { inicio: 97e6, fim: 97.2e6 };
    const deslocada = deslocarVista(pequena, 10e6, limites);
    expect(deslocada.fim).toBe(limites.fim);
    expect(deslocada.fim - deslocada.inicio).toBeCloseTo(200_000);
  });

  it('reamostrar preserva picos ao reduzir e zera fora da faixa', () => {
    const valores = new Uint8Array(1000);
    valores[503] = 250;
    const saida = new Uint8Array(100);
    reamostrarLinha(valores, { inicio: 0, fim: 1000 }, { inicio: 0, fim: 1000 }, saida);
    expect(Math.max(...saida)).toBe(250);
    const fora = new Uint8Array(10).fill(9);
    reamostrarLinha(valores, { inicio: 0, fim: 1000 }, { inicio: 2000, fim: 3000 }, fora);
    expect(Array.from(fora)).toEqual(new Array(10).fill(0));
    const ampliada = new Uint8Array(100);
    reamostrarLinha(valores, { inicio: 0, fim: 1000 }, { inicio: 500, fim: 510 }, ampliada);
    expect(ampliada[30]).toBe(250);
    expect(ampliada[0]).toBe(0);
  });
});
