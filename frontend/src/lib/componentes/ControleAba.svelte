<script lang="ts">
  /** Barra de controle das abas de segundo plano: ligar/desligar, situação e dongle em uso. */
  import type { Snippet } from 'svelte';
  import type { EstadoAbaBase } from '../api/tipos-abas';
  import type { ConexaoAba } from '../app/conexao-aba.svelte';
  import { duracao } from '../util/unidades';

  interface Props {
    conexao: ConexaoAba<EstadoAbaBase>;
    /** Texto do botão de ligar (ex.: "Receber aviões"). */
    rotuloLigar: string;
    dispositivo?: string;
    children?: Snippet;
  }
  let { conexao, rotuloLigar, dispositivo, children }: Props = $props();

  let agora = $state(Date.now() / 1000);
  $effect(() => {
    const t = setInterval(() => (agora = Date.now() / 1000), 1000);
    return () => clearInterval(t);
  });

  const e = $derived(conexao.estado);
  const situacao = $derived(e?.estado ?? 'parado');
  const TEXTOS: Record<string, { texto: string; classe: string }> = {
    parado: { texto: 'Desligada', classe: '' },
    iniciando: { texto: 'Ligando…', classe: 'info' },
    rodando: { texto: 'Recebendo', classe: 'ok' },
    erro: { texto: 'Erro', classe: 'erro' },
  };
</script>

<div class="controle">
  {#if conexao.rodando}
    <button class="botao" disabled={conexao.ocupado} onclick={() => conexao.parar()}>⏹ Desligar</button>
  {:else}
    <button class="botao primario" disabled={conexao.ocupado || !conexao.conectado} onclick={() => conexao.iniciar(dispositivo)}>
      ▶ {rotuloLigar}
    </button>
  {/if}
  <span class="etiqueta {TEXTOS[situacao]?.classe ?? ''}" data-estado={situacao}>{TEXTOS[situacao]?.texto ?? situacao}</span>
  {#if e?.dispositivo && conexao.rodando}
    <span class="dica" title="Dongle em uso por esta aba">📟 {e.dispositivo.nome}</span>
  {/if}
  {#if e?.iniciado_em && situacao === 'rodando'}
    <span class="dica">há {duracao(agora - e.iniciado_em)}</span>
  {/if}
  {#if children}{@render children()}{/if}
</div>
{#if e?.mensagem}
  <div class="mensagem" class:erro={situacao === 'erro'} role="status">{e.mensagem}</div>
{/if}

<style>
  .controle {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.45rem 0.7rem;
  }
  .mensagem {
    font-size: 0.88em;
    color: var(--texto-2);
    padding: 0.35rem 0.6rem;
    border-left: 3px solid var(--aviso);
    background: color-mix(in srgb, var(--aviso) 8%, transparent);
    border-radius: 0 var(--raio-p) var(--raio-p) 0;
  }
  .mensagem.erro {
    border-left-color: var(--erro);
    background: color-mix(in srgb, var(--erro) 10%, transparent);
    color: var(--texto);
  }
</style>
