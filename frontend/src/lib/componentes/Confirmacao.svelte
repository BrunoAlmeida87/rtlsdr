<script lang="ts">
  import { confirmacao } from '../app/confirmacao.svelte';
  import Dialogo from './Dialogo.svelte';

  const p = $derived(confirmacao.atual);
</script>

<Dialogo titulo={p?.titulo ?? ''} aberto={p !== null} aoFechar={() => p?.responder(false)}>
  {#if p}
    <p class="mensagem">{p.mensagem}</p>
    {#if p.detalhe}<p class="dica">{p.detalhe}</p>{/if}
  {/if}
  {#snippet acoes()}
    <button class="botao" onclick={() => p?.responder(false)}>{p?.cancelar ?? 'Cancelar'}</button>
    <button class="botao {p?.perigo ? 'perigo' : 'primario'}" onclick={() => p?.responder(true)}>
      {p?.confirmar ?? 'Confirmar'}
    </button>
  {/snippet}
</Dialogo>

<style>
  .mensagem {
    margin: 0 0 0.5rem;
    font-size: 1.02em;
  }
  .dica {
    margin: 0;
    white-space: pre-line;
    overflow-wrap: anywhere;
  }
</style>
