/** Motor do receptor que usa o backend Python (programa instalado). */
import { api, enderecoWs } from '../api/cliente';
import type { EstadoReceptor, MedicaoReceptor } from '../api/tipos';
import { decodificarQuadro } from '../protocolo';
import type { MotorReceptor, OpcoesInicio, OuvintesMotor } from './tipos';

export class MotorBackend implements MotorReceptor {
  readonly tipo = 'backend' as const;
  private ws: WebSocket | null = null;
  private ouvintes: OuvintesMotor | null = null;
  private tentativas = 0;
  private ativo = false;
  private vista: { cmd: 'vista'; inicio_hz: number; fim_hz: number; pontos: number } | null = null;
  private audio = true;
  private temporizador: ReturnType<typeof setTimeout> | null = null;

  conectar(ouvintes: OuvintesMotor): void {
    this.ouvintes = ouvintes;
    this.ativo = true;
    this.abrir();
  }

  private abrir(): void {
    if (!this.ativo) return;
    const ws = new WebSocket(enderecoWs('/ws/receptor'));
    ws.binaryType = 'arraybuffer';
    this.ws = ws;
    ws.onopen = () => {
      this.tentativas = 0;
      if (this.vista) ws.send(JSON.stringify(this.vista));
      ws.send(JSON.stringify({ cmd: 'receber_audio', ativo: this.audio }));
      this.ouvintes?.aoConexao(true);
    };
    ws.onmessage = (ev) => {
      const o = this.ouvintes;
      if (!o) return;
      if (typeof ev.data === 'string') {
        let m: { tipo?: string; erro?: { codigo: string; mensagem: string; dica?: string } };
        try {
          m = JSON.parse(ev.data);
        } catch {
          return;
        }
        if (m.tipo === 'estado') o.aoEstado(m as unknown as EstadoReceptor);
        else if (m.tipo === 'medicao') o.aoMedicao(m as unknown as MedicaoReceptor);
        else if (m.tipo === 'erro' && m.erro) o.aoErro(m.erro);
        return;
      }
      const q = decodificarQuadro(ev.data as ArrayBuffer);
      if (!q) return;
      if (q.tipo === 'espectro') o.aoEspectro(q);
      else o.aoAudio(q.esquerdo, q.direito);
    };
    ws.onclose = () => {
      if (this.ws === ws) this.ws = null;
      this.ouvintes?.aoConexao(false);
      if (!this.ativo) return;
      this.tentativas++;
      this.temporizador = setTimeout(() => this.abrir(), Math.min(5000, 400 * this.tentativas));
    };
  }

  desconectar(): void {
    this.ativo = false;
    if (this.temporizador) clearTimeout(this.temporizador);
    this.ws?.close();
    this.ws = null;
  }

  iniciar(opcoes: OpcoesInicio = {}): Promise<EstadoReceptor> {
    return api.post<EstadoReceptor>('/api/receptor/iniciar', opcoes);
  }

  parar(): Promise<EstadoReceptor> {
    return api.post<EstadoReceptor>('/api/receptor/parar');
  }

  comando(dados: Record<string, unknown>): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(dados));
    } else {
      api
        .post<EstadoReceptor>('/api/receptor/comando', dados)
        .then((e) => this.ouvintes?.aoEstado(e))
        .catch((e) => this.ouvintes?.aoErro({ codigo: e.codigo ?? 'ERRO', mensagem: e.message, dica: e.dica }));
    }
  }

  definirVista(inicioHz: number, fimHz: number, pontos: number): void {
    this.vista = { cmd: 'vista', inicio_hz: inicioHz, fim_hz: fimHz, pontos: Math.round(pontos) };
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(this.vista));
  }

  receberAudio(ativo: boolean): void {
    this.audio = ativo;
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ cmd: 'receber_audio', ativo }));
    }
  }
}
