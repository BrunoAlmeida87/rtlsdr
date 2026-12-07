/** Estado global: informações do sistema, sessão e o canal de eventos do backend. */
import { api, enderecoWs } from '../api/cliente';
import type { Aviso, Configuracao, Sessao, Sistema } from '../api/tipos';
import { avisos } from './avisos.svelte';

type Ouvinte = (evento: Record<string, unknown>) => void;

class EstadoSistema {
  sistema = $state<Sistema | null>(null);
  sessao = $state<Sessao | null>(null);
  config = $state<Configuracao | null>(null);
  conectado = $state(false);
  /** Muda sempre que a lista de dongles muda no backend (para as telas recarregarem). */
  versaoDispositivos = $state(0);

  private ws: WebSocket | null = null;
  private tentativas = 0;
  private ouvintes = new Set<Ouvinte>();
  private encerrado = false;

  async carregarSessao(): Promise<Sessao> {
    this.sessao = await api.get<Sessao>('/api/sessao');
    return this.sessao;
  }

  async carregar(): Promise<void> {
    const [sistema, config] = await Promise.all([
      api.get<Sistema>('/api/sistema'),
      api.get<Configuracao>('/api/config'),
    ]);
    this.sistema = sistema;
    this.config = config;
    aplicarTema(config.interface.tema);
  }

  async recarregarConfig(): Promise<void> {
    this.config = await api.get<Configuracao>('/api/config');
    aplicarTema(this.config.interface.tema);
  }

  async alterarConfig(mudancas: Record<string, unknown>): Promise<Configuracao> {
    this.config = await api.patch<Configuracao>('/api/config', mudancas);
    aplicarTema(this.config.interface.tema);
    return this.config;
  }

  ouvir(f: Ouvinte): () => void {
    this.ouvintes.add(f);
    return () => this.ouvintes.delete(f);
  }

  conectarEventos(): void {
    this.encerrado = false;
    const ws = new WebSocket(enderecoWs('/ws/eventos'));
    this.ws = ws;
    ws.onopen = () => {
      const reconectou = this.tentativas > 0;
      this.tentativas = 0;
      this.conectado = true;
      if (reconectou) {
        avisos.sucesso('Conexão com o SDR Studio restabelecida.');
        void this.carregar().catch(() => undefined);
      }
    };
    ws.onmessage = (ev) => {
      let dados: Record<string, unknown>;
      try {
        dados = JSON.parse(String(ev.data));
      } catch {
        return;
      }
      this.tratarEvento(dados);
    };
    ws.onclose = (ev) => {
      this.conectado = false;
      this.ws = null;
      if (this.encerrado) return;
      if (ev.code === 4401) {
        this.sessao = { autenticado: false, requer_senha: true, local: false };
        return;
      }
      this.tentativas++;
      const espera = Math.min(5000, 500 * this.tentativas);
      setTimeout(() => this.conectarEventos(), espera);
    };
  }

  desconectarEventos(): void {
    this.encerrado = true;
    this.ws?.close();
  }

  private tratarEvento(dados: Record<string, unknown>): void {
    switch (dados.tipo) {
      case 'aviso':
        avisos.mostrar(dados as unknown as Aviso);
        break;
      case 'dispositivos':
        this.versaoDispositivos++;
        break;
      case 'config':
        void this.recarregarConfig().catch(() => undefined);
        break;
    }
    for (const f of this.ouvintes) f(dados);
  }
}

export const estado = new EstadoSistema();

let consultaTema: MediaQueryList | null = null;

export function aplicarTema(tema: 'escuro' | 'claro' | 'sistema'): void {
  const raiz = document.documentElement;
  const definir = () => {
    const efetivo =
      tema === 'sistema'
        ? window.matchMedia('(prefers-color-scheme: light)').matches
          ? 'claro'
          : 'escuro'
        : tema;
    raiz.dataset.tema = efetivo;
    document
      .querySelector('meta[name="theme-color"]')
      ?.setAttribute('content', efetivo === 'claro' ? '#f4f6f8' : '#0f1419');
  };
  consultaTema?.removeEventListener('change', definir);
  consultaTema = null;
  if (tema === 'sistema') {
    consultaTema = window.matchMedia('(prefers-color-scheme: light)');
    consultaTema.addEventListener('change', definir);
  }
  definir();
  try {
    localStorage.setItem('sdrstudio.tema', tema);
  } catch {
    /* armazenamento indisponível */
  }
}
