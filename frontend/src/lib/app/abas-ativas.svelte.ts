/** Quais abas de segundo plano (Aviões, Navios, Sensores) estão ligadas, para o cabeçalho. */
import { api } from '../api/cliente';
import type { SituacaoAba } from '../api/tipos-abas';
import { estado } from './sistema.svelte';

class AbasAtivas {
  situacao = $state<Record<string, SituacaoAba>>({});
  private ouvindo = false;

  async carregar(): Promise<void> {
    if (!this.ouvindo) {
      this.ouvindo = true;
      estado.ouvir((ev) => {
        if (ev.tipo === 'abas' && typeof ev.aba === 'string') {
          this.situacao = { ...this.situacao, [ev.aba]: ev.estado as SituacaoAba };
        }
      });
    }
    try {
      const r = await api.get<{ abas: Record<string, { estado: SituacaoAba }> }>('/api/abas');
      this.situacao = Object.fromEntries(Object.entries(r.abas).map(([id, a]) => [id, a.estado]));
    } catch {
      /* o cabeçalho fica sem as etiquetas */
    }
  }

  ligada(id: string): boolean {
    const s = this.situacao[id];
    return s === 'rodando' || s === 'iniciando';
  }
}

export const abasAtivas = new AbasAtivas();
