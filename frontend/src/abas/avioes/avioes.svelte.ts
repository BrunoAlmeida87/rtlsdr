/** Estado da aba Aviões no navegador: lista atual, rastros e estatísticas. */
import type { Aviao, EstadoAvioes, EstatisticasAvioes, PontoRastro, QuadroAvioes } from '../../lib/api/tipos-abas';
import { ConexaoAba } from '../../lib/app/conexao-aba.svelte';

/** Limite de pontos por rastro no navegador (o servidor já limita pelo tempo). */
const MAX_PONTOS_RASTRO = 2000;

class EstadoAbaAvioes {
  avioes = $state.raw<Aviao[]>([]);
  estatisticas = $state.raw<EstatisticasAvioes | null>(null);
  alcanceSessao = $state.raw<number[]>([]);
  instante = $state(0);
  /** Muda quando os rastros foram trocados inteiros (reconexão). */
  versaoRastros = $state(0);
  rastros = new Map<string, PontoRastro[]>();

  readonly conexao = new ConexaoAba<EstadoAvioes>('avioes', 'Aviões', (m) => this.tratar(m));

  private tratar(m: { tipo: string; [chave: string]: unknown }): void {
    if (m.tipo === 'rastros') {
      this.rastros = new Map(Object.entries(m.rastros as Record<string, PontoRastro[]>));
      this.versaoRastros++;
    } else if (m.tipo === 'avioes') {
      const q = m as unknown as QuadroAvioes;
      this.acumularRastros(q.avioes);
      this.avioes = q.avioes;
      this.estatisticas = q.estatisticas;
      this.alcanceSessao = q.alcance_sessao;
      this.instante = q.instante;
    }
  }

  /** Acrescenta a posição de cada quadro ao rastro (o servidor só manda o rastro inteiro ao conectar). */
  private acumularRastros(lista: Aviao[]): void {
    const presentes = new Set<string>();
    for (const a of lista) {
      presentes.add(a.icao);
      if (a.lat === null || a.lon === null) continue;
      let rastro = this.rastros.get(a.icao);
      if (!rastro) {
        rastro = [];
        this.rastros.set(a.icao, rastro);
      }
      const ultimo = rastro[rastro.length - 1];
      if (!ultimo || ultimo[0] !== a.lat || ultimo[1] !== a.lon) {
        rastro.push([a.lat, a.lon, a.no_solo ? 0 : a.altitude_ft]);
        if (rastro.length > MAX_PONTOS_RASTRO) rastro.splice(0, rastro.length - MAX_PONTOS_RASTRO);
      }
    }
    for (const icao of this.rastros.keys()) if (!presentes.has(icao)) this.rastros.delete(icao);
  }
}

export const abaAvioes = new EstadoAbaAvioes();
