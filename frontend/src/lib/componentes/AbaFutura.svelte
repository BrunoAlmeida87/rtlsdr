<script lang="ts">
  import type { DefinicaoAba } from '../app/rotas.svelte';

  interface Props {
    aba: DefinicaoAba;
  }
  let { aba }: Props = $props();
</script>

<section class="futura">
  <div class="cartao">
    <div class="icone" aria-hidden="true">{aba.icone}</div>
    <h2>{aba.nome}</h2>
    <p>{aba.descricao}</p>
    <p class="etiqueta info">Chega na fase {aba.fase} do desenvolvimento</p>
    {#if !aba.noNavegador}
      <p class="dica">Esta aba usa decodificadores externos e só funciona no programa instalado.</p>
    {/if}
  </div>
</section>

<style>
  .futura {
    height: 100%;
    display: grid;
    place-items: center;
    padding: 1rem;
  }
  .cartao {
    max-width: 440px;
    text-align: center;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 0.5rem;
  }
  .icone {
    font-size: 2.6rem;
  }
  p {
    margin: 0;
    color: var(--texto-2);
  }
  .etiqueta {
    margin-top: 0.4rem;
  }
</style>
