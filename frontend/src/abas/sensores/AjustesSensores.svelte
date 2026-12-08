<script lang="ts">
  import { mensagemDeErro } from '../../lib/api/cliente';
  import type { ConfigSensores } from '../../lib/api/tipos-abas';
  import { avisos } from '../../lib/app/avisos.svelte';
  import { estado } from '../../lib/app/sistema.svelte';
  import Alternar from '../../lib/componentes/Alternar.svelte';
  import SeletorDongle from '../../lib/componentes/SeletorDongle.svelte';
  import { abaSensores } from './sensores.svelte';

  let cfg = $state<ConfigSensores | undefined>($state.snapshot(estado.config?.sensores) as ConfigSensores | undefined);
  let senha = $state('');
  let outra = $state('');
  let salvando = $state(false);

  const FREQUENCIAS = [
    { mhz: 433.92, nome: '433,92 MHz', dica: 'estações meteorológicas, termômetros, controles' },
    { mhz: 315, nome: '315 MHz', dica: 'TPMS e controles de carros (padrão americano/asiático)' },
    { mhz: 915, nome: '915 MHz', dica: 'alguns sensores e medidores na faixa ISM 902–928 MHz' },
    { mhz: 868.3, nome: '868,3 MHz', dica: 'sensores europeus (pouco comum no Brasil)' },
  ];

  function alternar(mhz: number, ligado: boolean) {
    if (!cfg) return;
    const atuais = cfg.frequencias_mhz.filter((f) => f !== mhz);
    cfg.frequencias_mhz = ligado ? [...atuais, mhz] : atuais;
  }

  function acrescentar() {
    if (!cfg) return;
    const v = Number(outra.replace(',', '.'));
    if (!Number.isFinite(v) || v < 24 || v > 1766) {
      avisos.erro('Frequência inválida. Use MHz entre 24 e 1766 (ex.: 433,92).');
      return;
    }
    if (!cfg.frequencias_mhz.includes(v)) cfg.frequencias_mhz = [...cfg.frequencias_mhz, v];
    outra = '';
  }

  async function salvar(e: SubmitEvent) {
    e.preventDefault();
    if (!cfg) return;
    if (cfg.frequencias_mhz.length === 0) {
      avisos.erro('Escolha pelo menos uma frequência.');
      return;
    }
    if (cfg.frequencias_mhz.length > 4) {
      avisos.erro('No máximo 4 frequências (o rtl_433 alterna entre elas).');
      return;
    }
    salvando = true;
    try {
      const { mqtt_senha_definida: _definida, ...resto } = $state.snapshot(cfg);
      await estado.alterarConfig({ sensores: { ...resto, mqtt_senha: senha } });
      senha = '';
      cfg = $state.snapshot(estado.config?.sensores) as ConfigSensores;
      if (abaSensores.conexao.rodando) {
        avisos.info('Ajustes salvos. Religando a aba para aplicar…');
        await abaSensores.conexao.religar();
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
      <legend>Frequências</legend>
      {#each FREQUENCIAS as f (f.mhz)}
        <label class="opcao">
          <input type="checkbox" checked={cfg.frequencias_mhz.includes(f.mhz)} onchange={(e) => alternar(f.mhz, e.currentTarget.checked)} />
          <span><strong>{f.nome}</strong> <span class="dica">— {f.dica}</span></span>
        </label>
      {/each}
      {#each cfg.frequencias_mhz.filter((f) => !FREQUENCIAS.some((x) => x.mhz === f)) as f (f)}
        <label class="opcao">
          <input type="checkbox" checked onchange={() => alternar(f, false)} />
          <span><strong>{f.toLocaleString('pt-BR')} MHz</strong> <span class="dica">— personalizada</span></span>
        </label>
      {/each}
      <div class="linha">
        <input class="campo" inputmode="decimal" placeholder="Outra (MHz)" bind:value={outra} aria-label="Outra frequência em MHz" />
        <button class="botao" type="button" onclick={acrescentar} disabled={!outra.trim()}>Acrescentar</button>
      </div>
      {#if cfg.frequencias_mhz.length > 1}
        <label class="coluna">
          <span class="rotulo">Tempo em cada frequência (segundos)</span>
          <input class="campo curto" type="number" min="10" max="3600" bind:value={cfg.salto_segundos} />
        </label>
      {/if}
      <label class="coluna">
        <span class="rotulo">Taxa de amostragem</span>
        <select class="campo" bind:value={cfg.taxa_amostragem}>
          <option value={250000}>250 kS/s (padrão do rtl_433, mais leve)</option>
          <option value={1024000}>1,024 MS/s (sensores com desvio de frequência grande)</option>
        </select>
      </label>
      <SeletorDongle valor={cfg.dispositivo} aoMudar={(v) => cfg && (cfg.dispositivo = v)} />
    </fieldset>

    <fieldset>
      <legend>Lista e histórico</legend>
      <div class="linha">
        <label class="coluna">
          <span class="rotulo">Tirar da tela após (horas sem sinal)</span>
          <input class="campo curto" type="number" min="1" max="720" bind:value={cfg.esquecer_apos_horas} />
        </label>
        <label class="coluna">
          <span class="rotulo">Guardar leituras (dias)</span>
          <input class="campo curto" type="number" min="1" max="365" bind:value={cfg.historico_dias} />
        </label>
      </div>
    </fieldset>

    <fieldset>
      <legend>MQTT (Home Assistant, Node-RED...)</legend>
      <Alternar marcado={cfg.mqtt_ativo} rotulo="Publicar as leituras num servidor MQTT" aoMudar={(v) => cfg && (cfg.mqtt_ativo = v)} />
      {#if cfg.mqtt_ativo}
        <div class="linha">
          <label class="coluna cresce">
            <span class="rotulo">Servidor</span>
            <input class="campo" placeholder="192.168.0.10" bind:value={cfg.mqtt_host} required />
          </label>
          <label class="coluna">
            <span class="rotulo">Porta</span>
            <input class="campo curto" type="number" min="1" max="65535" bind:value={cfg.mqtt_porta} />
          </label>
        </div>
        <div class="linha">
          <label class="coluna cresce">
            <span class="rotulo">Usuário (opcional)</span>
            <input class="campo" autocomplete="off" bind:value={cfg.mqtt_usuario} />
          </label>
          <label class="coluna cresce">
            <span class="rotulo">Senha (opcional)</span>
            <input
              class="campo"
              type="password"
              autocomplete="new-password"
              placeholder={cfg.mqtt_senha_definida ? '•••••• (mantida)' : ''}
              bind:value={senha}
            />
          </label>
        </div>
        <label class="coluna">
          <span class="rotulo">Tópico base</span>
          <input class="campo" bind:value={cfg.mqtt_topico} pattern="[A-Za-z0-9_\-/]+" />
        </label>
        <p class="dica">
          O rtl_433 publica em <code>{cfg.mqtt_topico}/devices/…</code> e <code>{cfg.mqtt_topico}/events</code>. Usuário e
          senha não podem ter vírgulas nem espaços. A conexão não é criptografada: use só na rede de casa.
        </p>
      {/if}
    </fieldset>

    <div class="acoes">
      <button class="botao primario" type="submit" disabled={salvando}>
        {abaSensores.conexao.rodando ? 'Salvar e religar' : 'Salvar'}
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
  .coluna {
    display: flex;
    flex-direction: column;
  }
  .cresce {
    flex: 1;
    min-width: 140px;
  }
  .curto {
    width: 110px;
  }
  p {
    margin: 0;
  }
  .acoes {
    display: flex;
    justify-content: flex-end;
  }
</style>
