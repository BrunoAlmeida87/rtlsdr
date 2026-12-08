<script lang="ts">
  import { onMount } from 'svelte';
  import { api, mensagemDeErro } from '../../lib/api/cliente';
  import type { NavioVisto, PosicaoNavio } from '../../lib/api/tipos-abas';
  import { avisos } from '../../lib/app/avisos.svelte';
  import { corNavio } from '../../lib/util/geo';
  import { dataHora, distancia, numero, type UnidadesNauticas } from '../../lib/util/unidades';

  interface Props {
    unidades: UnidadesNauticas;
    mostrando: number | null;
    aoMostrar: (mmsi: number, nome: string | null, posicoes: PosicaoNavio[]) => void;
  }
  let { unidades, mostrando, aoMostrar }: Props = $props();

  let horas = $state(24);
  let vistos = $state<NavioVisto[] | null>(null);
  let filtro = $state('');

  async function carregar() {
    try {
      vistos = (await api.get<{ navios: NavioVisto[] }>(`/api/navios/historico?horas=${horas}`)).navios;
    } catch (e) {
      const m = mensagemDeErro(e);
      avisos.erro(m.mensagem, m.dica);
    }
  }

  onMount(() => void carregar());

  const lista = $derived.by(() => {
    const f = filtro.trim().toUpperCase();
    if (!vistos) return [];
    return f
      ? vistos.filter((v) => String(v.mmsi).includes(f) || (v.nome ?? '').toUpperCase().includes(f) || (v.destino ?? '').toUpperCase().includes(f))
      : vistos;
  });

  async function mostrar(v: NavioVisto) {
    try {
      const desde = Math.max(v.primeiro, Date.now() / 1000 - horas * 3600) - 60;
      const r = await api.get<{ posicoes: PosicaoNavio[] }>(`/api/navios/historico/${v.mmsi}?desde=${desde}&ate=${v.ultimo + 60}`);
      if (r.posicoes.length === 0) {
        avisos.info(`${v.nome ?? v.mmsi}: nenhuma posição gravada neste período.`);
        return;
      }
      aoMostrar(v.mmsi, v.nome, r.posicoes);
    } catch (e) {
      const m = mensagemDeErro(e);
      avisos.erro(m.mensagem, m.dica);
    }
  }
</script>

<div class="historico">
  <div class="filtros">
    <select class="campo" bind:value={horas} onchange={carregar} aria-label="Período">
      <option value={1}>Última hora</option>
      <option value={6}>Últimas 6 horas</option>
      <option value={24}>Últimas 24 horas</option>
      <option value={168}>Últimos 7 dias</option>
      <option value={720}>Últimos 30 dias</option>
    </select>
    <input class="campo" type="search" placeholder="Buscar" bind:value={filtro} aria-label="Buscar no histórico" />
    <button class="botao" onclick={carregar} aria-label="Atualizar">🔄</button>
  </div>
  {#if vistos === null}
    <p class="dica">Carregando…</p>
  {:else if lista.length === 0}
    <p class="dica">Nenhuma embarcação registrada neste período.</p>
  {:else}
    <ul>
      {#each lista as v (v.mmsi)}
        <li>
          <button class:ativo={mostrando === v.mmsi} onclick={() => mostrar(v)}>
            <span class="nome"><i class="cor" style:background={corNavio(v.categoria)}></i><strong>{v.nome ?? '—'}</strong> <span class="mono">{v.mmsi}</span></span>
            <span class="dica">
              {v.tipo_texto} · {dataHora(v.primeiro)} → {dataHora(v.ultimo)} · {numero(v.mensagens)} msgs
              {#if v.destino} · destino {v.destino}{/if}
              {#if v.distancia_max_km} · até {distancia(v.distancia_max_km, unidades)}{/if}
            </span>
          </button>
        </li>
      {/each}
    </ul>
    <p class="dica">{lista.length} embarcações · clique para ver o trajeto gravado</p>
  {/if}
</div>

<style>
  .historico {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    min-height: 0;
    flex: 1;
  }
  .filtros {
    display: flex;
    gap: 0.4rem;
  }
  .filtros input {
    flex: 1;
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
    overflow: auto;
    flex: 1;
    min-height: 0;
  }
  li button {
    display: flex;
    flex-direction: column;
    width: 100%;
    text-align: left;
    gap: 0.1rem;
    padding: 0.4rem 0.45rem;
    border: none;
    border-bottom: 1px solid color-mix(in srgb, var(--borda) 60%, transparent);
    background: none;
    cursor: pointer;
  }
  li button:hover {
    background: var(--fundo-3);
  }
  li button.ativo {
    background: color-mix(in srgb, var(--destaque) 16%, transparent);
  }
  .nome .mono {
    color: var(--texto-3);
    font-size: 0.85em;
  }
  .cor {
    display: inline-block;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    margin-right: 0.35rem;
  }
  p {
    margin: 0;
  }
</style>
