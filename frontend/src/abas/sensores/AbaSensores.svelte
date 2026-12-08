<script lang="ts">
  import type { ConfigSensores } from '../../lib/api/tipos-abas';
  import { estado } from '../../lib/app/sistema.svelte';
  import AvisoDecodificador from '../../lib/componentes/AvisoDecodificador.svelte';
  import ControleAba from '../../lib/componentes/ControleAba.svelte';
  import RegistroProcesso from '../../lib/componentes/RegistroProcesso.svelte';
  import AjustesSensores from './AjustesSensores.svelte';
  import CartaoSensor from './CartaoSensor.svelte';
  import DetalheSensor from './DetalheSensor.svelte';
  import { abaSensores, ehTpms, nomeSensor } from './sensores.svelte';

  type Painel = 'sensor' | 'registro' | 'ajustes';
  let painel = $state<Painel>('sensor');
  let selecionado = $state<string | null>(null);
  let filtro = $state('');
  let mostrarOcultos = $state(false);
  let agora = $state(Date.now() / 1000);

  const conexao = abaSensores.conexao;
  const cfg = $derived(estado.config?.sensores as ConfigSensores | undefined);

  $effect(() => conexao.abrir());
  $effect(() => {
    void abaSensores.carregar();
    const t = setInterval(() => {
      agora = Date.now() / 1000;
    }, 5000);
    const r = setInterval(() => abaSensores.carregar(), 60_000);
    return () => {
      clearInterval(t);
      clearInterval(r);
    };
  });

  const todos = $derived(abaSensores.todos);
  const limiteHoras = $derived(cfg?.esquecer_apos_horas ?? 24);
  const visiveis = $derived.by(() => {
    const f = filtro.trim().toLowerCase();
    return todos.filter((s) => {
      if (s.oculto && !mostrarOcultos) return false;
      // Sensor que sumiu há muito tempo sai da tela (continua no banco até ser removido).
      if (agora - s.ultimo > limiteHoras * 3600 && s.id !== selecionado && !mostrarOcultos) return false;
      if (!f) return true;
      return (
        nomeSensor(s).toLowerCase().includes(f) ||
        s.modelo.toLowerCase().includes(f) ||
        (s.identificador ?? '').toLowerCase().includes(f)
      );
    });
  });
  const ambiente = $derived(visiveis.filter((s) => !ehTpms(s)));
  const pneus = $derived(visiveis.filter((s) => ehTpms(s)));
  const ocultos = $derived(todos.filter((s) => s.oculto).length);
  const sensorSelecionado = $derived(todos.find((s) => s.id === selecionado) ?? null);

  function selecionar(id: string) {
    selecionado = id;
    painel = 'sensor';
  }
</script>

