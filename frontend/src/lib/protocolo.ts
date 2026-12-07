/**
 * Protocolo binário do receptor (ver backend/sdrstudio/abas/receptor/servico.py).
 *
 * Espectro: <B tipo=1><B 0><H pontos><I seq><d inicio_hz><d fim_hz> + `pontos` bytes.
 * Áudio:    <B tipo=2><B canais><H 0><I taxa><I quadros> + int16 intercalado.
 */

export const TIPO_ESPECTRO = 1;
export const TIPO_AUDIO = 2;
export const CABECALHO_ESPECTRO = 24;
export const CABECALHO_AUDIO = 12;

export interface QuadroEspectro {
  tipo: 'espectro';
  seq: number;
  inicioHz: number;
  fimHz: number;
  valores: Uint8Array;
}

export interface QuadroAudio {
  tipo: 'audio';
  canais: number;
  taxa: number;
  esquerdo: Float32Array;
  direito: Float32Array;
}

export function decodificarQuadro(buffer: ArrayBuffer): QuadroEspectro | QuadroAudio | null {
  if (buffer.byteLength < 1) return null;
  const v = new DataView(buffer);
  const tipo = v.getUint8(0);
  if (tipo === TIPO_ESPECTRO) {
    if (buffer.byteLength < CABECALHO_ESPECTRO) return null;
    const pontos = v.getUint16(2, true);
    if (buffer.byteLength < CABECALHO_ESPECTRO + pontos) return null;
    return {
      tipo: 'espectro',
      seq: v.getUint32(4, true),
      inicioHz: v.getFloat64(8, true),
      fimHz: v.getFloat64(16, true),
      valores: new Uint8Array(buffer, CABECALHO_ESPECTRO, pontos),
    };
  }
  if (tipo === TIPO_AUDIO) {
    if (buffer.byteLength < CABECALHO_AUDIO) return null;
    const canais = v.getUint8(1);
    const taxa = v.getUint32(4, true);
    const quadros = v.getUint32(8, true);
    if (canais < 1 || canais > 2) return null;
    if (buffer.byteLength < CABECALHO_AUDIO + 2 * canais * quadros) return null;
    // O cabeçalho tem 12 bytes, então o Int16Array começa alinhado.
    const amostras = new Int16Array(buffer, CABECALHO_AUDIO, canais * quadros);
    const esquerdo = new Float32Array(quadros);
    const direito = canais === 2 ? new Float32Array(quadros) : esquerdo;
    const escala = 1 / 32768;
    if (canais === 2) {
      for (let i = 0, j = 0; i < quadros; i++, j += 2) {
        esquerdo[i] = amostras[j] * escala;
        direito[i] = amostras[j + 1] * escala;
      }
    } else {
      for (let i = 0; i < quadros; i++) esquerdo[i] = amostras[i] * escala;
    }
    return { tipo: 'audio', canais, taxa, esquerdo, direito };
  }
  return null;
}

/** Converte o valor quantizado (0–255) do espectro para dBFS. */
export function valorParaDb(valor: number, piso: number, passo: number): number {
  return piso + valor * passo;
}
