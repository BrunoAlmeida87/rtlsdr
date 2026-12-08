<script lang="ts">
  /** Mensagens do programa externo (AIS-catcher, rtl_433) e do SDR Studio sobre ele, para diagnóstico. */
  import { onMount } from 'svelte';
  import { api, mensagemDeErro } from '../api/cliente';
  import type { LinhaRegistro, SituacaoProcesso } from '../api/tipos-abas';
  import { avisos } from '../app/avisos.svelte';
  import { bytes } from '../util/unidades';

  interface Props {
    aba: string;
    processo: SituacaoProcesso | null;
  }
  let { aba, processo }: Props = $props();
  let linhas = $state<LinhaRegistro[]>([]);
  let automatico = $state(true);
  let caixa = $state<HTMLPreElement>();

  async function carregar() {
    try {
      linhas = (await api.get<{ linhas: LinhaRegistro[] }>(`/api/${aba}/registro`)).linhas;
      queueMicrotask(() => caixa && (caixa.scrollTop = caixa.scrollHeight));
    } catch (e) {
      const m = mensagemDeErro(e);
      avisos.erro(m.mensagem, m.dica);
    }
  }

  onMount(() => {
    void carregar();
    const t = setInterval(() => automatico && carregar(), 3000);
    return () => clearInterval(t);
  });

  async function copiar() {
    const texto = linhas.map((l) => `${new Date(l.instante * 1000).toLocaleTimeString('pt-BR')} [${l.fonte}] ${l.texto}`).join('\n');
    try {
      await navigator.clipboard.writeText(texto);
      avisos.sucesso('Registro copiado.');
    } catch {
      avisos.erro('Não foi possível copiar (o navegador bloqueou a área de transferência).');
    }
  }

  const ESTADOS: Record<string, string> = {
    parado: 'parado',
    rodando: 'rodando',
    reiniciando: 'reiniciando',
    falhou: 'falhou',
  };
</script>

<div class="registro">
  {#if processo}
    <dl>
      <dt>Programa</dt>
      <dd>{processo.nome} — {ESTADOS[processo.estado] ?? processo.estado}{processo.pid ? ` (PID ${processo.pid})` : ''}</dd>
      <dt>Reinícios</dt>
      <dd>{processo.reinicios}{processo.codigo_saida !== null ? ` · último código de saída ${processo.codigo_saida}` : ''}</dd>
      <dt>Mensagens</dt>
      <dd>{processo.linhas_dados.toLocaleString('pt-BR')} decodificadas</dd>
      {#if processo.rtl_tcp}
        <dt>Sinal enviado</dt>
        <dd>
          {processo.rtl_tcp.conectado ? 'conectado' : 'aguardando conexão'} · {bytes(processo.rtl_tcp.bytes_enviados)}
          {processo.rtl_tcp.blocos_perdidos ? ` · ${processo.rtl_tcp.blocos_perdidos} blocos perdidos` : ''}
        </dd>
      {/if}
      {#if processo.comando.length}
        <dt>Comando</dt>
        <dd class="mono comando">{processo.comando.join(' ')}</dd>
      {/if}
    </dl>
  {/if}
  <div class="acoes">
    <label><input type="checkbox" bind:checked={automatico} /> Atualizar sozinho</label>
    <button class="botao pequeno" onclick={carregar}>Atualizar</button>
    <button class="botao pequeno" onclick={copiar} disabled={!linhas.length}>Copiar</button>
  </div>
  <pre bind:this={caixa}>{#if linhas.length === 0}Nenhuma mensagem ainda.{:else}{#each linhas as l, i (i)}<span class="hora">{new Date(l.instante * 1000).toLocaleTimeString('pt-BR')}</span> <span class="fonte" class:nosso={l.fonte === 'sdrstudio'}>[{l.fonte}]</span> {l.texto}
{/each}{/if}</pre>
</div>

<style>
  .registro {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    min-height: 0;
    flex: 1;
  }
  dl {
    display: grid;
    grid-template-columns: max-content 1fr;
    gap: 0.15rem 0.8rem;
    margin: 0;
    font-size: 0.86em;
  }
  dt {
    color: var(--texto-2);
  }
  dd {
    margin: 0;
    overflow-wrap: anywhere;
  }
  .comando {
    font-size: 0.85em;
    color: var(--texto-2);
  }
  .acoes {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    font-size: 0.88em;
  }
  .acoes label {
    flex: 1;
    display: flex;
    gap: 0.3rem;
    align-items: center;
  }
  pre {
    flex: 1;
    min-height: 160px;
    overflow: auto;
    margin: 0;
    padding: 0.55rem;
    background: var(--fundo);
    border: 1px solid var(--borda);
    border-radius: var(--raio-p);
    font-size: 0.76rem;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }
  .hora {
    color: var(--texto-3);
  }
  .fonte {
    color: var(--texto-2);
  }
  .fonte.nosso {
    color: var(--destaque);
  }
</style>
