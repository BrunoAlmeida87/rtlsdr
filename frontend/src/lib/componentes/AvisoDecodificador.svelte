<script lang="ts">
  /** Aviso mostrado nas abas quando o programa externo de que elas dependem não está instalado. */
  import { onMount } from 'svelte';
  import { decodificadores } from '../app/decodificadores.svelte';
  import { roteador } from '../app/rotas.svelte';
  import TextoComLinks from './TextoComLinks.svelte';

  interface Props {
    id: string;
  }
  let { id }: Props = $props();

  onMount(() => {
    if (!decodificadores.lista) void decodificadores.carregar();
  });

  const d = $derived(decodificadores.porId(id));

  function abrirAssistente() {
    roteador.ir('configuracoes');
    setTimeout(() => document.getElementById('cfg-decodificadores')?.scrollIntoView({ behavior: 'smooth' }), 120);
  }
</script>

{#if d && !d.situacao.encontrado}
  <div class="caixa-aviso aviso-decodificador" role="note">
    <div>
      <strong>{d.situacao.erro ? `${d.programa.nome} não pode ser usado.` : `${d.programa.nome} não está instalado.`}</strong>
      <p class="dica">
        {#if d.situacao.erro}<TextoComLinks texto={d.situacao.erro} />{:else}Esta aba usa o {d.programa.nome} ({d.programa.licenca}) para decodificar o sinal.{/if}
        {#if d.download_disponivel && !d.situacao.erro}O assistente baixa a versão {d.programa.versao} oficial e confere o arquivo.{/if}
      </p>
    </div>
    <button class="botao primario" onclick={abrirAssistente}>Abrir o assistente</button>
  </div>
{:else if d?.situacao.versao_diferente}
  <p class="dica versao">
    Usando {d.programa.nome} {d.situacao.versao ?? '(versão desconhecida)'}; o SDR Studio foi testado com a {d.programa.versao}.
  </p>
{/if}

<style>
  .aviso-decodificador {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.8rem;
    flex-wrap: wrap;
  }
  .aviso-decodificador p {
    margin: 0.2rem 0 0;
  }
  .versao {
    margin: 0;
  }
</style>
