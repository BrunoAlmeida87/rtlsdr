/**
 * Fila de áudio estéreo com buffer de compensação (jitter buffer).
 *
 * - Guarda amostras a 48 kHz e entrega na taxa da placa de som (interpolação linear).
 * - Corrige a deriva entre o relógio do dongle e o da placa de som ajustando a velocidade
 *   de leitura em no máximo ±0,5 %, mantendo o atraso perto do alvo.
 * - Quando esvazia, toca silêncio e espera juntar `alvo` antes de voltar.
 * - Se encher demais (ex.: aba ficou em segundo plano), descarta o excesso.
 *
 * Usada tanto no AudioWorklet quanto no modo de compatibilidade (ScriptProcessor).
 */
export class FilaAudio {
  private readonly esq: Float32Array;
  private readonly dir: Float32Array;
  private readonly capacidade: number;
  private inicio = 0; // índice de leitura (inteiro)
  private fracao = 0; // parte fracionária da posição de leitura
  private quantidade = 0;
  private preenchendo = true;
  private alvo: number;
  private maximo: number;
  private ultimoE = 0;
  private ultimoD = 0;
  subfluxos = 0;
  descartadas = 0;

  constructor(
    readonly taxaEntrada = 48_000,
    readonly taxaSaida = 48_000,
    alvoMs = 150,
  ) {
    this.capacidade = Math.ceil(taxaEntrada * 2); // 2 s
    this.esq = new Float32Array(this.capacidade);
    this.dir = new Float32Array(this.capacidade);
    this.alvo = Math.round((alvoMs / 1000) * taxaEntrada);
    this.maximo = this.alvo * 4;
  }

  definirAlvo(alvoMs: number): void {
    this.alvo = Math.round((alvoMs / 1000) * this.taxaEntrada);
    this.maximo = this.alvo * 4;
  }

  get disponivel(): number {
    return this.quantidade;
  }

  get atrasoMs(): number {
    return (this.quantidade / this.taxaEntrada) * 1000;
  }

  limpar(): void {
    this.inicio = 0;
    this.fracao = 0;
    this.quantidade = 0;
    this.preenchendo = true;
  }

  escrever(esquerdo: Float32Array, direito: Float32Array): void {
    const n = esquerdo.length;
    let origem = 0;
    let total = n;
    if (total > this.capacidade) {
      origem = total - this.capacidade;
      total = this.capacidade;
    }
    // Abre espaço descartando o mais antigo.
    const livre = this.capacidade - this.quantidade;
    if (total > livre) this.avancar(total - livre);
    let fim = (this.inicio + this.quantidade) % this.capacidade;
    for (let i = 0; i < total; i++) {
      this.esq[fim] = esquerdo[origem + i];
      this.dir[fim] = direito[origem + i];
      fim++;
      if (fim === this.capacidade) fim = 0;
    }
    this.quantidade += total;
    if (this.quantidade > this.maximo) {
      // Atraso grande demais: volta para o alvo de uma vez.
      const excesso = this.quantidade - this.alvo;
      this.descartadas += excesso;
      this.avancar(excesso);
    }
  }

  private avancar(n: number): void {
    const k = Math.min(n, this.quantidade);
    this.inicio = (this.inicio + k) % this.capacidade;
    this.quantidade -= k;
  }

  /** Preenche `saidaE`/`saidaD` com `n` amostras na taxa de saída. */
  ler(saidaE: Float32Array, saidaD: Float32Array, n = saidaE.length): void {
    if (this.preenchendo) {
      if (this.quantidade >= this.alvo) {
        this.preenchendo = false;
      } else {
        this.silencio(saidaE, saidaD, n);
        return;
      }
    }
    const base = this.taxaEntrada / this.taxaSaida;
    const erro = (this.quantidade - this.alvo) / Math.max(1, this.alvo);
    const ajuste = Math.max(-0.005, Math.min(0.005, erro * 0.01));
    const passo = base * (1 + ajuste);
    const necessarias = Math.ceil(n * passo + this.fracao) + 1;
    if (this.quantidade < necessarias) {
      this.subfluxos++;
      this.preenchendo = true;
      this.silencio(saidaE, saidaD, n);
      return;
    }
    let pos = this.fracao;
    const cap = this.capacidade;
    for (let i = 0; i < n; i++) {
      const p = Math.floor(pos);
      const f = pos - p;
      const a = (this.inicio + p) % cap;
      const b = a + 1 === cap ? 0 : a + 1;
      saidaE[i] = this.esq[a] + (this.esq[b] - this.esq[a]) * f;
      saidaD[i] = this.dir[a] + (this.dir[b] - this.dir[a]) * f;
      pos += passo;
    }
    const consumidas = Math.floor(pos);
    this.fracao = pos - consumidas;
    this.avancar(consumidas);
    this.ultimoE = saidaE[n - 1];
    this.ultimoD = saidaD[n - 1];
  }

  /** Silêncio com uma rampa curta a partir da última amostra (evita estalos). */
  private silencio(saidaE: Float32Array, saidaD: Float32Array, n: number): void {
    const rampa = Math.min(n, 64);
    for (let i = 0; i < n; i++) {
      const g = i < rampa ? 1 - i / rampa : 0;
      saidaE[i] = this.ultimoE * g;
      saidaD[i] = this.ultimoD * g;
    }
    this.ultimoE = 0;
    this.ultimoD = 0;
  }
}
