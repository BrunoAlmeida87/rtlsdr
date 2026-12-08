<script lang="ts">
  import { mensagemDeErro } from '../../lib/api/cliente';
  import type { ConfigNavios } from '../../lib/api/tipos-abas';
  import { avisos } from '../../lib/app/avisos.svelte';
  import { estado } from '../../lib/app/sistema.svelte';
  import SeletorDongle from '../../lib/componentes/SeletorDongle.svelte';
  import { abaNavios } from './navios.svelte';

  let cfg = $state<ConfigNavios | undefined>($state.snapshot(estado.config?.navios) as ConfigNavios | undefined);
  let salvando = $state(false);

  async function salvar(e: SubmitEvent) {
    e.preventDefault();
    if (!cfg) return;
    salvando = true;
    try {
      await estado.alterarConfig({ navios: $state.snapshot(cfg) });
      if (abaNavios.conexao.rodando) {
        avisos.info('Ajustes salvos. Religando a aba para aplicar…');
        await abaNavios.conexao.religar();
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
    <SeletorDongle valor={cfg.dispositivo} aoMudar={(v) => cfg && (cfg.dispositivo = v)} />
    <div class="linha">
      <label>
        <span class="rotulo">Unidades</span>
        <select class="campo" bind:value={cfg.unidades}>
          <option value="nautico">Náuticas (nós, milhas náuticas)</option>
          <option value="metrico">Métricas (km/h, km)</option>
        </select>
      </label>
      <label>
        <span class="rotulo">Rastro (minutos)</span>
        <input class="campo" type="number" min="5" max="1440" bind:value={cfg.rastro_minutos} />
      </label>
      <label>
        <span class="rotulo">Guardar histórico (dias)</span>
        <input class="campo" type="number" min="1" max="365" bind:value={cfg.historico_dias} />
      </label>
    </div>
    <p class="dica">
      A decodificação é feita pelo AIS-catcher, nos canais A (161,975 MHz) e B (162,025 MHz) ao mesmo tempo. Ganho,
      PPM e bias-tee vêm do cartão do dongle em Configurações. Opções avançadas do AIS-catcher ficam em
      Configurações › Decodificadores.
    </p>
    <div class="acoes">
      <button class="botao primario" type="submit" disabled={salvando}>
        {abaNavios.conexao.rodando ? 'Salvar e religar' : 'Salvar'}
      </button>
    </div>
  </form>
{/if}

<style>
  .ajustes {
    display: flex;
    flex-direction: column;
    gap: 0.9rem;
    overflow: auto;
    min-height: 0;
    flex: 1;
  }
  .linha {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
  }
  .linha label {
    display: flex;
    flex-direction: column;
  }
  p {
    margin: 0;
  }
  .acoes {
    display: flex;
    justify-content: flex-end;
  }
</style>
