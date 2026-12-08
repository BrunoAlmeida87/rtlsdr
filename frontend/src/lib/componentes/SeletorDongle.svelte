<script lang="ts">
  /** Escolha do dongle preferido de uma aba ("automático" usa o padrão das Configurações). */
  import { onMount } from 'svelte';
  import { api } from '../api/cliente';
  import type { ListaDispositivos } from '../api/tipos';

  interface Props {
    valor: string;
    aoMudar: (id: string) => void;
  }
  let { valor, aoMudar }: Props = $props();
  let lista = $state<ListaDispositivos | null>(null);

  onMount(async () => {
    try {
      lista = await api.get<ListaDispositivos>('/api/dispositivos');
    } catch {
      lista = null;
    }
  });
</script>

<label class="seletor">
  <span class="rotulo">Dongle</span>
  <select class="campo" value={valor} onchange={(e) => aoMudar(e.currentTarget.value)}>
    <option value="auto">Automático (o padrão das Configurações)</option>
    {#each lista?.dispositivos ?? [] as d (d.id)}
      <option value={d.id}>{lista?.config[d.id]?.apelido || d.nome}{d.serial ? ` (${d.serial})` : ''}</option>
    {/each}
    {#if valor !== 'auto' && lista && !lista.dispositivos.some((d) => d.id === valor)}
      <option value={valor}>{valor} (desconectado)</option>
    {/if}
  </select>
</label>

<style>
  .seletor {
    display: flex;
    flex-direction: column;
  }
</style>
