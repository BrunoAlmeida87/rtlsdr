/** Cliente HTTP da API do backend, com erros em português. */

export interface DetalheErro {
  codigo: string;
  mensagem: string;
  dica?: string | null;
}

export class ErroApi extends Error {
  readonly codigo: string;
  readonly dica: string | null;
  readonly status: number;

  constructor(detalhe: DetalheErro, status: number) {
    super(detalhe.mensagem);
    this.name = 'ErroApi';
    this.codigo = detalhe.codigo;
    this.dica = detalhe.dica ?? null;
    this.status = status;
  }
}

/** Chamado quando a sessão expira (401): a aplicação mostra a tela de senha. */
let aoPerderSessao: (() => void) | null = null;
export function definirAoPerderSessao(f: () => void): void {
  aoPerderSessao = f;
}

async function pedir<T>(metodo: string, caminho: string, corpo?: unknown): Promise<T> {
  let resposta: Response;
  try {
    resposta = await fetch(caminho, {
      method: metodo,
      headers: corpo === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: corpo === undefined ? undefined : JSON.stringify(corpo),
      credentials: 'same-origin',
    });
  } catch {
    throw new ErroApi(
      {
        codigo: 'SEM_CONEXAO',
        mensagem: 'Sem conexão com o SDR Studio.',
        dica: 'Verifique se o programa está aberto no computador.',
      },
      0,
    );
  }
  if (resposta.status === 204) return undefined as T;
  let dados: unknown = null;
  try {
    dados = await resposta.json();
  } catch {
    dados = null;
  }
  if (!resposta.ok) {
    const erro = (dados as { erro?: DetalheErro } | null)?.erro;
    if (resposta.status === 401) aoPerderSessao?.();
    throw new ErroApi(
      erro ?? { codigo: 'ERRO_INTERNO', mensagem: `Erro ${resposta.status} do servidor.` },
      resposta.status,
    );
  }
  return dados as T;
}

export const api = {
  get: <T>(caminho: string) => pedir<T>('GET', caminho),
  post: <T>(caminho: string, corpo: unknown = {}) => pedir<T>('POST', caminho, corpo),
  put: <T>(caminho: string, corpo: unknown) => pedir<T>('PUT', caminho, corpo),
  patch: <T>(caminho: string, corpo: unknown) => pedir<T>('PATCH', caminho, corpo),
  delete: <T>(caminho: string) => pedir<T>('DELETE', caminho),
};

/** Endereço WebSocket na mesma origem da página. */
export function enderecoWs(caminho: string): string {
  const protocolo = location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${protocolo}//${location.host}${caminho}`;
}

export function mensagemDeErro(e: unknown): DetalheErro {
  if (e instanceof ErroApi) return { codigo: e.codigo, mensagem: e.message, dica: e.dica };
  if (e instanceof Error) return { codigo: 'ERRO_INTERNO', mensagem: e.message };
  return { codigo: 'ERRO_INTERNO', mensagem: String(e) };
}
