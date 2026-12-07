<script lang="ts">
  import { untrack } from 'svelte';
  import { api, mensagemDeErro } from '../../lib/api/cliente';
  import { type ConfigDongle, type Dispositivo, GANHOS_R828D } from '../../lib/api/tipos';
  import { avisos } from '../../lib/app/avisos.svelte';
  import { confirmar } from '../../lib/app/confirmacao.svelte';
  import { estado as sistema } from '../../lib/app/sistema.svelte';
  import Alternar from '../../lib/componentes/Alternar.svelte';
  import { formatarFrequencia } from '../../lib/util/formatos';

  interface Props {
    dispositivo: Dispositivo;
    config: ConfigDongle;
    taxas: number[];
    padrao: boolean;
    aoMudar: () => void;
  }
  let { dispositivo: d, config, taxas, padrao, aoMudar }: Props = $props();

  // Cópia local para a tela responder na hora; sincronizada com a configuração abaixo.
  let local = $state<ConfigDongle>(untrack(() => ({ ...config })));
  let teste = $state<{ tuner: string; ganhos: number; emUso: boolean } | null>(null);
  let testando = $state(false);
  let temporizador: ReturnType<typeof setTimeout> | null = null;
  let pendentes: Partial<ConfigDongle> = {};

  $effect(() => {
    // Recebe mudanças feitas em outro lugar (ex.: ganho pelo Receptor).
    local = { ...config };
  });

  const ganhos = $derived(d.ganhos_db && d.ganhos_db.length > 0 ? d.ganhos_db : GANHOS_R828D);
  const indiceGanho = $derived(
    ganhos.reduce((m, g, i) => (Math.abs(g - local.ganho_db) < Math.abs(ganhos[m] - local.ganho_db) ? i : m), 0),
  );
  const simulado = $derived(d.tipo === 'simulador');

  function salvar(mudancas: Partial<ConfigDongle>, atraso = 0) {
    local = { ...local, ...mudancas };
    pendentes = { ...pendentes, ...mudancas };
    if (temporizador) clearTimeout(temporizador);
    temporizador = setTimeout(async () => {
      const envio = pendentes;
      pendentes = {};
      try {
        await sistema.alterarConfig({ dongles: { [d.id]: envio } });
      } catch (e) {
        const m = mensagemDeErro(e);
        avisos.erro(m.mensagem, m.dica);
        local = { ...config };
      }
    }, atraso);
  }

  async function usarComoPadrao() {
    try {
      await sistema.alterarConfig({ dispositivo_padrao: d.id });
      aoMudar();
    } catch (e) {
      avisos.erro(mensagemDeErro(e).mensagem);
    }
  }

  async function testar() {
    testando = true;
    teste = null;
    try {
      const r = await api.post<{ tuner: string; ganhos_db: number[]; em_uso: boolean }>(
        `/api/dispositivos/${encodeURIComponent(d.id)}/testar`,
      );
      teste = { tuner: r.tuner, ganhos: r.ganhos_db.length, emUso: r.em_uso };
      avisos.sucesso(`${d.nome}: comunicação OK (tuner ${r.tuner}).`);
    } catch (e) {
      const m = mensagemDeErro(e);
      avisos.erro(m.mensagem, m.dica);
    } finally {
      testando = false;
    }
  }

  async function alternarBiasTee(ligar: boolean) {
    if (ligar) {
      const ok = await confirmar({
        titulo: 'Ligar o bias-tee?',
        mensagem:
          'O bias-tee envia 4,5 V pelo conector da antena para alimentar um LNA ou antena ativa.',
        detalhe:
          'Ligue somente se houver um LNA/antena ativa conectado. Antenas em curto para corrente contínua (alguns dipolos com balun, loops, filtros com indutor à terra) podem drenar corrente demais e danificar o equipamento. Nunca ligue com o conector encostando em partes metálicas.',
        confirmar: 'Entendi, ligar',
        perigo: true,
      });
      if (!ok) return;
    }
    try {
      await api.post(`/api/dispositivos/${encodeURIComponent(d.id)}/bias-tee`, { ligado: ligar });
      aoMudar();
    } catch (e) {
      const m = mensagemDeErro(e);
      avisos.erro(m.mensagem, m.dica);
    }
  }
</script>

