/** Caixa de confirmação usada por qualquer tela: `await confirmar({...})`. */

export interface PedidoConfirmacao {
  titulo: string;
  mensagem: string;
  detalhe?: string;
  confirmar?: string;
  cancelar?: string;
  perigo?: boolean;
}

class Confirmacao {
  atual = $state<(PedidoConfirmacao & { responder: (ok: boolean) => void }) | null>(null);

  pedir(p: PedidoConfirmacao): Promise<boolean> {
    this.atual?.responder(false);
    return new Promise((resolver) => {
      this.atual = {
        ...p,
        responder: (ok) => {
          this.atual = null;
          resolver(ok);
        },
      };
    });
  }
}

export const confirmacao = new Confirmacao();
export const confirmar = (p: PedidoConfirmacao) => confirmacao.pedir(p);
