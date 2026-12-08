<script lang="ts">
  import { onMount } from 'svelte';
  import { api, mensagemDeErro } from '../../lib/api/cliente';
  import type { AviaoVisto, PosicaoHistorica } from '../../lib/api/tipos-abas';
  import { avisos } from '../../lib/app/avisos.svelte';
  import { altitude, dataHora, distancia, numero, type UnidadesAviacao } from '../../lib/util/unidades';

  interface Props {
    unidades: UnidadesAviacao;
    mostrando: string | null;
    aoMostrar: (icao: string, indicativo: string | null, posicoes: PosicaoHistorica[]) => void;
  }
  let { unidades, mostrando, aoMostrar }: Props = $props();

  let horas = $state(24);
  let vistos = $state<AviaoVisto[] | null>(null);
  let filtro = $state('');
  let carregando = $state(false);

  async function carregar() {
    carregando = true;
    try {
      vistos = (await api.get<{ avioes: AviaoVisto[] }>(`/api/avioes/historico?horas=${horas}`)).avioes;
    } catch (e) {
      const m = mensagemDeErro(e);
      avisos.erro(m.mensagem, m.dica);
    } finally {
      carregando = false;
    }
  }

  onMount(() => void carregar());

  const lista = $derived.by(() => {
    const f = filtro.trim().toUpperCase();
    if (!vistos) return [];
    return f ? vistos.filter((v) => v.icao.includes(f) || (v.indicativo ?? '').toUpperCase().includes(f) || (v.pais ?? '').toUpperCase().includes(f)) : vistos;
  });

  async function mostrar(v: AviaoVisto) {
    try {
      const desde = Math.max(v.primeiro, Date.now() / 1000 - horas * 3600) - 60;
      const r = await api.get<{ posicoes: PosicaoHistorica[] }>(`/api/avioes/historico/${v.icao}?desde=${desde}&ate=${v.ultimo + 60}`);
      if (r.posicoes.length === 0) {
        avisos.info(`${v.indicativo ?? v.icao}: nenhuma posição gravada neste período (só identificação ou altitude).`);
        return;
      }
      aoMostrar(v.icao, v.indicativo, r.posicoes);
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
    <button class="botao" onclick={carregar} disabled={carregando} aria-label="Atualizar">🔄</button>
  </div>
  {#if vistos === null}
    <p class="dica">Carregando…</p>
  {:else if lista.length === 0}
    <p class="dica">Nenhum avião registrado neste período.</p>
  {:else}
    <ul>
      {#each lista as v (v.icao)}
        <li>
          <button class:ativo={mostrando === v.icao} onclick={() => mostrar(v)}>
            <span class="nome"><strong>{v.indicativo ?? '—'}</strong> <span class="mono">{v.icao}</span></span>
            <span class="dica">
              {dataHora(v.primeiro)} → {dataHora(v.ultimo)} · {numero(v.mensagens)} msgs
              {#if v.altitude_max_ft} · até {altitude(v.altitude_max_ft, unidades)}{/if}
              {#if v.distancia_max_km} · {distancia(v.distancia_max_km, unidades)}{/if}
              {#if v.pais} · {v.pais}{/if}
            </span>
          </button>
        </li>
      {/each}
    </ul>
    <p class="dica">{lista.length} aviões · clique para ver a trajetória gravada no mapa</p>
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
  p {
    margin: 0;
  }
</style>
