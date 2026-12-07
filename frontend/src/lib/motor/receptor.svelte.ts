/**
 * Estado do Receptor compartilhado pela interface. Continua ativo quando o usuário troca de aba
 * (o rádio segue tocando), como em um rádio de verdade.
 */
import { ErroApi, mensagemDeErro } from '../api/cliente';
import type { EstadoReceptor, MedicaoReceptor, Modo } from '../api/tipos';
import { avisos } from '../app/avisos.svelte';
import { confirmar } from '../app/confirmacao.svelte';
import { PlayerAudio, type SituacaoAudio } from '../audio/player';
import type { QuadroEspectro } from '../protocolo';
import { MotorBackend } from './motor-backend';
import type { MotorReceptor } from './tipos';

type OuvinteEspectro = (q: QuadroEspectro) => void;

function lerPreferencia<T>(chave: string, padrao: T): T {
  try {
    const v = localStorage.getItem(`sdrstudio.${chave}`);
    return v === null ? padrao : (JSON.parse(v) as T);
  } catch {
    return padrao;
  }
}

function gravarPreferencia(chave: string, valor: unknown): void {
  try {
    localStorage.setItem(`sdrstudio.${chave}`, JSON.stringify(valor));
  } catch {
    /* sem armazenamento local */
  }
}

class Receptor {
  estado = $state<EstadoReceptor | null>(null);
  medicao = $state<MedicaoReceptor | null>(null);
  conectado = $state(false);
  audio = $state<SituacaoAudio>('desligado');
  volume = $state(lerPreferencia('volume', 0.8));
  mudo = $state(lerPreferencia('mudo', false));
  ocupado = $state(false);

  readonly player = new PlayerAudio();
  private motor: MotorReceptor;
  private ouvintesEspectro = new Set<OuvinteEspectro>();
  private pendente: Record<string, unknown> | null = null;
  private temporizadorSintonia: ReturnType<typeof setTimeout> | null = null;
  private ultimoEnvioSintonia = 0;
  /** Enquanto o usuário gira/arrasta a sintonia, ignora ecos atrasados do servidor. */
  private sintoniaLocalAte = 0;

  constructor(motor: MotorReceptor = new MotorBackend()) {
    this.motor = motor;
    this.player.definirVolume(this.volume);
    this.player.definirMudo(this.mudo);
    this.player.aoMudar = (s) => {
      this.audio = s;
    };
  }

  get rodando(): boolean {
    return this.estado?.estado === 'rodando' || this.estado?.estado === 'aguardando';
  }

  conectar(): void {
    this.motor.conectar({
      aoConexao: (c) => {
        this.conectado = c;
      },
      aoEstado: (e) => {
        const anterior = this.estado;
        if (anterior && (this.temporizadorSintonia || performance.now() < this.sintoniaLocalAte)) {
          e = { ...e, vfo_hz: anterior.vfo_hz };
        }
        this.estado = e;
        if (anterior?.estado !== e.estado && e.estado === 'parado') {
          this.player.limpar();
          this.medicao = null;
        }
      },
      aoMedicao: (m) => {
        this.medicao = m;
      },
      aoEspectro: (q) => {
        for (const f of this.ouvintesEspectro) f(q);
      },
      aoAudio: (e, d) => {
        this.player.tocar(e, d);
      },
      aoErro: (erro) => avisos.erro(erro.mensagem, erro.dica),
    });
  }

  ouvirEspectro(f: OuvinteEspectro): () => void {
    this.ouvintesEspectro.add(f);
    return () => this.ouvintesEspectro.delete(f);
  }

  definirVista(inicio: number, fim: number, pontos: number): void {
    this.motor.definirVista(inicio, fim, pontos);
  }

  /** Liga o receptor. Se o dongle estiver com outra aba, pergunta antes de transferir. */
  async iniciar(dispositivo?: string): Promise<void> {
    if (this.ocupado) return;
    this.ocupado = true;
    try {
      await this.ativarAudio();
      try {
        this.estado = await this.motor.iniciar({ dispositivo });
      } catch (e) {
        if (e instanceof ErroApi && (e.codigo === 'DONGLE_OCUPADO' || e.codigo === 'DONGLE_RESERVADO')) {
          const ok = await confirmar({
            titulo: 'Dongle em uso',
            mensagem: e.message,
            detalhe:
              e.codigo === 'DONGLE_RESERVADO'
                ? 'Uma captura agendada tem prioridade. Interromper pode perder a passagem do satélite.'
                : 'Ao transferir, a outra aba para de receber até você voltar a ela.',
            confirmar: 'Transferir para o Receptor',
            perigo: e.codigo === 'DONGLE_RESERVADO',
          });
          if (!ok) return;
          this.estado = await this.motor.iniciar({ dispositivo, forcar: true });
        } else {
          throw e;
        }
      }
    } catch (e) {
      const erro = mensagemDeErro(e);
      avisos.erro(erro.mensagem, erro.dica);
    } finally {
      this.ocupado = false;
    }
  }

