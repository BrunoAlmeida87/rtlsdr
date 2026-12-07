<script lang="ts">
  import { onMount } from 'svelte';
  import { api, mensagemDeErro } from '../../lib/api/cliente';
  import type { EstadoReceptor, Memoria } from '../../lib/api/tipos';
  import { avisos } from '../../lib/app/avisos.svelte';
  import { confirmar } from '../../lib/app/confirmacao.svelte';
  import Dialogo from '../../lib/componentes/Dialogo.svelte';
  import { formatarFrequencia, formatarLargura } from '../../lib/util/formatos';

  interface Props {
    estado: EstadoReceptor | null;
    nomeSugerido: string;
    aoEscolher: (m: Memoria) => void;
  }
  let { estado, nomeSugerido, aoEscolher }: Props = $props();

  let memorias = $state<Memoria[]>([]);
  let filtro = $state('');
  let soFavoritas = $state(false);
  let edicao = $state<{ id: number | null; nome: string; grupo: string } | null>(null);

  const visiveis = $derived(
    memorias.filter(
      (m) =>
        (!soFavoritas || m.favorito) &&
        (filtro === '' ||
          `${m.nome} ${m.grupo} ${m.frequencia_hz / 1e6}`.toLowerCase().includes(filtro.toLowerCase())),
    ),
  );
  const grupos = $derived([...new Set(memorias.map((m) => m.grupo).filter(Boolean))].sort());

  async function carregar() {
    try {
      memorias = (await api.get<{ memorias: Memoria[] }>('/api/receptor/memorias')).memorias;
    } catch (e) {
      avisos.erro(mensagemDeErro(e).mensagem);
    }
  }

  onMount(carregar);

  function novaMemoria() {
    edicao = { id: null, nome: nomeSugerido || formatarFrequencia(estado?.vfo_hz ?? 0), grupo: '' };
  }

  async function salvar(e: SubmitEvent) {
    e.preventDefault();
    if (!edicao) return;
    try {
      if (edicao.id === null) {
        if (!estado) return;
        await api.post('/api/receptor/memorias', {
          nome: edicao.nome.trim(),
          grupo: edicao.grupo.trim(),
          frequencia_hz: Math.round(estado.vfo_hz),
          modo: estado.modo,
          largura_hz: estado.largura_hz,
        });
        avisos.sucesso('Memória salva.');
      } else {
        await api.patch(`/api/receptor/memorias/${edicao.id}`, {
          nome: edicao.nome.trim(),
          grupo: edicao.grupo.trim(),
        });
      }
      edicao = null;
      await carregar();
    } catch (err) {
      const d = mensagemDeErro(err);
      avisos.erro(d.mensagem, d.dica);
    }
  }

  async function alternarFavorito(m: Memoria) {
    try {
      await api.patch(`/api/receptor/memorias/${m.id}`, { favorito: !m.favorito });
      await carregar();
    } catch (err) {
      avisos.erro(mensagemDeErro(err).mensagem);
    }
  }

  async function remover(m: Memoria) {
    const ok = await confirmar({
      titulo: 'Apagar memória',
      mensagem: `Apagar "${m.nome}" (${formatarFrequencia(m.frequencia_hz)})?`,
      confirmar: 'Apagar',
      perigo: true,
    });
    if (!ok) return;
    try {
      await api.delete(`/api/receptor/memorias/${m.id}`);
      await carregar();
    } catch (err) {
      avisos.erro(mensagemDeErro(err).mensagem);
    }
  }
</script>

