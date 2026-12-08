<script lang="ts">
  import { api, mensagemDeErro } from '../../lib/api/cliente';
  import type { Leitura, Sensor } from '../../lib/api/tipos-abas';
  import { avisos } from '../../lib/app/avisos.svelte';
  import { confirmar } from '../../lib/app/confirmacao.svelte';
  import GraficoLinha from '../../lib/graficos/GraficoLinha.svelte';
  import { dataHora, definicaoMedida, formatarMedida, medidaNoCartao, medidaTemGrafico, numero, ordenarMedidas } from '../../lib/util/unidades';
  import { abaSensores, nomeSensor } from './sensores.svelte';

  interface Props {
    sensor: Sensor;
    aoFechar: () => void;
  }
  let { sensor: s, aoFechar }: Props = $props();

  const PERIODOS = [
    { horas: 1, nome: '1 h' },
    { horas: 24, nome: '24 h' },
    { horas: 168, nome: '7 dias' },
    { horas: 720, nome: '30 dias' },
  ];
  let horas = $state(24);
  let leituras = $state<Leitura[] | null>(null);
  let apelido = $state('');
  let fim = $state(Date.now() / 1000);

  // Recarrega ao trocar de sensor ou de período, e a cada minuto.
  $effect(() => {
    const id = s.id;
    const h = horas;
    let cancelado = false;
    async function carregar() {
      try {
        const r = await api.get<{ leituras: Leitura[] }>(`/api/sensores/${encodeURIComponent(id)}/leituras?horas=${h}`);
        if (!cancelado) {
          leituras = r.leituras;
          fim = Date.now() / 1000;
        }
      } catch (e) {
        if (!cancelado) avisos.erro(mensagemDeErro(e).mensagem);
      }
    }
    leituras = null;
    void carregar();
    const t = setInterval(carregar, 60_000);
    return () => {
      cancelado = true;
      clearInterval(t);
    };
  });

  $effect(() => {
    apelido = s.apelido ?? '';
  });

  const series = $derived.by(() => {
    if (!leituras) return [];
    const chaves = new Set<string>();
    for (const l of leituras) for (const k of Object.keys(l)) if (k !== 'instante') chaves.add(k);
    return ordenarMedidas([...chaves])
      .filter((k) => medidaTemGrafico(k) && k !== 'temperature_F' && !k.startsWith('maybe_'))
      .map((k) => {
        const pontos = leituras!.filter((l) => typeof l[k] === 'number');
        return { chave: k, tempos: pontos.map((l) => l.instante), valores: pontos.map((l) => l[k]) };
      })
      .filter((serie) => serie.valores.length > 0);
  });

  async function salvarApelido(e: SubmitEvent) {
    e.preventDefault();
    await abaSensores.alterar(s.id, { apelido: apelido.trim() });
    avisos.sucesso('Apelido salvo.');
  }

  async function remover() {
    const ok = await confirmar({
      titulo: `Remover "${nomeSensor(s)}"?`,
      mensagem: 'Todas as leituras gravadas deste sensor serão apagadas. Se ele transmitir de novo, volta a aparecer como novo.',
      confirmar: 'Remover',
      perigo: true,
    });
    if (!ok) return;
    await abaSensores.remover(s.id);
    aoFechar();
  }

  const camposBrutos = $derived(Object.entries(s.dados ?? {}).filter(([k]) => k !== 'time'));
</script>

