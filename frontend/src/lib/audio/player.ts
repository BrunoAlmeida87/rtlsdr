/**
 * Toca o áudio do receptor no navegador.
 *
 * Usa AudioWorklet quando disponível. Em páginas sem contexto seguro (ex.: celular acessando
 * http://192.168.x.x) o AudioWorklet não existe, então cai para o ScriptProcessor, que funciona
 * em qualquer navegador.
 */
import { FilaAudio } from './fila-audio';
import urlProcessador from './processador-audio.ts?worker&url';

export type SituacaoAudio = 'desligado' | 'suspenso' | 'tocando';

export class PlayerAudio {
  private ctx: AudioContext | null = null;
  private ganho: GainNode | null = null;
  private no: AudioWorkletNode | null = null;
  private script: ScriptProcessorNode | null = null;
  private filaLocal: FilaAudio | null = null;
  private volume = 0.8;
  private mudo = false;
  atrasoMs = 0;
  subfluxos = 0;
  modo: 'worklet' | 'compatibilidade' | null = null;
  aoMudar: ((s: SituacaoAudio) => void) | null = null;

  get situacao(): SituacaoAudio {
    if (!this.ctx) return 'desligado';
    return this.ctx.state === 'running' ? 'tocando' : 'suspenso';
  }

  /** Cria/retoma o contexto de áudio. Precisa ser chamado a partir de um clique. */
  async ativar(): Promise<void> {
    if (!this.ctx) {
      const Contexto =
        window.AudioContext ??
        (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (!Contexto) throw new Error('Este navegador não tem suporte a áudio (Web Audio API).');
      let ctx: AudioContext;
      try {
        ctx = new Contexto({ sampleRate: 48_000, latencyHint: 'interactive' });
      } catch {
        ctx = new Contexto({ latencyHint: 'interactive' });
      }
      this.ctx = ctx;
      ctx.onstatechange = () => this.aoMudar?.(this.situacao);
      this.ganho = ctx.createGain();
      this.ganho.connect(ctx.destination);
      this.aplicarVolume();
      await this.montarSaida(ctx);
    }
    if (this.ctx.state !== 'running') await this.ctx.resume();
    this.aoMudar?.(this.situacao);
  }

  private async montarSaida(ctx: AudioContext): Promise<void> {
    if (ctx.audioWorklet && window.isSecureContext) {
      try {
        await ctx.audioWorklet.addModule(urlProcessador);
        const no = new AudioWorkletNode(ctx, 'sdrstudio-audio', {
          numberOfInputs: 0,
          numberOfOutputs: 1,
          outputChannelCount: [2],
        });
        no.port.onmessage = (ev) => {
          if (ev.data?.tipo === 'estatistica') {
            this.atrasoMs = ev.data.atrasoMs;
            this.subfluxos = ev.data.subfluxos;
          }
        };
        no.connect(this.ganho!);
        this.no = no;
        this.modo = 'worklet';
        return;
      } catch (e) {
        console.warn('AudioWorklet indisponível, usando modo de compatibilidade', e);
      }
    }
    const fila = new FilaAudio(48_000, ctx.sampleRate, 200);
    const script = ctx.createScriptProcessor(2048, 0, 2);
    script.onaudioprocess = (ev) => {
      const s = ev.outputBuffer;
      fila.ler(s.getChannelData(0), s.getChannelData(1));
      this.atrasoMs = fila.atrasoMs;
      this.subfluxos = fila.subfluxos;
    };
    script.connect(this.ganho!);
    this.script = script;
    this.filaLocal = fila;
    this.modo = 'compatibilidade';
  }

  tocar(esquerdo: Float32Array, direito: Float32Array): void {
    if (!this.ctx || this.ctx.state !== 'running') return;
    if (this.no) {
      // Copia o canal direito quando for o mesmo array (mono) para poder transferir.
      const dir = direito === esquerdo ? esquerdo.slice() : direito;
      this.no.port.postMessage({ tipo: 'dados', esquerdo, direito: dir }, [
        esquerdo.buffer,
        dir.buffer,
      ]);
    } else {
      this.filaLocal?.escrever(esquerdo, direito);
    }
  }

  limpar(): void {
    this.no?.port.postMessage({ tipo: 'limpar' });
    this.filaLocal?.limpar();
  }

  definirVolume(volume: number): void {
    this.volume = Math.max(0, Math.min(1, volume));
    this.aplicarVolume();
  }

  definirMudo(mudo: boolean): void {
    this.mudo = mudo;
    this.aplicarVolume();
  }

  private aplicarVolume(): void {
    if (!this.ganho || !this.ctx) return;
    // Curva aproximadamente logarítmica para o controle deslizante.
    const alvo = this.mudo ? 0 : this.volume ** 2;
    this.ganho.gain.setTargetAtTime(alvo, this.ctx.currentTime, 0.02);
  }

  async desligar(): Promise<void> {
    this.no?.disconnect();
    this.script?.disconnect();
    this.no = null;
    this.script = null;
    this.filaLocal = null;
    const ctx = this.ctx;
    this.ctx = null;
    this.modo = null;
    await ctx?.close().catch(() => undefined);
    this.aoMudar?.('desligado');
  }
}
