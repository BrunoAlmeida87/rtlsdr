<script lang="ts">
  import type { Snippet } from 'svelte';

  interface Props {
    titulo: string;
    aberto: boolean;
    aoFechar: () => void;
    children: Snippet;
    acoes?: Snippet;
    largura?: string;
  }
  let { titulo, aberto, aoFechar, children, acoes, largura = '460px' }: Props = $props();
  let dialogo = $state<HTMLDialogElement>();

  $effect(() => {
    if (!dialogo) return;
    if (aberto && !dialogo.open) dialogo.showModal();
    else if (!aberto && dialogo.open) dialogo.close();
  });
</script>

<dialog
  bind:this={dialogo}
  style:max-width={largura}
  onclose={() => aberto && aoFechar()}
  onclick={(e) => e.target === dialogo && aoFechar()}
>
  <div class="conteudo">
    <h2>{titulo}</h2>
    <div class="corpo">{@render children()}</div>
    {#if acoes}<div class="acoes">{@render acoes()}</div>{/if}
  </div>
</dialog>

<style>
  dialog {
    width: calc(100vw - 2rem);
    padding: 0;
    border: 1px solid var(--borda);
    border-radius: 12px;
    background: var(--fundo-2);
    color: var(--texto);
    box-shadow: var(--sombra);
  }
  dialog::backdrop {
    background: rgba(0, 0, 0, 0.55);
    backdrop-filter: blur(2px);
  }
  .conteudo {
    padding: 1.2rem 1.3rem 1.1rem;
  }
  h2 {
    font-size: 1.15rem;
    margin-bottom: 0.7rem;
  }
  .corpo {
    color: var(--texto);
  }
  .acoes {
    display: flex;
    justify-content: flex-end;
    flex-wrap: wrap;
    gap: 0.5rem;
    margin-top: 1.2rem;
  }
</style>
