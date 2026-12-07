<script lang="ts">
  import { avisos } from '../app/avisos.svelte';

  const icones = { info: 'ℹ️', sucesso: '✅', aviso: '⚠️', erro: '⛔' } as const;
</script>

<div class="avisos" role="status" aria-live="polite">
  {#each avisos.lista as a (a.id)}
    <div class="aviso {a.nivel}">
      <span class="icone" aria-hidden="true">{icones[a.nivel] ?? 'ℹ️'}</span>
      <div class="texto">
        <div>{a.mensagem}</div>
        {#if a.dica}<div class="dica">{a.dica}</div>{/if}
      </div>
      <button class="fechar" aria-label="Fechar aviso" onclick={() => avisos.fechar(a.id)}>×</button>
    </div>
  {/each}
</div>

<style>
  .avisos {
    position: fixed;
    right: 1rem;
    bottom: 1rem;
    z-index: 1000;
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    max-width: min(420px, calc(100vw - 2rem));
    pointer-events: none;
  }
  .aviso {
    pointer-events: auto;
    display: flex;
    align-items: flex-start;
    gap: 0.6rem;
    padding: 0.7rem 0.6rem 0.7rem 0.8rem;
    border-radius: var(--raio);
    background: var(--fundo-2);
    border: 1px solid var(--borda);
    border-left: 4px solid var(--destaque);
    box-shadow: var(--sombra);
    animation: entrar 0.18s ease-out;
  }
  .aviso.sucesso {
    border-left-color: var(--sucesso);
  }
  .aviso.aviso {
    border-left-color: var(--aviso);
  }
  .aviso.erro {
    border-left-color: var(--erro);
  }
  .texto {
    flex: 1;
    min-width: 0;
  }
  .dica {
    margin-top: 0.2rem;
  }
  .fechar {
    border: none;
    background: none;
    color: var(--texto-2);
    font-size: 1.2rem;
    line-height: 1;
    cursor: pointer;
    padding: 0 0.2rem;
  }
  @keyframes entrar {
    from {
      transform: translateY(8px);
      opacity: 0;
    }
  }
</style>
