<script lang="ts">
  import type { Navio } from '../../lib/api/tipos-abas';
  import { corNavio } from '../../lib/util/geo';
  import { distancia, ha, velocidadeNavio, type UnidadesNauticas } from '../../lib/util/unidades';

  interface Props {
    navios: Navio[];
    unidades: UnidadesNauticas;
    selecionado: number | null;
    aoSelecionar: (mmsi: number) => void;
  }
  let { navios, unidades, selecionado, aoSelecionar }: Props = $props();

  type Coluna = 'nome' | 'tipo' | 'velocidade' | 'rumo' | 'distancia' | 'visto';
  let ordem = $state<Coluna>('distancia');
  let crescente = $state(true);
  let filtro = $state('');
  let soComNome = $state(false);

  const COLUNAS: { id: Coluna; nome: string; classe?: string }[] = [
    { id: 'nome', nome: 'Nome' },
    { id: 'tipo', nome: 'Tipo' },
    { id: 'velocidade', nome: 'Veloc.' },
    { id: 'rumo', nome: 'Rumo', classe: 'opcional' },
    { id: 'distancia', nome: 'Dist.' },
    { id: 'visto', nome: 'Visto' },
  ];

  function valor(n: Navio, c: Coluna): number | string | null {
    switch (c) {
      case 'nome':
        return n.nome ?? `~${n.mmsi}`;
      case 'tipo':
        return n.tipo_texto;
      case 'velocidade':
        return n.velocidade_kn;
      case 'rumo':
        return n.rumo;
      case 'distancia':
        return n.distancia_km;
      case 'visto':
        return n.visto_ha;
    }
  }

  const lista = $derived.by(() => {
    const f = filtro.trim().toUpperCase();
    let r = soComNome ? navios.filter((n) => n.nome) : navios;
    if (f)
      r = r.filter(
        (n) =>
          String(n.mmsi).includes(f) ||
          (n.nome ?? '').toUpperCase().includes(f) ||
          (n.indicativo ?? '').toUpperCase().includes(f) ||
          (n.destino ?? '').toUpperCase().includes(f) ||
          n.tipo_texto.toUpperCase().includes(f),
      );
    const sinal = crescente ? 1 : -1;
    return [...r].sort((x, y) => {
      const a = valor(x, ordem);
      const b = valor(y, ordem);
      if (a === null && b === null) return x.mmsi - y.mmsi;
      if (a === null) return 1;
      if (b === null) return -1;
      if (typeof a === 'string' || typeof b === 'string') return String(a).localeCompare(String(b)) * sinal;
      return (a - b) * sinal;
    });
  });

  function ordenar(c: Coluna) {
    if (ordem === c) crescente = !crescente;
    else {
      ordem = c;
      crescente = true;
    }
  }
</script>

<div class="tabela-navios">
  <div class="filtros">
    <input class="campo" type="search" placeholder="Buscar nome, MMSI, destino ou tipo" bind:value={filtro} aria-label="Buscar embarcações" />
    <label><input type="checkbox" bind:checked={soComNome} /> Só com nome</label>
  </div>
  {#if navios.length === 0}
    <p class="vazio">Nenhuma embarcação no momento.</p>
  {:else}
    <div class="rolagem">
      <table>
        <thead>
          <tr>
            {#each COLUNAS as c (c.id)}
              <th class={c.classe} aria-sort={ordem === c.id ? (crescente ? 'ascending' : 'descending') : undefined}>
                <button onclick={() => ordenar(c.id)}>{c.nome}{ordem === c.id ? (crescente ? ' ▲' : ' ▼') : ''}</button>
              </th>
            {/each}
          </tr>
        </thead>
        <tbody>
          {#each lista as n (n.mmsi)}
            <tr
              class:selecionado={n.mmsi === selecionado}
              class:sem-posicao={n.lat === null}
              onclick={() => aoSelecionar(n.mmsi)}
              tabindex="0"
              onkeydown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), aoSelecionar(n.mmsi))}
            >
              <td>
                <span class="nome">{n.nome ?? '—'}</span>
                <span class="mmsi mono">{n.mmsi}</span>
              </td>
              <td><i class="cor" style:background={corNavio(n.categoria)}></i>{n.tipo_texto}</td>
              <td class="num">{velocidadeNavio(n.velocidade_kn, unidades)}</td>
              <td class="num opcional">{n.rumo === null ? '—' : `${Math.round(n.rumo)}°`}</td>
              <td class="num">{n.lat === null ? 'sem pos.' : distancia(n.distancia_km, unidades)}</td>
              <td class="num">{ha(n.visto_ha)}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
    <p class="dica rodape">{lista.length} de {navios.length} · clique para ver detalhes</p>
  {/if}
</div>

<style>
  .tabela-navios {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    min-height: 0;
    flex: 1;
    container-type: inline-size;
  }
  .filtros {
    display: flex;
    gap: 0.6rem;
    align-items: center;
    font-size: 0.9em;
  }
  .filtros input[type='search'] {
    flex: 1;
  }
  .filtros label {
    display: flex;
    gap: 0.3rem;
    white-space: nowrap;
  }
  .rolagem {
    overflow: auto;
    flex: 1;
    min-height: 0;
  }
  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.86em;
    font-variant-numeric: tabular-nums;
  }
  th {
    position: sticky;
    top: 0;
    background: var(--fundo-2);
    text-align: left;
    border-bottom: 1px solid var(--borda);
    padding: 0;
    z-index: 1;
  }
  th button {
    border: none;
    background: none;
    color: var(--texto-2);
    font-weight: 600;
    padding: 0.4rem 0.35rem;
    cursor: pointer;
    white-space: nowrap;
  }
  td {
    padding: 0.32rem 0.35rem;
    border-bottom: 1px solid color-mix(in srgb, var(--borda) 60%, transparent);
  }
  td.num {
    white-space: nowrap;
  }
  tbody tr {
    cursor: pointer;
  }
  tbody tr:hover {
    background: var(--fundo-3);
  }
  tbody tr:focus-visible {
    outline: 2px solid var(--destaque);
    outline-offset: -2px;
  }
  tr.selecionado {
    background: color-mix(in srgb, var(--destaque) 16%, transparent) !important;
  }
  tr.sem-posicao {
    color: var(--texto-2);
  }
  .nome {
    display: block;
    font-weight: 600;
  }
  .mmsi {
    display: block;
    font-size: 0.85em;
    color: var(--texto-3);
  }
  .cor {
    display: inline-block;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    margin-right: 0.35rem;
  }
  .vazio {
    color: var(--texto-2);
    text-align: center;
    margin: 1.5rem 0;
  }
  .rodape {
    margin: 0;
  }
  @container (max-width: 520px) {
    .opcional {
      display: none;
    }
  }
</style>
