import { describe, expect, it } from 'vitest';
import { decodificarQuadro } from './protocolo';

function espectro(pontos: number, inicio: number, fim: number): ArrayBuffer {
  const buf = new ArrayBuffer(24 + pontos);
  const v = new DataView(buf);
  v.setUint8(0, 1);
  v.setUint16(2, pontos, true);
  v.setUint32(4, 42, true);
  v.setFloat64(8, inicio, true);
  v.setFloat64(16, fim, true);
  new Uint8Array(buf, 24).fill(200);
  return buf;
}

function audio(canais: number, amostras: number[]): ArrayBuffer {
  const quadros = amostras.length / canais;
  const buf = new ArrayBuffer(12 + 2 * amostras.length);
  const v = new DataView(buf);
  v.setUint8(0, 2);
  v.setUint8(1, canais);
  v.setUint32(4, 48_000, true);
  v.setUint32(8, quadros, true);
  amostras.forEach((a, i) => v.setInt16(12 + 2 * i, a, true));
  return buf;
}

describe('decodificarQuadro', () => {
  it('espectro', () => {
    const q = decodificarQuadro(espectro(500, 96.5e6, 98.5e6));
    expect(q?.tipo).toBe('espectro');
    if (q?.tipo !== 'espectro') return;
    expect(q.seq).toBe(42);
    expect(q.inicioHz).toBe(96.5e6);
    expect(q.fimHz).toBe(98.5e6);
    expect(q.valores.length).toBe(500);
    expect(q.valores[499]).toBe(200);
  });

  it('áudio estéreo intercalado', () => {
    const q = decodificarQuadro(audio(2, [16384, -16384, 32767, 0]));
    expect(q?.tipo).toBe('audio');
    if (q?.tipo !== 'audio') return;
    expect(q.taxa).toBe(48_000);
    expect(Array.from(q.esquerdo)).toEqual([0.5, 32767 / 32768]);
    expect(Array.from(q.direito)).toEqual([-0.5, 0]);
  });

  it('áudio mono usa o mesmo canal nos dois lados', () => {
    const q = decodificarQuadro(audio(1, [8192, 8192]));
    if (q?.tipo !== 'audio') throw new Error('esperava áudio');
    expect(q.direito).toBe(q.esquerdo);
  });

  it('recusa quadros truncados ou desconhecidos', () => {
    expect(decodificarQuadro(espectro(500, 1, 2).slice(0, 100))).toBeNull();
    expect(decodificarQuadro(new Uint8Array([9, 0, 0]).buffer)).toBeNull();
    expect(decodificarQuadro(new ArrayBuffer(0))).toBeNull();
  });
});
