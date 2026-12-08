<script lang="ts">
  import type { Aviao } from '../../lib/api/tipos-abas';
  import { altitude, distancia, ha, numero, velocidadeAviao, type UnidadesAviacao } from '../../lib/util/unidades';
  import { corAltitude } from '../../lib/util/geo';

  interface Props {
    avioes: Aviao[];
    unidades: UnidadesAviacao;
    selecionado: string | null;
    aoSelecionar: (icao: string) => void;
  }
  let { avioes, unidades, selecionado, aoSelecionar }: Props = $props();

  type Coluna = 'voo' | 'altitude' | 'velocidade' | 'rumo' | 'distancia' | 'squawk' | 'sinal' | 'visto';
  let ordem = $state<Coluna>('distancia');
  let crescente = $state(true);
  let filtro = $state('');

  const COLUNAS: { id: Coluna; nome: string; classe?: string }[] = [
    { id: 'voo', nome: 'Voo' },
    { id: 'altitude', nome: 'Altitude' },
    { id: 'velocidade', nome: 'Veloc.' },
    { id: 'rumo', nome: 'Rumo', classe: 'opcional' },
    { id: 'distancia', nome: 'Dist.' },
    { id: 'squawk', nome: 'Squawk' },
    { id: 'sinal', nome: 'Sinal', classe: 'opcional' },
    { id: 'visto', nome: 'Visto' },
  ];

  function valor(a: Aviao, c: Coluna): number | string | null {
    switch (c) {
      case 'voo':
        return a.indicativo ?? `~${a.icao}`;
      case 'altitude':
        return a.no_solo ? 0 : a.altitude_ft;
      case 'velocidade':
        return a.velocidade_kt;
      case 'rumo':
        return a.rumo;
      case 'distancia':
        return a.distancia_km;
      case 'squawk':
        return a.squawk;
      case 'sinal':
        return a.nivel_db;
      case 'visto':
        return a.visto_ha;
    }
  }

  const lista = $derived.by(() => {
    const f = filtro.trim().toUpperCase();
    const filtrados = f
      ? avioes.filter(
          (a) =>
            a.icao.includes(f) ||
            (a.indicativo ?? '').toUpperCase().includes(f) ||
            (a.squawk ?? '').includes(f) ||
            (a.pais ?? '').toUpperCase().includes(f),
        )
      : avioes;
    const sinal = crescente ? 1 : -1;
    return [...filtrados].sort((x, y) => {
      // Emergências sempre no topo.
      if (Boolean(x.emergencia) !== Boolean(y.emergencia)) return x.emergencia ? -1 : 1;
      const a = valor(x, ordem);
      const b = valor(y, ordem);
      if (a === null && b === null) return x.icao.localeCompare(y.icao);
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
      crescente = c !== 'sinal';
    }
  }
</script>

<div class="tabela-avioes">
  <input class="campo busca" type="search" placeholder="Buscar voo, ICAO, squawk ou país" bind:value={filtro} aria-label="Buscar aviões" />
  {#if avioes.length === 0}
    <p class="vazio">Nenhum avião no momento.</p>
  {:else}
    <div class="rolagem">
      <table>
        <thead>
          <tr>
            {#each COLUNAS as c (c.id)}
              <th class={c.classe} aria-sort={ordem === c.id ? (crescente ? 'ascending' : 'descending') : undefined}>
                <button onclick={() => ordenar(c.id)}>
                  {c.nome}{ordem === c.id ? (crescente ? ' ▲' : ' ▼') : ''}
                </button>
              </th>
            {/each}
          </tr>
        </thead>
        <tbody>
          {#each lista as a (a.icao)}
            <tr
              class:selecionado={a.icao === selecionado}
              class:emergencia={Boolean(a.emergencia)}
              class:sem-posicao={a.lat === null}
              onclick={() => aoSelecionar(a.icao)}
              tabindex="0"
              onkeydown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), aoSelecionar(a.icao))}
            >
              <td>
                <span class="voo">{a.indicativo ?? '—'}</span>
                <span class="icao mono">{a.icao}</span>
              </td>
              <td class="num">
                <i class="cor" style:background={corAltitude(a.altitude_ft, a.no_solo)}></i>{altitude(a.altitude_ft, unidades, a.no_solo)}
              </td>
              <td class="num">{velocidadeAviao(a.velocidade_kt, unidades)}</td>
              <td class="num opcional">{a.rumo === null ? '—' : `${Math.round(a.rumo)}°`}</td>
              <td class="num" title={a.lat === null ? 'Sem posição (só altitude/identificação)' : undefined}>
                {a.lat === null ? 'sem pos.' : distancia(a.distancia_km, unidades)}
              </td>
              <td class="mono" class:especial={Boolean(a.emergencia)}>{a.squawk ?? '—'}</td>
              <td class="num opcional">{a.nivel_db === null ? '—' : `${numero(a.nivel_db, 1)} dB`}</td>
              <td class="num">{ha(a.visto_ha)}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
    <p class="dica rodape">{lista.length} de {avioes.length} aviões · clique para ver detalhes</p>
  {/if}
</div>

<style>
  .tabela-avioes {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    min-height: 0;
    flex: 1;
  }
  .busca {
    width: 100%;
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
  tr.emergencia td:first-child {
    box-shadow: inset 3px 0 0 var(--erro);
  }
  tr.sem-posicao {
    color: var(--texto-2);
  }
  .especial {
    color: var(--erro);
    font-weight: 700;
  }
  .voo {
    display: block;
    font-weight: 600;
  }
  .icao {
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
    vertical-align: middle;
  }
  .vazio {
    color: var(--texto-2);
    text-align: center;
    margin: 1.5rem 0;
  }
  .rodape {
    margin: 0;
  }
  /* Painel estreito: esconde as colunas menos usadas (rumo e sinal). */
  .tabela-avioes {
    container-type: inline-size;
  }
  @container (max-width: 560px) {
    .opcional {
      display: none;
    }
  }
</style>
