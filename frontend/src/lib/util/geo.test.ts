import { describe, expect, it } from 'vitest';
import { aneisAlcance, corAltitude, COR_SOLO, corNavio, destino, distanciaKm, interpolarCores } from './geo';

describe('geometria', () => {
  it('distância entre São Paulo e Rio de Janeiro (~360 km)', () => {
    expect(distanciaKm(-23.5505, -46.6333, -22.9068, -43.1729)).toBeCloseTo(361, 0);
  });

  it('destino e distância são inversos', () => {
    for (const rumo of [0, 45, 133, 270]) {
      const [lat, lon] = destino(-23.55, -46.63, rumo, 150);
      expect(distanciaKm(-23.55, -46.63, lat, lon)).toBeCloseTo(150, 6);
    }
    const [norte] = destino(0, 0, 0, 111.195);
    expect(norte).toBeCloseTo(1, 3);
  });

  it('destino atravessa a linha de data', () => {
    const [, lon] = destino(0, 179.9, 90, 50);
    expect(lon).toBeLessThan(-179);
  });

  it('anéis de alcance redondos', () => {
    expect(aneisAlcance(370, 4)).toEqual([100, 200, 300, 400]);
    expect(aneisAlcance(40, 4)).toEqual([10, 20, 30, 40]);
    expect(aneisAlcance(18, 3)).toEqual([10, 20, 30]);
  });
});

describe('cores', () => {
  it('interpola entre paradas', () => {
    expect(interpolarCores(['#000000', '#ffffff'], 0)).toBe('#000000');
    expect(interpolarCores(['#000000', '#ffffff'], 1)).toBe('#ffffff');
    expect(interpolarCores(['#000000', '#ffffff'], 0.5)).toBe('#808080');
    expect(interpolarCores(['#000000', '#ffffff'], 7)).toBe('#ffffff');
  });

  it('altitude: solo e desconhecida em cinza, escala monotônica em luminosidade', () => {
    expect(corAltitude(null)).toBe(COR_SOLO);
    expect(corAltitude(30000, true)).toBe(COR_SOLO);
    const luminancia = (hex: string) => {
      const v = parseInt(hex.slice(1), 16);
      return 0.2126 * ((v >> 16) & 255) + 0.7152 * ((v >> 8) & 255) + 0.0722 * (v & 255);
    };
    const alturas = [0, 1000, 3000, 8000, 15000, 25000, 35000, 45000];
    const l = alturas.map((a) => luminancia(corAltitude(a)));
    for (let i = 1; i < l.length; i++) expect(l[i]).toBeLessThan(l[i - 1]);
    expect(corAltitude(60000)).toBe(corAltitude(45000));
  });

  it('categorias de navio têm cor e as desconhecidas caem em "outros"', () => {
    expect(corNavio('carga')).toBe('var(--serie-6)');
    expect(corNavio('qualquer-coisa')).toBe(corNavio('outros'));
  });
});
