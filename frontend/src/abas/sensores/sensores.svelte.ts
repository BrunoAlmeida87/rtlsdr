/** Estado da aba Sensores: sensores conhecidos (banco) + leituras ao vivo (WebSocket). */
import { api, mensagemDeErro } from '../../lib/api/cliente';
import type { EstadoSensores, QuadroSensores, Sensor } from '../../lib/api/tipos-abas';
import { avisos } from '../../lib/app/avisos.svelte';
import { ConexaoAba } from '../../lib/app/conexao-aba.svelte';

export function nomeSensor(s: Sensor): string {
  if (s.apelido) return s.apelido;
  const partes = [s.modelo];
  if (s.canal !== null && s.canal !== undefined) partes.push(`canal ${s.canal}`);
  return partes.join(' · ');
}

export function ehTpms(s: Sensor): boolean {
  return (s.tipo ?? (s.dados?.type as string | undefined)) === 'TPMS';
}

class EstadoAbaSensores {
  /** Sensores gravados no banco (com apelido e "oculto"). */
  conhecidos = $state.raw<Sensor[]>([]);
  /** Últimas leituras desta sessão, por id. */
  recentes = $state.raw<Record<string, Sensor>>({});
  carregado = $state(false);

  readonly conexao = new ConexaoAba<EstadoSensores>('sensores', 'Sensores', (m) => this.tratar(m));

  /** Conhecidos + recentes, com os dados ao vivo por cima. */
  get todos(): Sensor[] {
    const vistos = new Set<string>();
    const saida: Sensor[] = [];
    for (const s of this.conhecidos) {
      vistos.add(s.id);
      const r = this.recentes[s.id];
      saida.push(r ? { ...s, ...r, apelido: s.apelido, oculto: s.oculto, primeiro: s.primeiro } : s);
    }
    for (const r of Object.values(this.recentes)) if (!vistos.has(r.id)) saida.push(r);
    return saida.sort((a, b) => b.ultimo - a.ultimo);
  }

  private tratar(m: { tipo: string; [chave: string]: unknown }): void {
    if (m.tipo === 'sensores') {
      const q = m as unknown as QuadroSensores;
      this.recentes = Object.fromEntries(q.recentes.map((s) => [s.id, s]));
    } else if (m.tipo === 'novo_sensor') {
      const s = m.sensor as Sensor;
      avisos.info(`Novo sensor: ${nomeSensor(s)}`);
      void this.carregar();
    }
  }

  async carregar(): Promise<void> {
    try {
      this.conhecidos = (await api.get<{ sensores: Sensor[] }>('/api/sensores')).sensores;
      this.carregado = true;
    } catch (e) {
      const m = mensagemDeErro(e);
      avisos.erro(m.mensagem, m.dica);
    }
  }

  async alterar(id: string, mudancas: { apelido?: string; oculto?: boolean }): Promise<void> {
    try {
      const novo = await api.patch<Sensor>(`/api/sensores/${encodeURIComponent(id)}`, mudancas);
      this.conhecidos = this.conhecidos.map((s) => (s.id === id ? novo : s));
    } catch (e) {
      const m = mensagemDeErro(e);
      avisos.erro(m.mensagem, m.dica);
    }
  }

  async remover(id: string): Promise<void> {
    try {
      await api.delete(`/api/sensores/${encodeURIComponent(id)}`);
      this.conhecidos = this.conhecidos.filter((s) => s.id !== id);
      const { [id]: _removido, ...resto } = this.recentes;
      this.recentes = resto;
    } catch (e) {
      const m = mensagemDeErro(e);
      avisos.erro(m.mensagem, m.dica);
    }
  }
}

export const abaSensores = new EstadoAbaSensores();
