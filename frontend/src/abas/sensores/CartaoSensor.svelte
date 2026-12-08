<script lang="ts">
  import type { Sensor } from '../../lib/api/tipos-abas';
  import { definicaoMedida, formatarMedida, ha, medidaNoCartao, numero, ordenarMedidas } from '../../lib/util/unidades';
  import { ehTpms, nomeSensor } from './sensores.svelte';

  interface Props {
    sensor: Sensor;
    agora: number;
    selecionado: boolean;
    aoSelecionar: () => void;
  }
  let { sensor: s, agora, selecionado, aoSelecionar }: Props = $props();

  const chaves = $derived.by(() => {
    const lista = ordenarMedidas(Object.keys(s.medidas ?? {})).filter(medidaNoCartao);
    // Nos sensores de pneu, a pressão é o que interessa primeiro.
    if (ehTpms(s)) lista.sort((a, b) => Number(b.startsWith('pressure')) - Number(a.startsWith('pressure')));
    return lista;
  });
  const principal = $derived(chaves[0] ?? null);
  const outras = $derived(chaves.slice(1, 5));
  const bateria = $derived(s.medidas?.battery_ok);
  const idade = $derived(agora - s.ultimo);
</script>

<button class="cartao-sensor" class:selecionado class:oculto={s.oculto} class:antigo={idade > 3600} onclick={aoSelecionar}>
  <header>
    <span class="nome">{nomeSensor(s)}</span>
    {#if ehTpms(s)}<span class="etiqueta info">TPMS</span>{/if}
    {#if bateria !== undefined}
      <span class="etiqueta {bateria >= 1 ? 'ok' : 'erro'}" title="Bateria">🔋 {bateria >= 1 ? 'OK' : 'fraca'}</span>
    {/if}
  </header>
  <span class="sub">
    {s.apelido ? `${s.modelo} · ` : ''}{s.identificador !== null ? `id ${s.identificador}` : 'sem id'}
  </span>
  {#if principal}
    <span class="principal" title={definicaoMedida(principal).nome}>{formatarMedida(principal, s.medidas[principal])}</span>
  {:else}
    <span class="principal vazio">sem medidas</span>
  {/if}
  {#if outras.length}
    <span class="outras">
      {#each outras as k (k)}
        <span><span class="rotulo-medida">{definicaoMedida(k).nome}</span> {formatarMedida(k, s.medidas[k])}</span>
      {/each}
    </span>
  {/if}
  <footer>
    <span>há {ha(idade)}</span>
    {#if s.rssi !== null && s.rssi !== undefined}<span>{numero(s.rssi, 1)} dB</span>{/if}
    {#if s.pacotes}<span>{s.pacotes} pacotes</span>{/if}
  </footer>
</button>

<style>
  .cartao-sensor {
    display: flex;
    flex-direction: column;
    gap: 0.2rem;
    text-align: left;
    padding: 0.7rem 0.8rem;
    background: var(--fundo-2);
    border: 1px solid var(--borda);
    border-radius: var(--raio);
    cursor: pointer;
    min-width: 0;
  }
  .cartao-sensor:hover {
    border-color: color-mix(in srgb, var(--destaque) 50%, var(--borda));
  }
  .cartao-sensor.selecionado {
    border-color: var(--destaque);
    box-shadow: 0 0 0 1px var(--destaque);
  }
  .cartao-sensor.oculto {
    opacity: 0.55;
  }
  .cartao-sensor.antigo .principal {
    color: var(--texto-2);
  }
  header {
    display: flex;
    align-items: center;
    gap: 0.35rem;
    flex-wrap: wrap;
  }
  .nome {
    font-weight: 600;
    flex: 1;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .sub {
    font-size: 0.8em;
    color: var(--texto-3);
  }
  .principal {
    font-size: 1.6rem;
    font-weight: 600;
    margin: 0.15rem 0;
  }
  .principal.vazio {
    font-size: 1rem;
    color: var(--texto-3);
  }
  .outras {
    display: flex;
    flex-wrap: wrap;
    gap: 0.1rem 0.8rem;
    font-size: 0.86em;
    font-variant-numeric: tabular-nums;
  }
  .rotulo-medida {
    color: var(--texto-2);
  }
  footer {
    display: flex;
    gap: 0.7rem;
    font-size: 0.78em;
    color: var(--texto-3);
    margin-top: 0.2rem;
  }
</style>
