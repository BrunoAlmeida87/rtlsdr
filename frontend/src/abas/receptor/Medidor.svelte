<script lang="ts">
  /** Medidor de nível do canal (dBFS) com marca do squelch. Clique para definir o squelch. */
  import { untrack } from 'svelte';

  interface Props {
    nivel: number | null;
    squelchAtivo: boolean;
    squelchDb: number;
    squelchAberto: boolean;
    aoDefinirSquelch: (db: number) => void;
  }
  let { nivel, squelchAtivo, squelchDb, squelchAberto, aoDefinirSquelch }: Props = $props();

  const MIN = -120;
  const MAX = 0;
  const pos = (db: number) => Math.min(100, Math.max(0, ((db - MIN) / (MAX - MIN)) * 100));
  let pico = $state(MIN);

  $effect(() => {
    const n = nivel ?? MIN;
    // Só reage a novas medições (não ao próprio pico), com queda lenta.
    const atual = untrack(() => pico);
    pico = n > atual ? n : Math.max(n, atual - 0.6);
  });

  function clicar(e: MouseEvent) {
    const caixa = (e.currentTarget as HTMLElement).getBoundingClientRect();
    const db = MIN + ((e.clientX - caixa.left) / caixa.width) * (MAX - MIN);
    aoDefinirSquelch(Math.round(db));
  }
</script>

<div class="medidor" title="Nível do sinal no canal. Clique para definir o squelch.">
  <button class="barra" onclick={clicar} aria-label="Nível do sinal; clique para definir o squelch">
    <span class="nivel" class:aberto={squelchAberto} style:width={`${pos(nivel ?? MIN)}%`}></span>
    <span class="pico" style:left={`${pos(pico)}%`}></span>
    {#if squelchAtivo}<span class="squelch" style:left={`${pos(squelchDb)}%`}></span>{/if}
  </button>
  <span class="valor mono">{nivel === null ? '—' : `${nivel.toFixed(0)} dBFS`}</span>
</div>

<style>
  .medidor {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    min-width: 170px;
  }
  .barra {
    position: relative;
    flex: 1;
    height: 12px;
    padding: 0;
    border: 1px solid var(--borda);
    border-radius: 3px;
    background: var(--fundo);
    overflow: hidden;
    cursor: pointer;
  }
  .nivel {
    position: absolute;
    inset: 0 auto 0 0;
    background: linear-gradient(90deg, #0ea5e9, #22c55e 55%, #eab308 80%, #ef4444);
    opacity: 0.55;
    transition: width 0.08s linear;
  }
  .nivel.aberto {
    opacity: 1;
  }
  .pico {
    position: absolute;
    top: 0;
    bottom: 0;
    width: 2px;
    background: var(--texto);
    opacity: 0.6;
  }
  .squelch {
    position: absolute;
    top: -2px;
    bottom: -2px;
    width: 2px;
    background: var(--erro);
  }
  .valor {
    font-size: 0.8rem;
    color: var(--texto-2);
    width: 5.6em;
    text-align: right;
  }
</style>
