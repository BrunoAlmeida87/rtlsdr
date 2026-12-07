<script lang="ts">
  import { onMount } from 'svelte';
  import { api } from '../../lib/api/cliente';
  import type { Banda } from '../../lib/api/tipos';
  import { formatarFrequencia } from '../../lib/util/formatos';

  interface Props {
    aoEscolher: (b: Banda) => void;
    vfo: number | null;
  }
  let { aoEscolher, vfo }: Props = $props();
  let bandas = $state<Banda[]>([]);

  onMount(async () => {
    try {
      bandas = (await api.get<{ bandas: Banda[] }>('/api/receptor/bandas')).bandas;
    } catch {
      bandas = [];
    }
  });
</script>

<ul class="bandas">
  {#each bandas as b (b.id)}
    {@const dentro = vfo !== null && vfo >= b.inicio_hz && vfo <= b.fim_hz}
    <li>
      <button class:dentro onclick={() => aoEscolher(b)} title={`${formatarFrequencia(b.inicio_hz)} – ${formatarFrequencia(b.fim_hz)}`}>
        <span class="nome">{b.nome}</span>
        <span class="info">{b.modo}</span>
      </button>
    </li>
  {/each}
</ul>

<style>
  .bandas {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 4px;
  }
  button {
    width: 100%;
    min-width: 0;
    display: flex;
    justify-content: space-between;
    gap: 0.3rem;
    padding: 0.35rem 0.5rem;
    border: 1px solid var(--borda);
    border-radius: var(--raio-p);
    background: var(--fundo-3);
    color: var(--texto);
    font-size: 0.85em;
    text-align: left;
    cursor: pointer;
  }
  button:hover {
    background: var(--fundo-4);
  }
  button.dentro {
    border-color: var(--destaque);
  }
  .nome {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .info {
    color: var(--texto-3);
    font-size: 0.9em;
  }
</style>
