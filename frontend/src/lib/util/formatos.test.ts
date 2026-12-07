import { describe, expect, it } from 'vitest';
import {
  ajustarAoPasso,
  digitosFrequencia,
  formatarFrequencia,
  formatarLargura,
  interpretarFrequencia,
  passoGrade,
  rotuloGrade,
} from './formatos';

describe('interpretarFrequencia', () => {
  it.each([
    ['97.5', 97_500_000],
    ['97,5', 97_500_000],
    ['97,5 MHz', 97_500_000],
    ['1000k', 1_000_000],
    ['640 kHz', 640_000],
    ['7.150.000', 7_150_000],
    ['7150000', 7_150_000],
    ['1,2G', 1_200_000_000],
    ['144.390,5 khz', 144_390_500],
    ['433,92', 433_920_000],
  ])('%s → %d Hz', (texto, hz) => {
    expect(interpretarFrequencia(texto)).toBe(hz);
  });

  it.each(['', 'abc', '1,2,3', '97.5 xyz', '-5'])('recusa "%s"', (texto) => {
    expect(interpretarFrequencia(texto)).toBeNull();
  });
});

describe('formatação', () => {
  it('frequências em pt-BR', () => {
    expect(formatarFrequencia(97_500_000)).toBe('97,500 MHz');
    expect(formatarFrequencia(640_000)).toBe('640,0 kHz');
    expect(formatarFrequencia(1_200_000_000)).toBe('1,200000 GHz');
  });
  it('larguras', () => {
    expect(formatarLargura(12_500)).toBe('12,5 kHz');
    expect(formatarLargura(200_000)).toBe('200 kHz');
    expect(formatarLargura(500)).toBe('500 Hz');
  });
  it('dígitos do mostrador', () => {
    expect(digitosFrequencia(97_500_000)).toEqual([0, 0, 9, 7, 5, 0, 0, 0, 0, 0]);
  });
  it('ajuste ao passo', () => {
    expect(ajustarAoPasso(97_512_345, 100_000)).toBe(97_500_000);
    expect(ajustarAoPasso(146_856_000, 12_500)).toBe(146_850_000);
  });
  it('grade', () => {
    expect(passoGrade(2_400_000, 10)).toBe(250_000);
    expect(passoGrade(48_000, 8)).toBe(10_000);
    expect(rotuloGrade(97_250_000, 250_000)).toBe('97,25');
    expect(rotuloGrade(97_000_000, 1_000_000)).toBe('97');
  });
});
