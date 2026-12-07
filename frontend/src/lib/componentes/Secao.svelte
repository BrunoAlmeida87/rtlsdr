<script lang="ts">
  import type { Snippet } from 'svelte';

  interface Props {
    titulo: string;
    id: string;
    abertaPorPadrao?: boolean;
    children: Snippet;
    extra?: Snippet;
  }
  let { titulo, id, abertaPorPadrao = true, children, extra }: Props = $props();

  function lerAberta(): boolean {
    try {
      const v = localStorage.getItem(`sdrstudio.secao.${id}`);
      return v === null ? abertaPorPadrao : v === '1';
    } catch {
      return abertaPorPadrao;
    }
  }
  let aberta = $state(lerAberta());

  function alternar() {
    aberta = !aberta;
    try {
      localStorage.setItem(`sdrstudio.secao.${id}`, aberta ? '1' : '0');
    } catch {
      /* ignore */
    }
  }
</script>

<section class="secao" class:aberta>
  <header>
    <button class="titulo" aria-expanded={aberta} onclick={alternar}>
      <span class="seta" aria-hidden="true">▸</span>
      {titulo}
    </button>
    {#if extra}<div class="extra">{@render extra()}</div>{/if}
  </header>
  {#if aberta}<div class="corpo">{@render children()}</div>{/if}
</section>

<style>
  .secao {
    border-bottom: 1px solid var(--borda);
  }
  header {
    display: flex;
    align-items: center;
    gap: 0.4rem;
    padding-right: 0.5rem;
  }
  .titulo {
    flex: 1;
    display: flex;
    align-items: center;
    gap: 0.4rem;
    padding: 0.6rem 0.75rem;
    border: none;
    background: none;
    color: var(--texto);
    font-weight: 600;
    font-size: 0.92em;
    text-align: left;
    cursor: pointer;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  .seta {
    display: inline-block;
    transition: transform 0.15s;
    color: var(--texto-3);
  }
  .aberta .seta {
    transform: rotate(90deg);
  }
  .corpo {
    padding: 0 0.75rem 0.85rem;
    display: flex;
    flex-direction: column;
    gap: 0.6rem;
  }
</style>
