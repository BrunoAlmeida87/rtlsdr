/**
 * Ligação de uma aba de segundo plano (Aviões, Navios, Sensores) com o backend:
 * WebSocket com reconexão, estado da aba e os comandos ligar/desligar.
 */
import { api, enderecoWs, ErroApi, mensagemDeErro } from '../api/cliente';
import type { EstadoAbaBase } from '../api/tipos-abas';
import { avisos } from './avisos.svelte';
import { confirmar } from './confirmacao.svelte';

type Mensagem = { tipo: string; [chave: string]: unknown };

export class ConexaoAba<E extends EstadoAbaBase> {
  estado = $state<E | null>(null);
  conectado = $state(false);
  ocupado = $state(false);

  private ws: WebSocket | null = null;
  private tentativas = 0;
  private usos = 0;
  private timer: ReturnType<typeof setTimeout> | null = null;

  constructor(
    readonly id: string,
    readonly nome: string,
    private readonly aoMensagem: (m: Mensagem) => void,
  ) {}

  get rodando(): boolean {
    return this.estado?.estado === 'rodando' || this.estado?.estado === 'iniciando';
  }

  /** Conecta ao abrir a tela; devolve a função de desconectar (para o `$effect`). */
  abrir(): () => void {
    this.usos++;
    if (this.usos === 1) this.conectar();
    return () => {
      this.usos--;
      if (this.usos === 0) this.fechar();
    };
  }

  private conectar(): void {
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    const ws = new WebSocket(enderecoWs(`/ws/${this.id}`));
    this.ws = ws;
    ws.onopen = () => {
      this.tentativas = 0;
      this.conectado = true;
    };
    ws.onmessage = (ev) => {
      let dados: Mensagem;
      try {
        dados = JSON.parse(String(ev.data)) as Mensagem;
      } catch {
        return;
      }
      if (dados.tipo === 'estado') this.estado = dados as unknown as E;
      this.aoMensagem(dados);
    };
    ws.onclose = (ev) => {
      if (this.ws !== ws) return;
      this.ws = null;
      this.conectado = false;
      if (this.usos === 0 || ev.code === 4401) return;
      this.tentativas++;
      this.timer = setTimeout(() => this.conectar(), Math.min(5000, 400 * this.tentativas));
    };
  }

  private fechar(): void {
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    const ws = this.ws;
    this.ws = null;
    ws?.close();
    this.conectado = false;
  }

  async iniciar(dispositivo?: string): Promise<boolean> {
    if (this.ocupado) return false;
    this.ocupado = true;
    try {
      try {
        this.estado = await api.post<E>(`/api/${this.id}/iniciar`, { dispositivo });
      } catch (e) {
        if (e instanceof ErroApi && (e.codigo === 'DONGLE_OCUPADO' || e.codigo === 'DONGLE_RESERVADO')) {
          const ok = await confirmar({
            titulo: 'Dongle em uso',
            mensagem: e.message,
            detalhe:
              e.codigo === 'DONGLE_RESERVADO'
                ? 'Uma captura agendada tem prioridade. Interromper pode perder a passagem do satélite.'
                : 'Ao transferir, a outra aba para de receber até você voltar a ela.',
            confirmar: `Transferir para ${this.nome}`,
            perigo: e.codigo === 'DONGLE_RESERVADO',
          });
          if (!ok) return false;
          this.estado = await api.post<E>(`/api/${this.id}/iniciar`, { dispositivo, forcar: true });
        } else {
          throw e;
        }
      }
      return true;
    } catch (e) {
      const erro = mensagemDeErro(e);
      avisos.erro(erro.mensagem, erro.dica);
      return false;
    } finally {
      this.ocupado = false;
    }
  }

  async parar(): Promise<void> {
    if (this.ocupado) return;
    this.ocupado = true;
    try {
      this.estado = await api.post<E>(`/api/${this.id}/parar`);
    } catch (e) {
      const erro = mensagemDeErro(e);
      avisos.erro(erro.mensagem, erro.dica);
    } finally {
      this.ocupado = false;
    }
  }

  /** Desliga e liga de novo (para aplicar mudanças de configuração). */
  async religar(): Promise<void> {
    await this.parar();
    await this.iniciar();
  }
}
