/** Estado da aba Navios no navegador: embarcações atuais, rastros e estatísticas. */
import type { EstadoNavios, EstatisticasNavios, Navio, QuadroNavios } from '../../lib/api/tipos-abas';
import { ConexaoAba } from '../../lib/app/conexao-aba.svelte';

const MAX_PONTOS_RASTRO = 3000;

class EstadoAbaNavios {
  navios = $state.raw<Navio[]>([]);
  estatisticas = $state.raw<EstatisticasNavios | null>(null);
  instante = $state(0);
  versaoRastros = $state(0);
  rastros = new Map<string, [number, number][]>();

  readonly conexao = new ConexaoAba<EstadoNavios>('navios', 'Navios', (m) => this.tratar(m));

  private tratar(m: { tipo: string; [chave: string]: unknown }): void {
    if (m.tipo === 'rastros') {
      this.rastros = new Map(Object.entries(m.rastros as Record<string, [number, number][]>));
      this.versaoRastros++;
    } else if (m.tipo === 'navios') {
      const q = m as unknown as QuadroNavios;
      const presentes = new Set<string>();
      for (const n of q.navios) {
        const chave = String(n.mmsi);
        presentes.add(chave);
        if (n.lat === null || n.lon === null) continue;
        let rastro = this.rastros.get(chave);
        if (!rastro) {
          rastro = [];
          this.rastros.set(chave, rastro);
        }
        const ultimo = rastro[rastro.length - 1];
        if (!ultimo || ultimo[0] !== n.lat || ultimo[1] !== n.lon) {
          rastro.push([n.lat, n.lon]);
          if (rastro.length > MAX_PONTOS_RASTRO) rastro.splice(0, rastro.length - MAX_PONTOS_RASTRO);
        }
      }
      for (const chave of this.rastros.keys()) if (!presentes.has(chave)) this.rastros.delete(chave);
      this.navios = q.navios;
      this.estatisticas = q.estatisticas;
      this.instante = q.instante;
    }
  }
}

export const abaNavios = new EstadoAbaNavios();
