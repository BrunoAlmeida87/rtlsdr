/**
 * AudioWorklet do SDR Studio: toca o áudio recebido do backend com baixa latência.
 * Mensagens da página: {tipo:'dados', esquerdo, direito} | {tipo:'limpar'} | {tipo:'alvo', ms}.
 * Mensagens para a página (2×/s): {tipo:'estatistica', atrasoMs, subfluxos}.
 */
import { FilaAudio } from './fila-audio';

// Tipos mínimos do escopo do AudioWorklet (o TypeScript não traz essa biblioteca).
declare const sampleRate: number;
declare function registerProcessor(nome: string, classe: unknown): void;
declare class AudioWorkletProcessor {
  readonly port: MessagePort;
}

class ProcessadorAudio extends AudioWorkletProcessor {
  private fila = new FilaAudio(48_000, sampleRate, 150);
  private contador = 0;

  constructor() {
    super();
    this.port.onmessage = (ev: MessageEvent) => {
      const m = ev.data;
      if (m.tipo === 'dados') this.fila.escrever(m.esquerdo, m.direito);
      else if (m.tipo === 'limpar') this.fila.limpar();
      else if (m.tipo === 'alvo') this.fila.definirAlvo(m.ms);
    };
  }

  process(_entradas: Float32Array[][], saidas: Float32Array[][]): boolean {
    const saida = saidas[0];
    const e = saida[0];
    const d = saida[1] ?? new Float32Array(e.length);
    this.fila.ler(e, d);
    if (++this.contador >= Math.round(sampleRate / 128 / 2)) {
      this.contador = 0;
      this.port.postMessage({
        tipo: 'estatistica',
        atrasoMs: this.fila.atrasoMs,
        subfluxos: this.fila.subfluxos,
      });
    }
    return true;
  }
}

registerProcessor('sdrstudio-audio', ProcessadorAudio);
