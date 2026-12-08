/** Programas externos (AIS-catcher, rtl_433): situação, instalação e caminho. */
import { api, mensagemDeErro } from '../api/cliente';
import type { AndamentoInstalacao, Decodificador, ListaDecodificadores } from '../api/tipos-abas';
import { avisos } from './avisos.svelte';
import { estado } from './sistema.svelte';

class Decodificadores {
  lista = $state<ListaDecodificadores | null>(null);
  carregando = $state(false);
  private ouvindo = false;

  porId(id: string): Decodificador | null {
    return this.lista?.decodificadores.find((d) => d.programa.id === id) ?? null;
  }

  async carregar(verificar = false): Promise<void> {
    this.ouvir();
    this.carregando = true;
    try {
      this.lista = verificar
        ? await api.post<ListaDecodificadores>('/api/decodificadores/verificar')
        : await api.get<ListaDecodificadores>('/api/decodificadores');
    } catch (e) {
      const m = mensagemDeErro(e);
      avisos.erro(m.mensagem, m.dica);
    } finally {
      this.carregando = false;
    }
  }

  private ouvir(): void {
    if (this.ouvindo) return;
    this.ouvindo = true;
    estado.ouvir((ev) => {
      if (ev.tipo === 'decodificadores') {
        void this.carregar();
      } else if (ev.tipo === 'decodificador_instalacao' && this.lista) {
        const id = ev.id as string;
        const andamento = ev as unknown as AndamentoInstalacao;
        this.lista = {
          ...this.lista,
          decodificadores: this.lista.decodificadores.map((d) =>
            d.programa.id === id
              ? { ...d, instalacao: { etapa: andamento.etapa, recebido: andamento.recebido, total: andamento.total, erro: andamento.erro } }
              : d,
          ),
        };
      }
    });
  }

  async instalar(id: string): Promise<void> {
    try {
      await api.post(`/api/decodificadores/${id}/instalar`, { confirmar: true });
    } catch (e) {
      const m = mensagemDeErro(e);
      avisos.erro(m.mensagem, m.dica);
    }
  }

  async definir(id: string, caminho: string, argumentos_extras: string): Promise<boolean> {
    try {
      const novo = await api.put<Decodificador>(`/api/decodificadores/${id}`, { caminho, argumentos_extras });
      if (this.lista) {
        this.lista = {
          ...this.lista,
          decodificadores: this.lista.decodificadores.map((d) => (d.programa.id === id ? novo : d)),
        };
      }
      return true;
    } catch (e) {
      const m = mensagemDeErro(e);
      avisos.erro(m.mensagem, m.dica);
      return false;
    }
  }
}

export const decodificadores = new Decodificadores();