<article class="dongle cartao" class:padrao>
  <header>
    <div class="titulo">
      <h3>{local.apelido || d.nome}</h3>
      <div class="sub dica">
        {[d.nome, d.serial ? `nº de série ${d.serial}` : null, d.tuner ? `tuner ${d.tuner}` : null]
          .filter(Boolean)
          .join(' · ')}
      </div>
    </div>
    <div class="etiquetas">
      {#if padrao}<span class="etiqueta info">Padrão</span>{/if}
      {#if d.desconectado}
        <span class="etiqueta erro">Desconectado</span>
      {:else if !d.acessivel}
        <span class="etiqueta erro">Inacessível</span>
      {:else if d.consumidor_nome}
        <span class="etiqueta ok">Em uso: {d.consumidor_nome}</span>
      {:else}
        <span class="etiqueta">Livre</span>
      {/if}
      {#if d.bias_tee}<span class="etiqueta aviso">Bias-tee ligado</span>{/if}
    </div>
  </header>

  {#if d.erro}
    <div class="caixa-erro">
      <strong>{d.erro.mensagem}</strong>
      {#if d.erro.dica}<div class="dica">{d.erro.dica}</div>{/if}
    </div>
  {/if}

  {#if d.aberto && d.frequencia_hz}
    <p class="dica uso">
      Sintonizado em {formatarFrequencia(d.frequencia_hz)} a {((d.taxa_amostragem ?? 0) / 1e6).toLocaleString('pt-BR')} MS/s
    </p>
  {/if}

  <div class="campos">
    <label class="largo">
      <span class="rotulo">Apelido (para reconhecer quando houver mais de um)</span>
      <input class="campo" maxlength="60" value={local.apelido} placeholder={d.nome} onchange={(e) => salvar({ apelido: e.currentTarget.value.trim() })} />
    </label>

    <div class="largo ganho">
      <Alternar marcado={local.ganho_auto} rotulo="Ganho automático do tuner" aoMudar={(v) => salvar({ ganho_auto: v })} />
      <label>
        <span class="rotulo">Ganho manual: {local.ganho_db.toFixed(1)} dB</span>
        <input
          type="range"
          min="0"
          max={ganhos.length - 1}
          step="1"
          value={indiceGanho}
          disabled={local.ganho_auto}
          oninput={(e) => salvar({ ganho_db: ganhos[Number(e.currentTarget.value)] }, 250)}
        />
      </label>
    </div>

    <label>
      <span class="rotulo">Correção de frequência (PPM)</span>
      <input
        class="campo"
        type="number"
        min="-200"
        max="200"
        step="1"
        value={local.ppm}
        onchange={(e) => salvar({ ppm: Math.round(Number(e.currentTarget.value) || 0) })}
      />
      <span class="dica">O V4 usa cristal TCXO: normalmente 0 a 2.</span>
    </label>

    <label>
      <span class="rotulo">Taxa de amostragem</span>
      <select class="campo" value={local.taxa_amostragem} onchange={(e) => salvar({ taxa_amostragem: Number(e.currentTarget.value) })}>
        {#each taxas as t (t)}
          <option value={t}>
            {(t / 1e6).toLocaleString('pt-BR')} MS/s{t === 2_400_000 ? ' (recomendada)' : t > 2_400_000 ? ' (pode perder amostras)' : ''}
          </option>
        {/each}
      </select>
    </label>

    <div>
      <Alternar marcado={local.rtl_agc} rotulo="AGC digital do RTL2832U" aoMudar={(v) => salvar({ rtl_agc: v })} />
      <p class="dica">Normalmente desligado. Pode ajudar em sinais AM fortes.</p>
    </div>

    <div>
      <Alternar
        marcado={d.bias_tee}
        rotulo="Bias-tee (alimentação 4,5 V pela antena)"
        desativado={simulado || d.desconectado}
        aoMudar={alternarBiasTee}
      />
      <p class="dica">Só para LNA ou antena ativa. Desliga sozinho ao fechar o dongle.</p>
    </div>
  </div>

  <footer>
    <button class="botao" disabled={testando || d.desconectado} onclick={testar}>
      {testando ? 'Testando…' : 'Testar comunicação'}
    </button>
    {#if !padrao}
      <button class="botao" onclick={usarComoPadrao}>Usar como padrão</button>
    {/if}
    {#if teste}
      <span class="etiqueta ok">Tuner {teste.tuner} · {teste.ganhos} níveis de ganho{teste.emUso ? ' · em uso' : ''}</span>
    {/if}
  </footer>
</article>

<style>
  .dongle {
    display: flex;
    flex-direction: column;
    gap: 0.9rem;
  }
  .dongle.padrao {
    border-color: color-mix(in srgb, var(--destaque) 55%, var(--borda));
  }
  header {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 0.5rem;
  }
  h3 {
    font-size: 1.05rem;
  }
  .etiquetas {
    display: flex;
    flex-wrap: wrap;
    gap: 0.3rem;
    align-items: flex-start;
  }
  .uso {
    margin: 0;
  }
  .campos {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
    gap: 0.9rem 1.2rem;
  }
  .campos .largo {
    grid-column: 1 / -1;
  }
  .campos label {
    display: flex;
    flex-direction: column;
  }
  .campos .campo {
    width: 100%;
  }
  .campos p {
    margin: 0.25rem 0 0;
  }
  .ganho {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }
  footer {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.5rem;
  }
</style>
