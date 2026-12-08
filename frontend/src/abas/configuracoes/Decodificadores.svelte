<script lang="ts">
  /**
   * Assistente dos programas externos: mostra o que está instalado, baixa a versão oficial
   * (Windows x64, com SHA-256 conferido) ou aceita o caminho de um executável já existente.
   */
  import { onMount } from 'svelte';
  import type { Decodificador } from '../../lib/api/tipos-abas';
  import { confirmar } from '../../lib/app/confirmacao.svelte';
  import { decodificadores } from '../../lib/app/decodificadores.svelte';
  import { ABAS } from '../../lib/app/rotas.svelte';
  import { estado } from '../../lib/app/sistema.svelte';
  import TextoComLinks from '../../lib/componentes/TextoComLinks.svelte';
  import { bytes } from '../../lib/util/unidades';

  let editando = $state<string | null>(null);
  let caminho = $state('');
  let argumentos = $state('');

  const local = $derived(estado.sessao?.local ?? false);

  onMount(() => void decodificadores.carregar(true));

  const ORIGENS: Record<string, string> = {
    instalado: 'instalado pelo SDR Studio',
    configurado: 'caminho escolhido por você',
    sistema: 'encontrado no sistema (PATH)',
  };

  function nomeAba(id: string): string {
    return ABAS.find((a) => a.id === id)?.nome ?? id;
  }

  async function instalar(d: Decodificador) {
    const p = d.programa;
    if (!p.pacote) return;
    const ok = await confirmar({
      titulo: `Baixar e instalar ${p.nome} ${p.versao}?`,
      mensagem: `O SDR Studio vai baixar o pacote oficial do ${p.nome} (${bytes(p.pacote.tamanho)}), conferir a assinatura SHA-256 e instalá-lo na pasta de dados do programa.`,
      detalhe: `Origem: ${p.pacote.url}\nSHA-256 esperado: ${p.pacote.sha256}\nLicença: ${p.licenca} — ${p.site}`,
      confirmar: 'Baixar e instalar',
    });
    if (ok) await decodificadores.instalar(p.id);
  }

  function editar(d: Decodificador) {
    editando = d.programa.id;
    caminho = d.caminho_configurado;
    argumentos = d.argumentos_extras;
  }

  async function salvar(e: SubmitEvent, id: string) {
    e.preventDefault();
    if (await decodificadores.definir(id, caminho, argumentos)) editando = null;
  }

  function progresso(d: Decodificador): number {
    const i = d.instalacao;
    if (!i || !i.total) return 0;
    return Math.min(100, Math.round((i.recebido / i.total) * 100));
  }
</script>

