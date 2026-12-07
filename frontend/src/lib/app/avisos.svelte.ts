/** Notificações (toasts) mostradas no canto da tela. */
import type { Aviso } from '../api/tipos';

export interface AvisoVisivel extends Aviso {
  id: number;
}

let proximoId = 1;

class Avisos {
  lista = $state<AvisoVisivel[]>([]);

  mostrar(aviso: Aviso, duracaoMs?: number): void {
    // Evita repetir a mesma mensagem em sequência.
    const repetido = this.lista.find((a) => a.mensagem === aviso.mensagem);
    if (repetido) this.fechar(repetido.id);
    const id = proximoId++;
    this.lista = [...this.lista.slice(-4), { ...aviso, id }];
    const duracao = duracaoMs ?? (aviso.nivel === 'erro' ? 9000 : aviso.nivel === 'aviso' ? 7000 : 4000);
    if (duracao > 0) setTimeout(() => this.fechar(id), duracao);
  }

  info(mensagem: string): void {
    this.mostrar({ nivel: 'info', mensagem });
  }

  sucesso(mensagem: string): void {
    this.mostrar({ nivel: 'sucesso', mensagem });
  }

  erro(mensagem: string, dica?: string | null): void {
    this.mostrar({ nivel: 'erro', mensagem, dica });
  }

  fechar(id: number): void {
    this.lista = this.lista.filter((a) => a.id !== id);
  }
}

export const avisos = new Avisos();
