import { describe, expect, it } from 'vitest';
import {
  altitude,
  coordenadas,
  definicaoMedida,
  distancia,
  duracao,
  formatarMedida,
  ha,
  medidaNoCartao,
  ordenarMedidas,
  pontoCardeal,
  razaoSubida,
  rumo,
  velocidadeAviao,
  velocidadeNavio,
} from './unidades';

// Intl usa espaço normal ou fino dependendo da versão; normaliza para comparar.
const n = (s: string) => s.replace(/\s/g, ' ');

describe('aviação', () => {
  it('altitude em pés ou metros, e no solo', () => {
    expect(n(altitude(35000, 'aviacao'))).toBe('35.000 ft');
    expect(n(altitude(10000, 'metrico'))).toBe('3.048 m');
    expect(altitude(null, 'aviacao')).toBe('—');
    expect(altitude(1200, 'aviacao', true)).toBe('No solo');
  });

  it('velocidade, distância e razão de subida', () => {
    expect(n(velocidadeAviao(450, 'aviacao'))).toBe('450 kt');
    expect(n(velocidadeAviao(100, 'metrico'))).toBe('185 km/h');
    expect(n(distancia(18.52, 'aviacao'))).toBe('10 NM');
    expect(n(distancia(9.26, 'aviacao'))).toBe('5,0 NM');
    expect(n(distancia(123.4, 'metrico'))).toBe('123 km');
    expect(n(razaoSubida(-1500, 'aviacao'))).toBe('−1.500 ft/min');
    expect(n(razaoSubida(1000, 'metrico'))).toBe('+5,1 m/s');
    expect(razaoSubida(null, 'aviacao')).toBe('—');
  });

  it('rumo com ponto cardeal em português', () => {
    expect(rumo(0)).toBe('0° N');
    expect(rumo(90)).toBe('90° L');
    expect(rumo(225)).toBe('225° SO');
    expect(rumo(359.6)).toBe('0° N');
    expect(rumo(-90)).toBe('270° O');
    expect(pontoCardeal(315)).toBe('NO');
  });
});

describe('navegação', () => {
  it('velocidade em nós ou km/h', () => {
    expect(n(velocidadeNavio(12.34, 'nautico'))).toBe('12,3 nós');
    expect(n(velocidadeNavio(10, 'metrico'))).toBe('18,5 km/h');
    expect(velocidadeNavio(null, 'nautico')).toBe('—');
  });

  it('coordenadas com hemisférios em português', () => {
    expect(n(coordenadas(-23.5505, -46.6333))).toBe('23,5505° S  46,6333° O');
    expect(n(coordenadas(40.7, 2.1))).toBe('40,7000° N  2,1000° L');
    expect(coordenadas(null, 1)).toBe('—');
  });
});

describe('tempo', () => {
  it.each([
    [0.5, 'agora'],
    [12, '12 s'],
    [150, '3 min'],
    [7200, '2 h'],
    [3 * 86400, '3 d'],
  ])('há %d s → %s', (s, texto) => {
    expect(ha(s)).toBe(texto);
  });

  it('duração', () => {
    expect(duracao(40)).toBe('40 s');
    expect(duracao(720)).toBe('12 min');
    expect(duracao(3900)).toBe('1 h 05 min');
  });
});

describe('medidas do rtl_433', () => {
  it('nomes e unidades conhecidos', () => {
    expect(definicaoMedida('temperature_C')).toMatchObject({ nome: 'Temperatura', unidade: '°C' });
    expect(n(formatarMedida('temperature_C', 23.45))).toBe('23,5 °C');
    expect(n(formatarMedida('temperature_C', 17))).toBe('17 °C');
    expect(n(formatarMedida('humidity', 62))).toBe('62 %');
    expect(n(formatarMedida('pressure_kPa', 230.5))).toBe('230,5 kPa');
    expect(formatarMedida('battery_ok', 1)).toBe('OK');
    expect(formatarMedida('battery_ok', 0)).toBe('Fraca');
  });

  it('deduz a unidade de chaves desconhecidas pelo sufixo', () => {
    expect(definicaoMedida('water_temp_C')).toMatchObject({ nome: 'Water temp', unidade: '°C' });
    expect(definicaoMedida('counter')).toMatchObject({ nome: 'Counter', unidade: '' });
  });

  it('ordem: conhecidas primeiro, na ordem da tabela', () => {
    expect(ordenarMedidas(['zeta', 'humidity', 'temperature_C', 'alfa'])).toEqual(['temperature_C', 'humidity', 'alfa', 'zeta']);
  });

  it('campos incertos e de diagnóstico ficam fora dos cartões', () => {
    expect(medidaNoCartao('maybe_battery')).toBe(false);
    expect(medidaNoCartao('rssi')).toBe(false);
    expect(medidaNoCartao('temperature_C')).toBe(true);
  });
});
