<script lang="ts">
  /**
   * Série temporal única em SVG: linha de 2 px, área suave, grade discreta,
   * rótulo só no último valor e cursor com balão ao passar o mouse (ou o dedo).
   */
  import { maisProximo, marcasEixo, marcasTempo, segmentar } from './escalas';

  interface Props {
    tempos: number[];
    valores: number[];
    /** Formata um valor para rótulos e balão (ex.: "23,4 °C"). */
    formatar: (v: number) => string;
    titulo: string;
    altura?: number;
    inicio?: number;
    fim?: number;
    cor?: string;
  }
  let { tempos, valores, formatar, titulo, altura = 170, inicio, fim, cor = 'var(--serie-1)' }: Props = $props();

  let largura = $state(0);
  let cursor = $state<number | null>(null);

  const M = { esq: 46, dir: 64, topo: 12, base: 24 };
  const t0 = $derived(inicio ?? tempos[0] ?? 0);
  const t1 = $derived(fim ?? tempos[tempos.length - 1] ?? 1);
  const minV = $derived(valores.length ? Math.min(...valores) : 0);
  const maxV = $derived(valores.length ? Math.max(...valores) : 1);
  const marcasY = $derived(marcasEixo(minV, maxV, 4));
  const y0 = $derived(marcasY[0] ?? minV);
  const y1 = $derived(marcasY[marcasY.length - 1] ?? maxV);
  const marcasX = $derived(marcasTempo(t0, t1, Math.max(2, Math.floor((largura - M.esq - M.dir) / 90))));
  const larguraUtil = $derived(Math.max(10, largura - M.esq - M.dir));
  const alturaUtil = $derived(altura - M.topo - M.base);

  const x = (t: number) => M.esq + ((t - t0) / Math.max(1, t1 - t0)) * larguraUtil;
  const y = (v: number) => M.topo + (1 - (v - y0) / Math.max(1e-9, y1 - y0)) * alturaUtil;

  const trechos = $derived(segmentar(tempos));
  const caminhos = $derived(
    trechos
      .filter((t) => t.length > 0)
      .map((idx) => {
        const linha = idx.map((i, k) => `${k ? 'L' : 'M'}${x(tempos[i]).toFixed(1)},${y(valores[i]).toFixed(1)}`).join('');
        const base = (M.topo + alturaUtil).toFixed(1);
        const area = `${linha}L${x(tempos[idx[idx.length - 1]]).toFixed(1)},${base}L${x(tempos[idx[0]]).toFixed(1)},${base}Z`;
        return { linha, area, unico: idx.length === 1 ? idx[0] : null };
      }),
  );
  const ultimo = $derived(valores.length - 1);

  function mover(ev: PointerEvent) {
    const r = (ev.currentTarget as SVGElement).getBoundingClientRect();
    const px = ev.clientX - r.left;
    if (px < M.esq - 8 || px > M.esq + larguraUtil + 8 || tempos.length === 0) {
      cursor = null;
      return;
    }
    const t = t0 + ((px - M.esq) / larguraUtil) * (t1 - t0);
    cursor = maisProximo(tempos, t);
  }

  function rotuloInstante(t: number): string {
    return new Date(t * 1000).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
  }
</script>

<figure class="grafico" bind:clientWidth={largura}>
  <figcaption>{titulo}</figcaption>
  {#if valores.length === 0}
    <div class="vazio" style:height="{altura}px">Sem leituras neste período.</div>
  {:else if largura > 0}
    <svg
      width={largura}
      height={altura}
      role="img"
      aria-label="{titulo}: último valor {formatar(valores[ultimo])}"
      onpointermove={mover}
      onpointerleave={() => (cursor = null)}
    >
      {#each marcasY as v (v)}
        <line class="grade" x1={M.esq} x2={M.esq + larguraUtil} y1={y(v)} y2={y(v)} />
        <text class="eixo" x={M.esq - 6} y={y(v)} text-anchor="end" dominant-baseline="middle">{formatar(v).replace(/\s.*$/, '')}</text>
      {/each}
      {#each marcasX as m (m.instante)}
        <text class="eixo" x={x(m.instante)} y={altura - 6} text-anchor="middle">{m.rotulo}</text>
      {/each}
      {#each caminhos as c, i (i)}
        <path class="area" d={c.area} style:fill={cor} />
        <path class="linha" d={c.linha} style:stroke={cor} />
        {#if c.unico !== null}
          <circle cx={x(tempos[c.unico])} cy={y(valores[c.unico])} r="3" style:fill={cor} />
        {/if}
      {/each}
      <circle class="ponto" cx={x(tempos[ultimo])} cy={y(valores[ultimo])} r="4" style:fill={cor} />
      <text class="valor-final" x={x(tempos[ultimo]) + 8} y={y(valores[ultimo])} dominant-baseline="middle">
        {formatar(valores[ultimo])}
      </text>
      {#if cursor !== null}
        {@const cx = x(tempos[cursor])}
        {@const cy = y(valores[cursor])}
        <line class="cursor" x1={cx} x2={cx} y1={M.topo} y2={M.topo + alturaUtil} />
        <circle class="ponto" {cx} {cy} r="4.5" style:fill={cor} />
        <g transform="translate({Math.min(Math.max(cx, M.esq + 70), M.esq + larguraUtil - 70)}, {M.topo + 2})">
          <rect class="balao" x="-70" y="0" width="140" height="36" rx="5" />
          <text class="balao-valor" x="0" y="15" text-anchor="middle">{formatar(valores[cursor])}</text>
          <text class="balao-tempo" x="0" y="29" text-anchor="middle">{rotuloInstante(tempos[cursor])}</text>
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
    touch-action: pan-y;
    font-variant-numeric: tabular-nums;
  }
  .grade {
    stroke: var(--grafico-grade);
    stroke-width: 1;
  }
  .eixo {
    fill: var(--texto-3);
    font-size: 11px;
  }
  .linha {
    fill: none;
    stroke-width: 2;
    stroke-linejoin: round;
    stroke-linecap: round;
  }
  .area {
    opacity: 0.1;
    stroke: none;
  }
  .ponto {
    stroke: var(--fundo-2);
    stroke-width: 2;
  }
  .valor-final {
    fill: var(--texto);
    font-size: 12px;
    font-weight: 600;
  }
  .cursor {
    stroke: var(--texto-3);
    stroke-width: 1;
  }
  .balao {
    fill: var(--fundo-4);
    stroke: var(--borda);
  }
  .balao-valor {
    fill: var(--texto);
    font-size: 12px;
    font-weight: 600;
  }
  .balao-tempo {
    fill: var(--texto-2);
    font-size: 11px;
  }
  .vazio {
    display: grid;
    place-items: center;
    color: var(--texto-3);
    font-size: 0.9em;
    border: 1px dashed var(--borda);
    border-radius: var(--raio-p);
  }
</style>
