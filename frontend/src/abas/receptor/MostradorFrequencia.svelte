<script lang="ts">
  /**
   * Mostrador de frequência no estilo de rádio: cada dígito pode ser girado com a roda do
   * mouse ou clicado (metade de cima soma, metade de baixo subtrai). Clique duplo ou Enter
   * abre a digitação direta ("97,5", "1000k", "7.150 MHz"...).
   */
  import {
    FREQ_MAX_HZ,
    FREQ_MIN_HZ,
    digitosFrequencia,
    formatarFrequencia,
    interpretarFrequencia,
  } from '../../lib/util/formatos';

  interface Props {
    hz: number;
    aoMudar: (hz: number) => void;
    desativado?: boolean;
  }
  let { hz, aoMudar, desativado = false }: Props = $props();

  const TOTAL = 10;
  let editando = $state(false);
  let texto = $state('');
  let erro = $state(false);
  let campo = $state<HTMLInputElement>();

  const digitos = $derived(digitosFrequencia(hz, TOTAL));
  const primeiroSignificativo = $derived(digitos.findIndex((d) => d !== 0));

  function mudar(potencia: number, sentido: number) {
    const novo = Math.min(FREQ_MAX_HZ, Math.max(FREQ_MIN_HZ, hz + sentido * 10 ** potencia));
    aoMudar(novo);
  }

  function aoRolar(e: WheelEvent, potencia: number) {
    e.preventDefault();
    mudar(potencia, e.deltaY < 0 ? 1 : -1);
  }

  function aoClicar(e: MouseEvent, potencia: number) {
    const alvo = e.currentTarget as HTMLElement;
    const caixa = alvo.getBoundingClientRect();
    mudar(potencia, e.clientY < caixa.top + caixa.height / 2 ? 1 : -1);
  }

  function aoTeclaDigito(e: KeyboardEvent, potencia: number) {
    if (e.key === 'ArrowUp') {
      e.preventDefault();
      mudar(potencia, 1);
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      mudar(potencia, -1);
    } else if (e.key === 'Enter' || /^[0-9]$/.test(e.key)) {
      e.preventDefault();
      abrirEdicao(/^[0-9]$/.test(e.key) ? e.key : '');
    }
  }

  function abrirEdicao(inicial = '') {
    if (desativado) return;
    texto = inicial || String(hz / 1e6).replace('.', ',');
    erro = false;
    editando = true;
    queueMicrotask(() => {
      campo?.focus();
      if (!inicial) campo?.select();
    });
  }

  function confirmarEdicao() {
    const valor = interpretarFrequencia(texto);
    if (valor === null || valor < FREQ_MIN_HZ || valor > FREQ_MAX_HZ) {
      erro = true;
      return;
    }
    editando = false;
    aoMudar(valor);
  }
</script>

<div class="mostrador" class:desativado>
  {#if editando}
    <form
      class="edicao"
      onsubmit={(e) => {
        e.preventDefault();
        confirmarEdicao();
      }}
    >
      <input
        bind:this={campo}
        bind:value={texto}
        class="campo"
        class:erro
        aria-label="Frequência (MHz, ou com unidade: 640k, 1,2G)"
        inputmode="decimal"
        onkeydown={(e) => e.key === 'Escape' && (editando = false)}
        onblur={() => (editando = false)}
      />
      <span class="unidade">MHz</span>
    </form>
    {#if erro}
      <div class="dica-erro" role="alert">Frequência fora de 0,5 MHz a 1.766 MHz ou inválida</div>
    {/if}
  {:else}
    <div
      class="digitos"
      role="group"
      aria-label={`Frequência ${formatarFrequencia(hz)}. Duplo clique para digitar.`}
      ondblclick={() => abrirEdicao()}
    >
      {#each digitos as d, i (i)}
        {@const potencia = TOTAL - 1 - i}
        <button
          class="digito"
          class:apagado={i < primeiroSignificativo}
          disabled={desativado}
          tabindex={potencia === 3 ? 0 : -1}
          aria-label={`Dígito ${d}, casa de ${formatarFrequencia(10 ** potencia, 0)}`}
          onwheel={(e) => aoRolar(e, potencia)}
          onclick={(e) => aoClicar(e, potencia)}
          onkeydown={(e) => aoTeclaDigito(e, potencia)}>{d}</button
        >{#if potencia === 9 || potencia === 6 || potencia === 3}<span class="separador" class:apagado={i < primeiroSignificativo}>.</span>{/if}
      {/each}
      <span class="unidade">Hz</span>
    </div>
  {/if}
</div>

<style>
  .mostrador {
    position: relative;
    font-family: var(--mono);
  }
  .digitos {
    display: flex;
    align-items: baseline;
    padding: 0.1rem 0.4rem;
    border-radius: var(--raio-p);
    background: var(--fundo);
    border: 1px solid var(--borda);
  }
  .digito {
    border: none;
    background: none;
    padding: 0 0.02em;
    font-family: inherit;
    font-size: 1.75rem;
    font-weight: 600;
    line-height: 1.2;
    color: var(--texto);
    cursor: ns-resize;
    font-variant-numeric: tabular-nums;
  }
  .digito:hover {
    color: var(--destaque);
    background: var(--fundo-3);
    border-radius: 3px;
  }
  .digito:focus-visible {
    outline: 1px solid var(--destaque);
  }
  .apagado {
    color: var(--texto-3);
    opacity: 0.45;
  }
  .separador {
    font-size: 1.5rem;
    color: var(--texto-2);
    margin: 0 -0.05em;
  }
  .unidade {
    margin-left: 0.35rem;
    color: var(--texto-2);
    font-size: 0.85rem;
    font-family: var(--fonte);
  }
  .edicao {
    display: flex;
    align-items: center;
  }
  .edicao .campo {
    width: 12.5rem;
    font-family: var(--mono);
    font-size: 1.5rem;
    padding: 0.15rem 0.5rem;
  }
  .campo.erro {
    border-color: var(--erro);
  }
  .dica-erro {
    position: absolute;
    top: 100%;
    left: 0;
    z-index: 5;
    margin-top: 2px;
    padding: 0.25rem 0.5rem;
    background: var(--fundo-2);
    border: 1px solid var(--erro);
    border-radius: 4px;
    font-family: var(--fonte);
    font-size: 0.82rem;
    white-space: nowrap;
  }
  .desativado {
    opacity: 0.7;
  }
  @media (max-width: 600px) {
    .digito {
      font-size: 1.35rem;
    }
  }
</style>
