/**
 * Interface comum dos "motores" do receptor.
 *
 * - MotorBackend (fase 1): o programa instalado faz o DSP e envia espectro/áudio por WebSocket.
 * - MotorWebUSB (fase 5): o próprio navegador lê o dongle via WebUSB e faz o DSP.
 * A interface do Receptor só conversa com esta interface.
 */
import type { EstadoReceptor, MedicaoReceptor } from '../api/tipos';
import type { DetalheErro } from '../api/cliente';
import type { QuadroEspectro } from '../protocolo';

export interface OuvintesMotor {
  aoConexao(conectado: boolean): void;
  aoEstado(estado: EstadoReceptor): void;
  aoMedicao(medicao: MedicaoReceptor): void;
  aoEspectro(quadro: QuadroEspectro): void;
  aoAudio(esquerdo: Float32Array, direito: Float32Array): void;
  aoErro(erro: DetalheErro): void;
}

export interface OpcoesInicio {
  forcar?: boolean;
  dispositivo?: string;
}

export interface MotorReceptor {
  readonly tipo: 'backend' | 'webusb';
  conectar(ouvintes: OuvintesMotor): void;
  desconectar(): void;
  iniciar(opcoes?: OpcoesInicio): Promise<EstadoReceptor>;
  parar(): Promise<EstadoReceptor>;
  comando(dados: Record<string, unknown>): void;
  definirVista(inicioHz: number, fimHz: number, pontos: number): void;
  receberAudio(ativo: boolean): void;
}
