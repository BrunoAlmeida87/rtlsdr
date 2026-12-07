<script lang="ts">
  /** Chave liga/desliga acessível. */
  interface Props {
    marcado: boolean;
    rotulo?: string;
    desativado?: boolean;
    aoMudar?: (v: boolean) => void;
    titulo?: string;
  }
  let { marcado, rotulo = '', desativado = false, aoMudar, titulo }: Props = $props();
</script>

<label class="alternar" class:desativado title={titulo}>
  <input
    type="checkbox"
    role="switch"
    checked={marcado}
    disabled={desativado}
    onchange={(e) => aoMudar?.((e.currentTarget as HTMLInputElement).checked)}
  />
  <span class="trilho" aria-hidden="true"><span class="botao-alt"></span></span>
  {#if rotulo}<span class="texto">{rotulo}</span>{/if}
</label>

<style>
  .alternar {
    display: inline-flex;
    align-items: center;
    gap: 0.5em;
    cursor: pointer;
    user-select: none;
  }
  .alternar.desativado {
    opacity: 0.5;
    cursor: not-allowed;
  }
  input {
    position: absolute;
    opacity: 0;
    width: 1px;
    height: 1px;
  }
  .trilho {
    position: relative;
    flex: none;
    width: 34px;
    height: 20px;
    border-radius: 999px;
    background: var(--fundo-4);
    border: 1px solid var(--borda);
    transition: background 0.15s;
  }
  .botao-alt {
    position: absolute;
    top: 2px;
    left: 2px;
    width: 14px;
    height: 14px;
    border-radius: 50%;
    background: var(--texto-2);
    transition:
      transform 0.15s,
      background 0.15s;
  }
  input:checked + .trilho {
    background: var(--destaque);
    border-color: var(--destaque);
  }
  input:checked + .trilho .botao-alt {
    transform: translateX(14px);
    background: #fff;
  }
  input:focus-visible + .trilho {
    outline: 2px solid var(--destaque);
    outline-offset: 2px;
  }
</style>
