<script lang="ts">
  import { mensagemDeErro } from '../../lib/api/cliente';
  import type { ConfigAvioes } from '../../lib/api/tipos-abas';
  import { avisos } from '../../lib/app/avisos.svelte';
  import { estado } from '../../lib/app/sistema.svelte';
  import Alternar from '../../lib/componentes/Alternar.svelte';
  import SeletorDongle from '../../lib/componentes/SeletorDongle.svelte';
  import { abaAvioes } from './avioes.svelte';

  const original = estado.config?.avioes as ConfigAvioes | undefined;
  let cfg = $state<ConfigAvioes>(structuredClone($state.snapshot(original) as ConfigAvioes));
  let salvando = $state(false);

  const PORTAS_PADRAO = { beast: 30005, avr: 30002, sbs: 30003 } as const;

  async function salvar(e: SubmitEvent) {
    e.preventDefault();
    salvando = true;
    try {
      await estado.alterarConfig({ avioes: $state.snapshot(cfg) });
      if (abaAvioes.conexao.rodando) {
        avisos.info('Ajustes salvos. Religando a aba para aplicar…');
        await abaAvioes.conexao.religar();
      } else {
        avisos.sucesso('Ajustes salvos.');
      }
    } catch (err) {
      const m = mensagemDeErro(err);
      avisos.erro(m.mensagem, m.dica);
    } finally {
      salvando = false;
    }
  }
</script>

{#if cfg}
  <form class="ajustes" onsubmit={salvar}>
    <fieldset>
      <legend>Fonte das mensagens</legend>
      <label class="opcao">
        <input type="radio" name="fonte" value="dongle" bind:group={cfg.fonte} />
        <span><strong>Dongle</strong> — decodificador interno em 1090 MHz</span>
      </label>
      <label class="opcao">
        <input type="radio" name="fonte" value="rede" bind:group={cfg.fonte} />
        <span><strong>Rede</strong> — outro receptor (dump1090, readsb...) neste ou em outro computador</span>
      </label>
      {#if cfg.fonte === 'dongle'}
        <SeletorDongle valor={cfg.dispositivo} aoMudar={(v) => (cfg.dispositivo = v)} />
      {:else}
        <div class="linha">
          <label class="cresce">
            <span class="rotulo">Endereço</span>
            <input class="campo" bind:value={cfg.rede_host} placeholder="127.0.0.1" required />
          </label>
          <label>
            <span class="rotulo">Formato</span>
            <select
              class="campo"
              bind:value={cfg.rede_formato}
              onchange={() => (cfg.rede_porta = PORTAS_PADRAO[cfg.rede_formato])}
            >
              <option value="beast">Beast (binário)</option>
              <option value="avr">AVR (texto)</option>
              <option value="sbs">SBS / BaseStation</option>
            </select>
          </label>
          <label class="porta">
            <span class="rotulo">Porta</span>
            <input class="campo" type="number" min="1" max="65535" bind:value={cfg.rede_porta} required />
          </label>
        </div>
        <p class="dica">Portas usuais do dump1090/readsb: Beast 30005, AVR 30002, SBS 30003.</p>
      {/if}
    </fieldset>

    <fieldset>
      <legend>Repassar para outros programas</legend>
      <p class="dica">
        O SDR Studio serve as mensagens nos mesmos formatos do dump1090, para Virtual Radar Server, PlanePlotter e
        similares. {estado.config?.acesso_remoto.ativo
          ? 'Com o acesso pela rede ligado, as portas ficam abertas para a rede local.'
          : 'Só neste computador (ligue o acesso pela rede para abrir à rede local).'}
      </p>
      {#each [['beast', 'Beast'], ['avr', 'AVR'], ['sbs', 'SBS (BaseStation)']] as [id, nome] (id)}
        {@const chave = `saida_${id}` as 'saida_beast' | 'saida_avr' | 'saida_sbs'}
        {@const porta = `porta_${id}` as 'porta_beast' | 'porta_avr' | 'porta_sbs'}
        <div class="linha saida">
          <Alternar marcado={cfg[chave]} rotulo={nome} aoMudar={(v) => (cfg[chave] = v)} />
          <input
            class="campo porta"
            type="number"
            min="1024"
            max="65535"
            bind:value={cfg[porta]}
            disabled={!cfg[chave]}
            aria-label="Porta {nome}"
          />
        </div>
      {/each}
    </fieldset>

    <fieldset>
      <legend>Exibição e histórico</legend>
      <div class="linha">
        <label>
          <span class="rotulo">Unidades</span>
          <select class="campo" bind:value={cfg.unidades}>
            <option value="aviacao">Aviação (ft, kt, NM)</option>
            <option value="metrico">Métrico (m, km/h, km)</option>
          </select>
        </label>
        <label>
          <span class="rotulo">Rastro (minutos)</span>
          <input class="campo" type="number" min="1" max="180" bind:value={cfg.rastro_minutos} />
        </label>
        <label>
          <span class="rotulo">Guardar histórico (dias)</span>
          <input class="campo" type="number" min="1" max="365" bind:value={cfg.historico_dias} />
        </label>
      </div>
    </fieldset>

    <div class="acoes">
      <button class="botao primario" type="submit" disabled={salvando}>
        {abaAvioes.conexao.rodando ? 'Salvar e religar' : 'Salvar'}
      </button>
    </div>
  </form>
{/if}

<style>
  .ajustes {
    display: flex;
    flex-direction: column;
    gap: 1rem;
    overflow: auto;
    min-height: 0;
    flex: 1;
  }
  fieldset {
    border: 1px solid var(--borda);
    border-radius: var(--raio-p);
    padding: 0.6rem 0.7rem 0.75rem;
    margin: 0;
    display: flex;
    flex-direction: column;
    gap: 0.55rem;
  }
  legend {
    font-weight: 600;
    padding: 0 0.3rem;
  }
  .opcao {
    display: flex;
    gap: 0.45rem;
    align-items: flex-start;
    cursor: pointer;
  }
  .linha {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    align-items: flex-end;
  }
  .linha label {
    display: flex;
    flex-direction: column;
  }
  .cresce {
    flex: 1;
    min-width: 140px;
  }
  .porta {
    width: 100px;
  }
  .saida {
    justify-content: space-between;
    align-items: center;
  }
  p {
    margin: 0;
  }
  .acoes {
    display: flex;
    justify-content: flex-end;
  }
</style>
