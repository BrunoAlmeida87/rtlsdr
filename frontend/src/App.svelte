<script lang="ts">
  import { onMount } from 'svelte';
  import AbaAvioes from './abas/avioes/AbaAvioes.svelte';
  import AbaConfiguracoes from './abas/configuracoes/AbaConfiguracoes.svelte';
  import AbaNavios from './abas/navios/AbaNavios.svelte';
  import AbaSensores from './abas/sensores/AbaSensores.svelte';
  import AbaReceptor from './abas/receptor/AbaReceptor.svelte';
  import { definirAoPerderSessao, mensagemDeErro } from './lib/api/cliente';
  import { abasAtivas } from './lib/app/abas-ativas.svelte';
  import { avisos } from './lib/app/avisos.svelte';
  import { ABAS, FASE_ATUAL, roteador } from './lib/app/rotas.svelte';
  import { estado } from './lib/app/sistema.svelte';
  import AbaFutura from './lib/componentes/AbaFutura.svelte';
  import Avisos from './lib/componentes/Avisos.svelte';
  import Confirmacao from './lib/componentes/Confirmacao.svelte';
  import Login from './lib/componentes/Login.svelte';
  import { receptor } from './lib/motor/receptor.svelte';
  import { formatarFrequencia } from './lib/util/formatos';

  let fase = $state<'carregando' | 'login' | 'pronto' | 'erro'>('carregando');
  let erroInicial = $state<{ mensagem: string; dica?: string | null } | null>(null);

  async function iniciar() {
    fase = 'carregando';
    try {
      const sessao = await estado.carregarSessao();
      if (!sessao.autenticado) {
        fase = 'login';
        return;
      }
      await estado.carregar();
      mostrarAvisosPendentes();
      estado.conectarEventos();
      void abasAtivas.carregar();
      receptor.conectar();
      fase = 'pronto';
    } catch (e) {
      erroInicial = mensagemDeErro(e);
      fase = 'erro';
    }
  }

  /** Avisos emitidos antes da página abrir (ex.: configuração corrompida e restaurada). */
  function mostrarAvisosPendentes() {
    const lista = estado.sistema?.avisos ?? [];
    let visto = 0;
    try {
      visto = Number(sessionStorage.getItem('sdrstudio.avisoVisto') ?? 0);
    } catch {
      /* ignore */
    }
    const limite = Math.max(visto, Date.now() / 1000 - 600);
    for (const a of lista) {
      if ((a.nivel === 'aviso' || a.nivel === 'erro') && (a.instante ?? 0) > limite) avisos.mostrar(a);
    }
    const ultimo = Math.max(visto, ...lista.map((a) => a.instante ?? 0));
    try {
      sessionStorage.setItem('sdrstudio.avisoVisto', String(ultimo));
    } catch {
      /* ignore */
    }
  }

  onMount(() => {
    definirAoPerderSessao(() => {
      fase = 'login';
    });
    void iniciar();
  });

  const abaAtual = $derived(ABAS.find((a) => a.id === roteador.atual) ?? ABAS[0]);
  const tocandoForaDoReceptor = $derived(receptor.rodando && roteador.atual !== 'receptor');
</script>