<div class="memorias">
  <div class="topo">
    <input class="campo" type="search" placeholder="Procurar…" aria-label="Procurar memórias" bind:value={filtro} />
    <button class="botao pequeno" class:ativo={soFavoritas} title="Só favoritas" aria-pressed={soFavoritas} onclick={() => (soFavoritas = !soFavoritas)}>★</button>
    <button class="botao pequeno primario" disabled={!estado} onclick={novaMemoria} title="Salvar a frequência atual">+ Salvar</button>
  </div>
  {#if visiveis.length === 0}
    <p class="dica vazia">
      {memorias.length === 0 ? 'Nenhuma memória ainda. Sintonize uma estação e clique em "+ Salvar".' : 'Nada encontrado.'}
    </p>
  {:else}
    <ul>
      {#each visiveis as m (m.id)}
        <li class:atual={estado && Math.abs(estado.vfo_hz - m.frequencia_hz) < 1 && estado.modo === m.modo}>
          <button class="favorito" class:sim={m.favorito} aria-label={m.favorito ? 'Remover dos favoritos' : 'Marcar como favorita'} onclick={() => alternarFavorito(m)}>★</button>
          <button class="principal" onclick={() => aoEscolher(m)} title="Sintonizar">
            <span class="nome">{m.nome}</span>
            <span class="detalhe">
              {formatarFrequencia(m.frequencia_hz)} · {m.modo} · {formatarLargura(m.largura_hz)}{m.grupo ? ` · ${m.grupo}` : ''}
            </span>
          </button>
          <button class="acao" aria-label="Editar" title="Editar" onclick={() => (edicao = { id: m.id, nome: m.nome, grupo: m.grupo })}>✎</button>
          <button class="acao" aria-label="Apagar" title="Apagar" onclick={() => remover(m)}>🗑</button>
        </li>
      {/each}
    </ul>
  {/if}
</div>

<Dialogo titulo={edicao?.id === null ? 'Salvar memória' : 'Editar memória'} aberto={edicao !== null} aoFechar={() => (edicao = null)}>
  {#if edicao}
    <form id="form-memoria" class="form" onsubmit={salvar}>
      {#if edicao.id === null && estado}
        <p class="dica">{formatarFrequencia(estado.vfo_hz)} · {estado.modo} · {formatarLargura(estado.largura_hz)}</p>
      {/if}
      <label>
        <span class="rotulo">Nome</span>
        <input class="campo" bind:value={edicao.nome} maxlength="60" required />
      </label>
      <label>
        <span class="rotulo">Grupo (opcional)</span>
        <input class="campo" bind:value={edicao.grupo} maxlength="40" list="grupos-memoria" placeholder="Ex.: Aviação, FM local" />
        <datalist id="grupos-memoria">
          {#each grupos as g (g)}<option value={g}></option>{/each}
        </datalist>
      </label>
    </form>
  {/if}
  {#snippet acoes()}
    <button class="botao" onclick={() => (edicao = null)}>Cancelar</button>
    <button class="botao primario" type="submit" form="form-memoria">Salvar</button>
  {/snippet}
</Dialogo>

<style>
  .memorias {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }
  .topo {
    display: flex;
    gap: 4px;
  }
  .topo .campo {
    flex: 1;
    min-height: 26px;
    padding: 0.15em 0.5em;
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 2px;
    max-height: 320px;
    overflow: auto;
  }
  li {
    display: flex;
    align-items: center;
    gap: 2px;
    border-radius: var(--raio-p);
  }
  li:hover {
    background: var(--fundo-3);
  }
  li.atual {
    background: color-mix(in srgb, var(--destaque) 14%, transparent);
  }
  button {
    border: none;
    background: none;
    color: var(--texto);
    cursor: pointer;
  }
  .principal {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    padding: 0.3rem 0.2rem;
    text-align: left;
  }
  .nome {
    font-weight: 600;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    max-width: 100%;
  }
  .detalhe {
    color: var(--texto-2);
    font-size: 0.8em;
  }
  .favorito {
    color: var(--texto-3);
    font-size: 1rem;
    padding: 0 0.3rem;
  }
  .favorito.sim {
    color: #facc15;
  }
  .acao {
    color: var(--texto-2);
    padding: 0.2rem 0.35rem;
    opacity: 0;
  }
  li:hover .acao,
  .acao:focus-visible {
    opacity: 1;
  }
  @media (hover: none) {
    .acao {
      opacity: 1;
    }
  }
  .vazia {
    margin: 0;
  }
  .form {
    display: flex;
    flex-direction: column;
    gap: 0.7rem;
  }
  .form .campo {
    width: 100%;
  }
  .form p {
    margin: 0;
  }
</style>