<div class="decodificadores">
  <div class="cabecalho">
    <p class="dica">
      Aviões usam o decodificador próprio do SDR Studio. Navios e Sensores usam programas livres reconhecidos, que o
      SDR Studio controla em segundo plano e alimenta com o sinal do dongle.
    </p>
    <button class="botao" onclick={() => decodificadores.carregar(true)} disabled={decodificadores.carregando}>
      {decodificadores.carregando ? 'Verificando…' : '🔄 Verificar de novo'}
    </button>
  </div>

  {#if !local}
    <p class="caixa-info dica">
      Por segurança, instalar ou trocar o executável dos decodificadores só é possível no próprio computador onde o
      SDR Studio está rodando.
    </p>
  {/if}

  {#each decodificadores.lista?.decodificadores ?? [] as d (d.programa.id)}
    {@const p = d.programa}
    {@const s = d.situacao}
    {@const i = d.instalacao}
    {@const instalando = i?.etapa === 'baixando' || i?.etapa === 'conferindo'}
    <article class="cartao decodificador" data-programa={p.id}>
      <header>
        <div>
          <h3>{p.nome} <span class="versao">{p.versao}</span></h3>
          <p class="dica">{p.descricao} Usado em: {p.abas.map(nomeAba).join(', ')}.</p>
        </div>
        {#if s.encontrado}
          <span class="etiqueta {s.versao_diferente ? 'aviso' : 'ok'}">
            {s.versao_diferente ? `Versão ${s.versao ?? '?'}` : 'Pronto'}
          </span>
        {:else}
          <span class="etiqueta erro">Não instalado</span>
        {/if}
      </header>

      {#if s.encontrado}
        <dl>
          <dt>Executável</dt>
          <dd class="mono">{s.caminho}</dd>
          <dt>Origem</dt>
          <dd>{s.origem ? ORIGENS[s.origem] : '—'}</dd>
          <dt>Versão</dt>
          <dd>
            {s.versao ?? 'não identificada'}
            {#if s.versao_diferente}<span class="dica"> · o SDR Studio foi testado com a {s.versao_esperada}</span>{/if}
          </dd>
          {#if d.argumentos_extras}<dt>Opções extras</dt><dd class="mono">{d.argumentos_extras}</dd>{/if}
        </dl>
      {:else if s.erro}
        <p class="caixa-erro dica"><TextoComLinks texto={s.erro} /></p>
      {/if}

      {#if instalando && i}
        <div class="progresso" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow={progresso(d)} aria-label="Baixando {p.nome}">
          <div class="barra-progresso" style:width="{progresso(d)}%"></div>
        </div>
        <p class="dica">
          {i.etapa === 'conferindo' ? 'Conferindo o arquivo…' : `Baixando… ${bytes(i.recebido)}${i.total ? ` de ${bytes(i.total)}` : ''}`}
        </p>
      {:else if i?.etapa === 'erro' && i.erro}
        <div class="caixa-erro">
          <strong>{i.erro.mensagem}</strong>
          {#if i.erro.dica}<p class="dica">{i.erro.dica}</p>{/if}
        </div>
      {/if}

      <div class="acoes">
        {#if d.download_disponivel && p.pacote}
          <button class="botao {s.encontrado ? '' : 'primario'}" disabled={!local || instalando} onclick={() => instalar(d)}>
            {s.encontrado && s.origem === 'instalado' ? 'Reinstalar' : 'Baixar e instalar'} ({bytes(p.pacote.tamanho)})
          </button>
        {/if}
        <button class="botao" disabled={!local} onclick={() => editar(d)}>Usar outro executável…</button>
        <a class="botao" href={p.site} target="_blank" rel="noopener noreferrer">Site oficial ↗</a>
      </div>

      {#if !d.download_disponivel && !s.encontrado}
        <details open>
          <summary>Como instalar neste sistema</summary>
          <pre>{p.instrucoes_linux}</pre>
        </details>
      {/if}

      {#if editando === p.id}
        <form class="editar" onsubmit={(e) => salvar(e, p.id)}>
          <label>
            <span class="rotulo">Caminho do executável ou da pasta (vazio = automático)</span>
            <input class="campo mono" bind:value={caminho} placeholder={`C:\\Programas\\${p.nome}\\`} />
          </label>
          <label>
            <span class="rotulo">Opções extras para a linha de comando (avançado)</span>
            <input class="campo mono" bind:value={argumentos} placeholder={p.id === 'rtl_433' ? 'ex.: -R -12 (desliga o protocolo 12)' : ''} />
          </label>
          <p class="dica">
            As opções extras vão para o final do comando. Frequência, taxa e saída são definidas pelo SDR Studio;
            não as repita aqui.
          </p>
          <div class="acoes">
            <button class="botao" type="button" onclick={() => (editando = null)}>Cancelar</button>
            <button class="botao primario" type="submit">Salvar</button>
          </div>
        </form>
      {/if}
    </article>
  {:else}
    {#if decodificadores.carregando}<p class="dica">Verificando…</p>{/if}
  {/each}
</div>

<style>
  .decodificadores {
    display: flex;
    flex-direction: column;
    gap: 0.8rem;
  }
  .cabecalho {
    display: flex;
    gap: 1rem;
    align-items: flex-start;
    justify-content: space-between;
  }
  .cabecalho p {
    margin: 0;
  }
  .decodificador {
    display: flex;
    flex-direction: column;
    gap: 0.6rem;
  }
  header {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 0.8rem;
  }
  h3 {
    font-size: 1.05rem;
  }
  .versao {
    font-weight: 400;
    color: var(--texto-2);
    font-size: 0.9em;
  }
  header p {
    margin: 0.2rem 0 0;
  }
  dl {
    display: grid;
    grid-template-columns: max-content 1fr;
    gap: 0.2rem 1rem;
    margin: 0;
    font-size: 0.9em;
  }
  dt {
    color: var(--texto-2);
  }
  dd {
    margin: 0;
    overflow-wrap: anywhere;
  }
  .acoes {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
  }
  .acoes a {
    text-decoration: none;
  }
  .progresso {
    height: 8px;
    border-radius: 4px;
    background: var(--fundo-4);
    overflow: hidden;
  }
  .barra-progresso {
    height: 100%;
    background: var(--destaque);
    transition: width 0.25s;
  }
  p {
    margin: 0;
  }
  .caixa-erro p {
    margin-top: 0.3rem;
  }
  details summary {
    cursor: pointer;
    color: var(--texto-2);
  }
  pre {
    margin: 0.4rem 0 0;
    padding: 0.6rem;
    background: var(--fundo);
    border: 1px solid var(--borda);
    border-radius: var(--raio-p);
    font-size: 0.8rem;
    white-space: pre-wrap;
  }
  .editar {
    display: flex;
    flex-direction: column;
    gap: 0.55rem;
    border-top: 1px solid var(--borda);
    padding-top: 0.7rem;
  }
  .editar label {
    display: flex;
    flex-direction: column;
  }
  .editar .acoes {
    justify-content: flex-end;
  }
</style>
