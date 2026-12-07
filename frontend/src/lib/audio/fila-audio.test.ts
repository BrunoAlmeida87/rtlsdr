import { describe, expect, it } from 'vitest';
import { FilaAudio } from './fila-audio';

const rampa = (n: number, inicio = 0) => Float32Array.from({ length: n }, (_, i) => (inicio + i) / 1e5);

describe('FilaAudio', () => {
  it('espera juntar o alvo antes de tocar', () => {
    const fila = new FilaAudio(48_000, 48_000, 100); // alvo 4800 amostras
    const e = new Float32Array(128);
    const d = new Float32Array(128);
    fila.escrever(rampa(1000), rampa(1000));
    fila.ler(e, d);
    expect(Array.from(e).every((v) => v === 0)).toBe(true);
    fila.escrever(rampa(5000, 1000), rampa(5000, 1000));
    fila.ler(e, d);
    expect(e[0]).toBeCloseTo(0, 6);
    expect(e[10]).toBeGreaterThan(0);
  });

  it('entrega as amostras em ordem com taxas iguais (no alvo, sem ajuste)', () => {
    const fila = new FilaAudio(48_000, 48_000, 10); // alvo 480
    fila.escrever(rampa(608), rampa(608));
    const e = new Float32Array(128);
    const d = new Float32Array(128);
    fila.ler(e, d);
    // 608 disponíveis vs. alvo 480: ajuste pequeno (< 0,3 %), leitura quase 1:1
    expect(e[0]).toBeCloseTo(0, 6);
    expect(e[100]).toBeCloseTo(100 / 1e5, 3);
  });

  it('converte 48 kHz para 44,1 kHz consumindo na proporção certa', () => {
    const fila = new FilaAudio(48_000, 44_100, 50);
    fila.escrever(rampa(20_000), rampa(20_000));
    const e = new Float32Array(441);
    const d = new Float32Array(441);
    const antes = fila.disponivel;
    fila.ler(e, d);
    const consumidas = antes - fila.disponivel;
    expect(consumidas).toBeGreaterThanOrEqual(479); // a fração fica para a próxima leitura
    expect(consumidas).toBeLessThanOrEqual(484); // inclui o ajuste de deriva (≤ 0,5 %)
  });

  it('descarta o excesso quando o atraso cresce demais', () => {
    const fila = new FilaAudio(48_000, 48_000, 100);
    for (let i = 0; i < 20; i++) fila.escrever(rampa(4800), rampa(4800));
    expect(fila.atrasoMs).toBeLessThanOrEqual(400);
    expect(fila.descartadas).toBeGreaterThan(0);
  });

  it('subfluxo vira silêncio e volta a encher', () => {
    const fila = new FilaAudio(48_000, 48_000, 10);
    fila.escrever(rampa(500), rampa(500));
    const e = new Float32Array(400);
    const d = new Float32Array(400);
    fila.ler(e, d);
    fila.ler(e, d); // só sobraram ~100
    expect(fila.subfluxos).toBe(1);
    expect(e[399]).toBe(0);
  });
});