  async parar(): Promise<void> {
    if (this.ocupado) return;
    this.ocupado = true;
    try {
      this.estado = await this.motor.parar();
      this.player.limpar();
    } catch (e) {
      const erro = mensagemDeErro(e);
      avisos.erro(erro.mensagem, erro.dica);
    } finally {
      this.ocupado = false;
    }
  }

  async ativarAudio(): Promise<void> {
    try {
      await this.player.ativar();
      this.player.limpar();
    } catch (e) {
      avisos.erro('Não foi possível ligar o áudio do navegador.', mensagemDeErro(e).mensagem);
    }
  }

  definirVolume(v: number): void {
    this.volume = v;
    this.player.definirVolume(v);
    gravarPreferencia('volume', v);
  }

  alternarMudo(): void {
    this.mudo = !this.mudo;
    this.player.definirMudo(this.mudo);
    gravarPreferencia('mudo', this.mudo);
  }

  // --------------------------------------------------------------- comandos
  /** Sintoniza (com limite de ~20 envios/s ao arrastar). Atualiza a tela na hora. */
  sintonizar(hz: number): void {
    const f = Math.round(hz);
    if (this.estado) this.estado = { ...this.estado, vfo_hz: f };
    this.pendente = { cmd: 'sintonizar', frequencia_hz: f };
    const agora = performance.now();
    const espera = Math.max(0, 50 - (agora - this.ultimoEnvioSintonia));
    if (this.temporizadorSintonia) return;
    this.temporizadorSintonia = setTimeout(() => {
      this.temporizadorSintonia = null;
      this.ultimoEnvioSintonia = performance.now();
      this.sintoniaLocalAte = this.ultimoEnvioSintonia + 300;
      if (this.pendente) this.motor.comando(this.pendente);
      this.pendente = null;
    }, espera);
  }

  centralizar(hz: number): void {
    this.motor.comando({ cmd: 'centro', frequencia_hz: Math.round(hz) });
  }

  definirModo(modo: Modo): void {
    if (this.estado) {
      this.estado = { ...this.estado, modo, largura_hz: this.estado.larguras[modo] ?? this.estado.largura_hz };
    }
    this.motor.comando({ cmd: 'modo', modo });
  }

  definirLargura(largura: number): void {
    if (this.estado) this.estado = { ...this.estado, largura_hz: largura };
    this.motor.comando({ cmd: 'largura', largura_hz: Math.round(largura) });
  }

  definirSquelch(ativo?: boolean, db?: number): void {
    const dados: Record<string, unknown> = { cmd: 'squelch' };
    if (ativo !== undefined) dados.ativo = ativo;
    if (db !== undefined) dados.db = Math.round(db);
    if (this.estado) {
      this.estado = {
        ...this.estado,
        squelch_ativo: ativo ?? this.estado.squelch_ativo,
        squelch_db: db !== undefined ? Math.round(db) : this.estado.squelch_db,
      };
    }
    this.motor.comando(dados);
  }

  definirAudio(mudancas: Partial<Pick<EstadoReceptor, 'agc' | 'ganho_audio_db' | 'deenfase_us' | 'estereo' | 'rds' | 'cw_tom_hz'>>): void {
    if (this.estado) this.estado = { ...this.estado, ...mudancas };
    this.motor.comando({ cmd: 'audio', ...mudancas });
  }

  definirFft(tamanho?: number, media?: number): void {
    const dados: Record<string, unknown> = { cmd: 'fft' };
    if (tamanho !== undefined) dados.tamanho = tamanho;
    if (media !== undefined) dados.media = media;
    this.motor.comando(dados);
  }

  definirPasso(passo: number): void {
    if (this.estado) this.estado = { ...this.estado, passo_hz: passo };
    this.motor.comando({ cmd: 'passo', passo_hz: passo });
  }
}

export const receptor = new Receptor();
