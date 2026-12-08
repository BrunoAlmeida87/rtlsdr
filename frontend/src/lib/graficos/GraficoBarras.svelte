<script lang="ts">
  /** Colunas verticais (contagens por hora ou por dia) com balão ao passar o mouse. */
  import { marcasEixo } from './escalas';

  interface Item {
    rotulo: string;
    valor: number;
    dica: string;
  }
  interface Props {
    itens: Item[];
    titulo: string;
    altura?: number;
    /** Mostra o rótulo do eixo X só a cada N colunas. */
    rotuloACada?: number;
  }
  let { itens, titulo, altura = 150, rotuloACada = 1 }: Props = $props();

  let largura = $state(0);
  let ativo = $state<number | null>(null);
  const M = { esq: 34, dir: 8, topo: 16, base: 22 };
  const maximo = $derived(Math.max(1, ...itens.map((i) => i.valor)));
  const marcas = $derived(marcasEixo(0, maximo, 3).filter((v) => v >= 0 && Number.isInteger(v)));
  const topo = $derived(marcas[marcas.length - 1] ?? maximo);
  const larguraUtil = $derived(Math.max(10, largura - M.esq - M.dir));
  const alturaUtil = $derived(altura - M.topo - M.base);
  const faixa = $derived(larguraUtil / Math.max(1, itens.length));
  const coluna = $derived(Math.max(2, Math.min(24, faixa - 2)));
  const iMax = $derived(itens.reduce((m, it, i) => (it.valor > (itens[m]?.valor ?? -1) ? i : m), 0));

  const y = (v: number) => M.topo + (1 - v / topo) * alturaUtil;

  /** Coluna com o topo arredondado (4 px) e a base reta. */
  function caminho(i: number, v: number): string {
    const h = Math.max(0, M.topo + alturaUtil - y(v));
    if (h <= 0) return '';
    const x0 = M.esq + i * faixa + (faixa - coluna) / 2;
    const r = Math.min(4, coluna / 2, h);
    const base = M.topo + alturaUtil;
    return `M${x0},${base}V${base - h + r}Q${x0},${base - h} ${x0 + r},${base - h}H${x0 + coluna - r}Q${x0 + coluna},${base - h} ${x0 + coluna},${base - h + r}V${base}Z`;
  }
</script>

<figure class="grafico" bind:clientWidth={largura}>
  <figcaption>{titulo}</figcaption>
  {#if largura > 0}
    <svg width={largura} height={altura} role="img" aria-label={titulo} onpointerleave={() => (ativo = null)}>
      {#each marcas as v (v)}
        <line class="grade" x1={M.esq} x2={M.esq + larguraUtil} y1={y(v)} y2={y(v)} />
        <text class="eixo" x={M.esq - 6} y={y(v)} text-anchor="end" dominant-baseline="middle">{v.toLocaleString('pt-BR')}</text>
      {/each}
      {#each itens as it, i (i)}
        <rect
          class="alvo"
          x={M.esq + i * faixa}
          y={M.topo}
          width={faixa}
          height={alturaUtil}
          role="presentation"
          onpointerenter={() => (ativo = i)}
        />
        <path class="coluna" class:ativa={ativo === i} d={caminho(i, it.valor)} />
        {#if i % rotuloACada === 0}
          <text class="eixo" x={M.esq + i * faixa + faixa / 2} y={altura - 6} text-anchor="middle">{it.rotulo}</text>
        {/if}
      {/each}
      {#if itens.length && itens[iMax].valor > 0 && ativo === null}
        <text class="valor" x={M.esq + iMax * faixa + faixa / 2} y={y(itens[iMax].valor) - 4} text-anchor="middle">
          {itens[iMax].valor.toLocaleString('pt-BR')}
        </text>
      {/if}
      {#if ativo !== null && itens[ativo]}
        {@const cx = Math.min(Math.max(M.esq + ativo * faixa + faixa / 2, M.esq + 70), M.esq + larguraUtil - 70)}
        <g transform="translate({cx}, 0)" pointer-events="none">
          <rect class="balao" x="-70" y="0" width="140" height="22" rx="5" />
          <text class="balao-texto" x="0" y="15" text-anchor="middle">{itens[ativo].dica}</text>
        </g>
      {/if}
    </svg>
  {/if}
</figure>

<style>
  .grafico {
    margin: 0;
    min-width: 0;
  }
  figcaption {
    font-size: 0.85em;
    color: var(--texto-2);
    margin-bottom: 0.2rem;
  }
  svg {
    display: block;
    font-variant-numeric: tabular-nums;
  }
  .grade {
    stroke: var(--grafico-grade);
  }
  .eixo {
    fill: var(--texto-3);
    font-size: 11px;
  }
  .alvo {
    fill: transparent;
  }
  .coluna {
    fill: var(--serie-1);
    pointer-events: none;
  }
  .coluna.ativa {
    fill: color-mix(in srgb, var(--serie-1) 75%, var(--texto));
  }
  .valor {
    fill: var(--texto);
    font-size: 11px;
    font-weight: 600;
  }
  .balao {
    fill: var(--fundo-4);
    stroke: var(--borda);
  }
  .balao-texto {
    fill: var(--texto);
    font-size: 11px;
  }
</style>