<div class="aba-sensores">
  <div class="barra">
    <ControleAba conexao={conexao} rotuloLigar="Receber sensores" dispositivo={cfg && cfg.dispositivo !== 'auto' ? cfg.dispositivo : undefined}>
      {#if conexao.estado && conexao.rodando}
        <span class="resumo">
          {conexao.estado.frequencias_mhz.map((f) => `${f.toLocaleString('pt-BR')} MHz`).join(' / ')} ·
          <strong>{Object.keys(abaSensores.recentes).length}</strong> sensores nesta sessão ·
          <strong>{Object.values(abaSensores.recentes).reduce((t, s) => t + (s.pacotes ?? 0), 0)}</strong> pacotes
          {#if conexao.estado.mqtt.ativo} · MQTT {conexao.estado.mqtt.host}{/if}
        </span>
      {/if}
    </ControleAba>
    <AvisoDecodificador id="rtl_433" />
  </div>

  <div class="corpo">
    <section class="lista" aria-label="Sensores">
      <div class="filtros">
        <input class="campo" type="search" placeholder="Buscar por nome, modelo ou id" bind:value={filtro} aria-label="Buscar sensores" />
        <label><input type="checkbox" bind:checked={mostrarOcultos} /> Mostrar ocultos e antigos{ocultos ? ` (${ocultos} ocultos)` : ''}</label>
      </div>

      {#if todos.length === 0}
        <div class="inicio">
          <h2>Sensores sem fio em 433 / 315 MHz</h2>
          <p>
            Termômetros, estações meteorológicas, sensores de pneu (TPMS), medidores e outros aparelhos que transmitem
            nas faixas ISM. A decodificação é feita pelo <strong>rtl_433</strong>, que reconhece mais de 200 modelos.
          </p>
          <p class="dica">
            Ligue a aba e espere alguns minutos: a maioria dos sensores transmite a cada 30 a 60 segundos. Sensores
            de vizinhos também aparecem; use "Ocultar" para tirá-los da lista.
          </p>
        </div>
      {:else if visiveis.length === 0}
        <p class="dica">Nenhum sensor corresponde ao filtro.</p>
      {/if}

      {#if ambiente.length}
        <h3>Ambiente e outros ({ambiente.length})</h3>
        <div class="grade">
          {#each ambiente as s (s.id)}
            <CartaoSensor sensor={s} {agora} selecionado={s.id === selecionado} aoSelecionar={() => selecionar(s.id)} />
          {/each}
        </div>
      {/if}
      {#if pneus.length}
        <h3>Pneus — TPMS ({pneus.length})</h3>
        <p class="dica">
          Sensores de pressão de pneus de carros que passam perto. Cada um tem um id fixo; dê um apelido aos do seu
          carro para encontrá-los fácil.
        </p>
        <div class="grade">
          {#each pneus as s (s.id)}
            <CartaoSensor sensor={s} {agora} selecionado={s.id === selecionado} aoSelecionar={() => selecionar(s.id)} />
          {/each}
        </div>
      {/if}
    </section>

    <aside class="painel">
      <div class="seletor-painel" role="tablist" aria-label="Painéis">
        <button role="tab" aria-selected={painel === 'sensor'} class:ativo={painel === 'sensor'} onclick={() => (painel = 'sensor')}>Sensor</button>
        <button role="tab" aria-selected={painel === 'registro'} class:ativo={painel === 'registro'} onclick={() => (painel = 'registro')}>Registro</button>
        <button role="tab" aria-selected={painel === 'ajustes'} class:ativo={painel === 'ajustes'} onclick={() => (painel = 'ajustes')}>Ajustes</button>
      </div>
      <div class="conteudo-painel">
        {#if painel === 'sensor'}
          {#if sensorSelecionado}
            {#key sensorSelecionado.id}
              <DetalheSensor sensor={sensorSelecionado} aoFechar={() => (selecionado = null)} />
            {/key}
          {:else}
            <p class="dica vazio">Clique num sensor para ver os gráficos, dar um apelido ou ocultá-lo.</p>
          {/if}
        {:else if painel === 'registro'}
          <RegistroProcesso aba="sensores" processo={conexao.estado?.decodificador ?? null} />
        {:else}
          <AjustesSensores />
        {/if}
      </div>
    </aside>
  </div>
</div>

<style>
  .aba-sensores {
    height: 100%;
    display: flex;
    flex-direction: column;
    min-height: 0;
  }
  .barra {
    display: flex;
    flex-direction: column;
    gap: 0.4rem;
    padding: 0.55rem 0.75rem;
    border-bottom: 1px solid var(--borda);
    background: var(--fundo-2);
  }
  .resumo {
    font-size: 0.9em;
    color: var(--texto-2);
  }
  .resumo strong {
    color: var(--texto);
  }
  .corpo {
    flex: 1;
    min-height: 0;
    display: flex;
  }
  .lista {
    flex: 1;
    min-width: 0;
    overflow: auto;
    padding: 0.75rem;
    display: flex;
    flex-direction: column;
    gap: 0.7rem;
  }
  .filtros {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem 1rem;
    align-items: center;
    font-size: 0.9em;
  }
  .filtros input[type='search'] {
    flex: 1;
    min-width: 200px;
    max-width: 380px;
  }
  .filtros label {
    display: flex;
    gap: 0.3rem;
    align-items: center;
  }
  h3 {
    font-size: 0.92rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--texto-2);
    margin-top: 0.3rem;
  }
  .grade {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(230px, 1fr));
    gap: 0.6rem;
  }
  .inicio {
    max-width: 620px;
  }
  .inicio h2 {
    font-size: 1.15rem;
    margin-bottom: 0.5rem;
  }
  .inicio p,
  .lista > p {
    margin: 0 0 0.5rem;
  }
  .painel {
    width: 460px;
    flex: none;
    display: flex;
    flex-direction: column;
    border-left: 1px solid var(--borda);
    background: var(--fundo-2);
    min-height: 0;
  }
  .seletor-painel {
    display: flex;
    border-bottom: 1px solid var(--borda);
  }
  .seletor-painel button {
    flex: 1;
    border: none;
    background: none;
    padding: 0.55rem 0.3rem;
    color: var(--texto-2);
    cursor: pointer;
    border-bottom: 2px solid transparent;
  }
  .seletor-painel button.ativo {
    color: var(--texto);
    font-weight: 600;
    border-bottom-color: var(--destaque);
  }
  .conteudo-painel {
    flex: 1;
    min-height: 0;
    display: flex;
    flex-direction: column;
    padding: 0.6rem 0.7rem;
  }
  .vazio {
    text-align: center;
    margin-top: 2rem;
  }
  @media (max-width: 900px) {
    .corpo {
      flex-direction: column;
      overflow: auto;
    }
    .lista {
      overflow: visible;
    }
    .painel {
      width: auto;
      border-left: none;
      border-top: 1px solid var(--borda);
      min-height: 70vh;
    }
  }
</style>