{#if fase === 'carregando'}
  <div class="tela-central"><div class="girando" aria-label="Carregando"></div></div>
{:else if fase === 'login'}
  <Login aoEntrar={iniciar} />
{:else if fase === 'erro'}
  <div class="tela-central">
    <div class="cartao erro-inicial">
      <h1>Não foi possível abrir o SDR Studio</h1>
      <p>{erroInicial?.mensagem}</p>
      {#if erroInicial?.dica}<p class="dica">{erroInicial.dica}</p>{/if}
      <button class="botao primario" onclick={iniciar}>Tentar de novo</button>
    </div>
  </div>
{:else}
  <div class="aplicacao">
    <header class="topo">
      <a class="marca" href="#/receptor" aria-label="SDR Studio — ir para o Receptor">
        <img src="/favicon.svg" alt="" width="26" height="26" />
        <span>SDR Studio</span>
      </a>
      <nav class="abas" aria-label="Abas">
        {#each ABAS as aba (aba.id)}
          <a
            href={`#/${aba.id}`}
            class="aba"
            class:atual={aba.id === roteador.atual}
            class:futura={aba.fase > FASE_ATUAL}
            aria-current={aba.id === roteador.atual ? 'page' : undefined}
            title={aba.fase > FASE_ATUAL ? `${aba.nome} — chega na fase ${aba.fase}` : aba.descricao}
          >
            <span class="icone" aria-hidden="true">{aba.icone}</span>
            <span class="nome">{aba.nome}</span>
          </a>
        {/each}
      </nav>
      <div class="situacao">
        {#if tocandoForaDoReceptor && receptor.estado}
          <a class="etiqueta info tocando" href="#/receptor" title="O Receptor continua ligado">
            📻 {formatarFrequencia(receptor.estado.vfo_hz)} · {receptor.estado.modo}
          </a>
        {/if}
        {#each ABAS.filter((a) => abasAtivas.ligada(a.id) && a.id !== roteador.atual) as aba (aba.id)}
          <a class="etiqueta ok tocando" href={`#/${aba.id}`} title={`${aba.nome} recebendo em segundo plano`}>
            {aba.icone} {aba.nome}
          </a>
        {/each}
        {#if estado.sistema?.simulador}
          <span class="etiqueta aviso" title="Sinais gerados por software, sem dongle">Simulador</span>
        {/if}
        <span
          class="conexao"
          class:ok={estado.conectado}
          title={estado.conectado ? 'Conectado ao SDR Studio' : 'Sem conexão — tentando de novo…'}
        >
          <span class="ponto" aria-hidden="true"></span>
          <span class="sr-only">{estado.conectado ? 'Conectado' : 'Desconectado'}</span>
        </span>
      </div>
    </header>

    {#if !estado.conectado}
      <div class="faixa-desconectado" role="alert">
        Sem conexão com o SDR Studio. Verifique se o programa está aberto — tentando reconectar…
      </div>
    {/if}

    <main class="conteudo">
      {#if abaAtual.id === 'receptor'}
        <AbaReceptor />
      {:else if abaAtual.id === 'avioes'}
        <AbaAvioes />
      {:else if abaAtual.id === 'navios'}
        <AbaNavios />
      {:else if abaAtual.id === 'sensores'}
        <AbaSensores />
      {:else if abaAtual.id === 'configuracoes'}
        <AbaConfiguracoes />
      {:else}
        <AbaFutura aba={abaAtual} />
      {/if}
    </main>
  </div>
{/if}

<Avisos />
<Confirmacao />

<style>
  .tela-central {
    height: 100%;
    display: grid;
    place-items: center;
    padding: 1rem;
  }
  .erro-inicial {
    max-width: 460px;
    display: flex;
    flex-direction: column;
    gap: 0.6rem;
  }
  .erro-inicial h1 {
    font-size: 1.2rem;
  }
  .erro-inicial p {
    margin: 0;
  }
  .girando {
    width: 36px;
    height: 36px;
    border-radius: 50%;
    border: 3px solid var(--fundo-4);
    border-top-color: var(--destaque);
    animation: girar 0.8s linear infinite;
  }
  @keyframes girar {
    to {
      transform: rotate(360deg);
    }
  }
  .aplicacao {
    height: 100%;
    display: flex;
    flex-direction: column;
  }
  .topo {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    padding: 0 0.75rem;
    min-height: 48px;
    background: var(--fundo-2);
    border-bottom: 1px solid var(--borda);
  }
  .marca {
    display: flex;
    align-items: center;
    gap: 0.45rem;
    font-weight: 700;
    color: var(--texto);
    text-decoration: none;
    white-space: nowrap;
  }
  .abas {
    flex: 1;
    display: flex;
    gap: 2px;
    overflow-x: auto;
    scrollbar-width: none;
    min-width: 0;
  }
  .abas::-webkit-scrollbar {
    display: none;
  }
  .aba {
    display: flex;
    align-items: center;
    gap: 0.35rem;
    padding: 0.55rem 0.7rem;
    color: var(--texto-2);
    text-decoration: none;
    white-space: nowrap;
    border-bottom: 2px solid transparent;
    border-radius: 4px 4px 0 0;
  }
  .aba:hover {
    color: var(--texto);
    background: var(--fundo-3);
  }
  .aba.atual {
    color: var(--texto);
    border-bottom-color: var(--destaque);
    font-weight: 600;
  }
  .aba.futura {
    opacity: 0.55;
  }
  .situacao {
    display: flex;
    align-items: center;
    gap: 0.5rem;
  }
  .tocando {
    text-decoration: none;
    white-space: nowrap;
  }
  .conexao .ponto {
    display: block;
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: var(--erro);
    box-shadow: 0 0 0 3px color-mix(in srgb, var(--erro) 25%, transparent);
  }
  .conexao.ok .ponto {
    background: var(--sucesso);
    box-shadow: 0 0 0 3px color-mix(in srgb, var(--sucesso) 25%, transparent);
  }
  .faixa-desconectado {
    padding: 0.45rem 0.9rem;
    background: color-mix(in srgb, var(--erro) 18%, var(--fundo-2));
    border-bottom: 1px solid var(--erro);
    font-size: 0.92em;
  }
  .conteudo {
    flex: 1;
    min-height: 0;
    overflow: auto;
  }
  /* Telas médias: abas que ainda não estão prontas mostram só o ícone (nome no balão). */
  @media (max-width: 1640px) {
    .aba.futura .nome {
      display: none;
    }
    .aba.futura {
      padding: 0.55rem 0.5rem;
    }
  }
  @media (max-width: 900px) {
    .aba .nome {
      display: none;
    }
    .aba.atual .nome {
      display: inline;
    }
    .marca span {
      display: none;
    }
    .tocando {
      display: none;
    }
  }
</style>