<div class="detalhe">
  <header>
    <div>
      <h3>{nomeSensor(s)}</h3>
      <span class="dica">{s.modelo}{s.identificador !== null ? ` · id ${s.identificador}` : ''}{s.canal !== null ? ` · canal ${s.canal}` : ''}</span>
    </div>
    <button class="botao icone pequeno" onclick={aoFechar} aria-label="Fechar">✕</button>
  </header>

  <form class="apelido" onsubmit={salvarApelido}>
    <input class="campo" maxlength="60" placeholder="Apelido (ex.: Varanda, Pneu dianteiro esq.)" bind:value={apelido} aria-label="Apelido do sensor" />
    <button class="botao" type="submit" disabled={apelido.trim() === (s.apelido ?? '')}>Salvar</button>
  </form>

  <div class="atuais">
    {#each ordenarMedidas(Object.keys(s.medidas ?? {})).filter((k) => medidaNoCartao(k) || k === 'battery_ok') as k (k)}
      <div class="medida">
        <span class="rotulo">{definicaoMedida(k).nome}</span>
        <strong>{formatarMedida(k, s.medidas[k])}</strong>
      </div>
    {/each}
  </div>
  <p class="dica">
    Última leitura {dataHora(s.ultimo, true)} · visto pela primeira vez {dataHora(s.primeiro)}
    {#if s.rssi !== null && s.rssi !== undefined} · sinal {numero(s.rssi, 1)} dB{/if}
    {#if s.snr !== null && s.snr !== undefined} · SNR {numero(s.snr, 1)} dB{/if}
  </p>

  <div class="periodos" role="radiogroup" aria-label="Período dos gráficos">
    {#each PERIODOS as p (p.horas)}
      <button class="botao pequeno" class:ativo={horas === p.horas} role="radio" aria-checked={horas === p.horas} onclick={() => (horas = p.horas)}>
        {p.nome}
      </button>
    {/each}
  </div>
  {#if leituras === null}
    <p class="dica">Carregando leituras…</p>
  {:else if series.length === 0}
    <p class="dica">Nenhuma leitura numérica gravada neste período.</p>
  {:else}
    {#each series as serie, i (serie.chave)}
      {@const def = definicaoMedida(serie.chave)}
      <GraficoLinha
        titulo={def.unidade ? `${def.nome} (${def.unidade})` : def.nome}
        tempos={serie.tempos}
        valores={serie.valores}
        inicio={fim - horas * 3600}
        {fim}
        cor={`var(--serie-${(i % 3) + 1})`}
        formatar={(v) => formatarMedida(serie.chave, v)}
      />
    {/each}
  {/if}

  <details>
    <summary>Último pacote recebido (rtl_433)</summary>
    <dl class="brutos">
      {#each camposBrutos as [k, v] (k)}
        <dt class="mono">{k}</dt>
        <dd class="mono">{typeof v === 'object' ? JSON.stringify(v) : String(v)}</dd>
      {/each}
    </dl>
  </details>

  <div class="acoes">
    <button class="botao" onclick={() => abaSensores.alterar(s.id, { oculto: !s.oculto })}>
      {s.oculto ? 'Mostrar na lista' : 'Ocultar (vizinho, ruído...)'}
    </button>
    <button class="botao perigo" onclick={remover}>Remover</button>
  </div>
</div>

<style>
  .detalhe {
    display: flex;
    flex-direction: column;
    gap: 0.7rem;
    overflow: auto;
    min-height: 0;
    flex: 1;
    padding-bottom: 0.5rem;
  }
  header {
    display: flex;
    justify-content: space-between;
    gap: 0.5rem;
  }
  h3 {
    font-size: 1.1rem;
  }
  .apelido {
    display: flex;
    gap: 0.4rem;
  }
  .apelido input {
    flex: 1;
  }
  .atuais {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
    gap: 0.4rem;
  }
  .medida {
    display: flex;
    flex-direction: column;
    padding: 0.4rem 0.55rem;
    background: var(--fundo-3);
    border-radius: var(--raio-p);
  }
  .medida .rotulo {
    margin: 0;
  }
  .medida strong {
    font-weight: 600;
    font-size: 1.05rem;
  }
  .periodos {
    display: flex;
    gap: 0.3rem;
  }
  p {
    margin: 0;
  }
  details summary {
    cursor: pointer;
    color: var(--texto-2);
    font-size: 0.9em;
  }
  .brutos {
    display: grid;
    grid-template-columns: max-content 1fr;
    gap: 0.1rem 0.8rem;
    font-size: 0.8em;
    margin: 0.4rem 0 0;
  }
  .brutos dt {
    color: var(--texto-2);
  }
  .brutos dd {
    margin: 0;
    overflow-wrap: anywhere;
  }
  .acoes {
    display: flex;
    gap: 0.5rem;
    justify-content: space-between;
    flex-wrap: wrap;
  }
</style>
