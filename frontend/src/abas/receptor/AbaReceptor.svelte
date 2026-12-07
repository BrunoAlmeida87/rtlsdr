<script lang="ts">
  import { onDestroy, onMount } from 'svelte';
  import { api, mensagemDeErro } from '../../lib/api/cliente';
  import {
    type Banda,
    GANHOS_R828D,
    LARGURAS_LIMITES,
    LARGURAS_SUGERIDAS,
    type ListaDispositivos,
    MODOS,
    type Memoria,
    type Modo,
  } from '../../lib/api/tipos';
  import { avisos } from '../../lib/app/avisos.svelte';
  import { estado as sistema } from '../../lib/app/sistema.svelte';
  import Alternar from '../../lib/componentes/Alternar.svelte';
  import Secao from '../../lib/componentes/Secao.svelte';
  import { PALETAS } from '../../lib/espectro/paletas';
  import { receptor } from '../../lib/motor/receptor.svelte';
  import { formatarFrequencia, formatarLargura } from '../../lib/util/formatos';
  import ListaBandas from './ListaBandas.svelte';
  import ListaMemorias from './ListaMemorias.svelte';
  import Medidor from './Medidor.svelte';
  import MostradorFrequencia from './MostradorFrequencia.svelte';
  import PainelEspectro from './PainelEspectro.svelte';
  import PainelRDS from './PainelRDS.svelte';

  const PASSOS = [1, 10, 100, 500, 1_000, 5_000, 6_250, 8_330, 10_000, 12_500, 25_000, 50_000, 100_000, 200_000, 1_000_000];
  const TAMANHOS_FFT = [1024, 2048, 4096, 8192, 16384, 32768, 65536];
  const NOMES_MODO: Record<Modo, string> = {
    WFM: 'FM largo (radiodifusão)',
    NFM: 'FM estreito (rádio de voz)',
    AM: 'AM (aviação, ondas médias e curtas)',
    USB: 'Banda lateral superior (SSB)',
    LSB: 'Banda lateral inferior (SSB)',
    CW: 'Telegrafia (código Morse)',
  };

  let painel = $state<PainelEspectro>();
  let lateralAberta = $state(true);
  let picos = $state(false);
  let escalaAuto = $state(lerEscalaAuto());

  function lerEscalaAuto(): boolean {
    try {
      return localStorage.getItem('sdrstudio.escalaAuto') !== '0';
    } catch {
      return true;
    }
  }

  function definirEscalaAuto(v: boolean) {
    escalaAuto = v;
    try {
      localStorage.setItem('sdrstudio.escalaAuto', v ? '1' : '0');
    } catch {
      /* ignore */
    }
  }
  let ganhoDongle = $state<{ id: string; auto: boolean; db: number } | null>(null);
  let temporizadorGanho: ReturnType<typeof setTimeout> | null = null;
  let temporizadorExibicao: ReturnType<typeof setTimeout> | null = null;

  const est = $derived(receptor.estado);
  const med = $derived(receptor.medicao);
  const rodando = $derived(receptor.rodando);
  const cfgReceptor = $derived(sistema.config?.receptor);
  let paleta = $state('classica');
  let dbMin = $state(-105);
  let dbMax = $state(-25);
  let iniciouExibicao = false;

  $effect(() => {
    // Valores de exibição vêm da configuração salva (uma vez).
    if (cfgReceptor && !iniciouExibicao) {
      iniciouExibicao = true;
      paleta = cfgReceptor.paleta ?? 'classica';
      dbMin = cfgReceptor.db_min ?? -105;
      dbMax = cfgReceptor.db_max ?? -25;
    }
  });

  function salvarExibicao() {
    if (temporizadorExibicao) clearTimeout(temporizadorExibicao);
    temporizadorExibicao = setTimeout(() => {
      void sistema
        .alterarConfig({ receptor: { paleta, db_min: dbMin, db_max: dbMax } })
        .catch(() => undefined);
    }, 800);
  }

  function definirEscala(min: number, max: number, manual = true) {
    if (manual && escalaAuto) definirEscalaAuto(false);
    dbMin = Math.max(-150, Math.min(min, max - 10));
    dbMax = Math.min(10, Math.max(max, dbMin + 10));
    salvarExibicao();
  }

  // Ganho do dongle em uso (ou do padrão), lido da configuração.
  async function carregarGanho() {
    try {
      const lista = await api.get<ListaDispositivos>('/api/dispositivos?atualizar=false');
      const id = est?.dispositivo?.id ?? (lista.padrao !== 'auto' ? lista.padrao : lista.dispositivos[0]?.id);
      if (!id) return;
      const c = lista.config[id];
      if (c) ganhoDongle = { id, auto: c.ganho_auto, db: c.ganho_db };
    } catch {
      /* sem dongle: o controle fica escondido */
    }
  }

  $effect(() => {
    void est?.dispositivo?.id;
    void sistema.versaoDispositivos;
    void carregarGanho();
  });

  function mudarGanho(auto: boolean, db: number) {
    if (!ganhoDongle) return;
    ganhoDongle = { ...ganhoDongle, auto, db };
    const id = ganhoDongle.id;
    if (temporizadorGanho) clearTimeout(temporizadorGanho);
    temporizadorGanho = setTimeout(async () => {
      try {
        await sistema.alterarConfig({ dongles: { [id]: { ganho_auto: auto, ganho_db: db } } });
      } catch (e) {
        const d = mensagemDeErro(e);
        avisos.erro(d.mensagem, d.dica);
      }
    }, 250);
  }

  const indiceGanho = $derived(
    ganhoDongle ? GANHOS_R828D.reduce((m, g, i) => (Math.abs(g - ganhoDongle!.db) < Math.abs(GANHOS_R828D[m] - ganhoDongle!.db) ? i : m), 0) : 0,
  );

  function escolherBanda(b: Banda) {
    receptor.definirModo(b.modo);
    receptor.definirPasso(b.passo_hz);
    receptor.sintonizar(b.frequencia_hz);
  }

  function escolherMemoria(m: Memoria) {
    receptor.definirModo(m.modo);
    receptor.definirLargura(m.largura_hz);
    receptor.sintonizar(m.frequencia_hz);
  }

  function alternarLigado() {
    if (rodando) void receptor.parar();
    else void receptor.iniciar();
  }

  function aoTecla(e: KeyboardEvent) {
    const alvo = e.target as HTMLElement;
    if (alvo.closest('input, select, textarea, [contenteditable], dialog')) return;
    if (!est) return;
    const passo = est.passo_hz * (e.shiftKey ? 10 : 1);
    if (e.key === 'ArrowRight') {
      e.preventDefault();
      receptor.sintonizar(est.vfo_hz + passo);
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      receptor.sintonizar(est.vfo_hz - passo);
    } else if (e.key === '+' || e.key === '=') {
      painel?.zoom(2);
    } else if (e.key === '-') {
      painel?.zoom(0.5);
    } else if (e.key.toLowerCase() === 'm') {
      receptor.alternarMudo();
    }
  }

  onMount(() => {
    lateralAberta = window.innerWidth > 900;
    window.addEventListener('keydown', aoTecla);
  });
  onDestroy(() => window.removeEventListener('keydown', aoTecla));

  const opcoesLargura = $derived.by(() => {
    if (!est) return [];
    const lista = [...LARGURAS_SUGERIDAS[est.modo]];
    if (!lista.includes(est.largura_hz)) lista.push(est.largura_hz);
    return lista.sort((a, b) => a - b);
  });

  const textoEstado = $derived.by(() => {
    if (!receptor.conectado) return 'Conectando ao receptor…';
    if (!est) return '';
    switch (est.estado) {
      case 'parado':
        return est.mensagem ?? 'Receptor desligado';
      case 'iniciando':
        return 'Ligando o dongle…';
      case 'aguardando':
        return est.mensagem ?? 'Aguardando o dongle…';
      default:
        return est.dispositivo ? `Recebendo de ${est.dispositivo.nome}` : 'Recebendo';
    }
  });
</script>

<div class="receptor" class:lateral-fechada={!lateralAberta}>
  <div class="barra">
    <button
      class="botao liga"
      class:primario={!rodando}
      class:ligado={rodando}
      disabled={receptor.ocupado || !est}
      onclick={alternarLigado}
      title={rodando ? 'Desligar o receptor e liberar o dongle' : 'Ligar o receptor'}
    >
      <span aria-hidden="true">{rodando ? '■' : '▶'}</span>{rodando ? 'Desligar' : 'Ligar'}
    </button>

    {#if est}
      <MostradorFrequencia hz={est.vfo_hz} aoMudar={(hz) => receptor.sintonizar(hz)} />
    {/if}

    <div class="grupo-modos" role="radiogroup" aria-label="Modo de demodulação">
      {#each MODOS as m (m)}
        <button
          class="botao pequeno"
          class:ativo={est?.modo === m}
          role="radio"
          aria-checked={est?.modo === m}
          title={NOMES_MODO[m]}
          disabled={!est}
          onclick={() => receptor.definirModo(m)}>{m}</button
        >
      {/each}
    </div>

    {#if est}
      <label class="controle">
        <span class="rotulo">Largura</span>
        <select class="campo" value={est.largura_hz} onchange={(e) => receptor.definirLargura(Number(e.currentTarget.value))}>
          {#each opcoesLargura as l (l)}<option value={l}>{formatarLargura(l)}</option>{/each}
        </select>
      </label>
      <label class="controle">
        <span class="rotulo">Passo</span>
        <select class="campo" value={est.passo_hz} onchange={(e) => receptor.definirPasso(Number(e.currentTarget.value))}>
          {#each PASSOS as p (p)}<option value={p}>{formatarLargura(p)}</option>{/each}
        </select>
      </label>
    {/if}

    <div class="volume">
      <button
        class="botao icone pequeno"
        onclick={() => receptor.alternarMudo()}
        aria-label={receptor.mudo ? 'Ligar o som' : 'Silenciar'}
        title={receptor.mudo ? 'Ligar o som (M)' : 'Silenciar (M)'}>{receptor.mudo ? '🔇' : '🔊'}</button
      >
      <input
        type="range"
        min="0"
        max="1"
        step="0.01"
        value={receptor.volume}
        aria-label="Volume"
        oninput={(e) => receptor.definirVolume(Number(e.currentTarget.value))}
      />
    </div>

    <Medidor
      nivel={rodando ? (med?.nivel_db ?? null) : null}
      squelchAtivo={est?.squelch_ativo ?? false}
      squelchDb={est?.squelch_db ?? -60}
      squelchAberto={med?.squelch_aberto ?? true}
      aoDefinirSquelch={(db) => receptor.definirSquelch(true, db)}
    />

    <button
      class="botao icone pequeno alternar-lateral"
      aria-expanded={lateralAberta}
      aria-controls="lateral-receptor"
      title={lateralAberta ? 'Esconder o painel de controles' : 'Mostrar o painel de controles'}
      onclick={() => (lateralAberta = !lateralAberta)}>☰</button
    >
  </div>

  {#if rodando && receptor.audio !== 'tocando'}
    <div class="faixa-audio caixa-aviso">
      O navegador precisa de um clique para tocar o som.
      <button class="botao pequeno primario" onclick={() => receptor.ativarAudio()}>🔊 Ativar áudio</button>
    </div>
  {/if}

  <div class="corpo">
    <div class="principal">
      <PainelEspectro
        bind:this={painel}
        {paleta}
        {dbMin}
        {dbMax}
        {picos}
        {escalaAuto}
        aoAutoEscala={(min, max, automatico) => definirEscala(min, max, !automatico)}
      />
    </div>

    {#if lateralAberta}
      <aside id="lateral-receptor" class="lateral" aria-label="Controles do receptor">
        {#if est?.modo === 'WFM'}
          <Secao titulo="Rádio FM (RDS)" id="rds">
            <PainelRDS rds={rodando ? (med?.rds ?? null) : null} estereo={rodando && (med?.estereo ?? false)} />
          </Secao>
        {/if}

        <Secao titulo="Áudio" id="audio">
          {#if est}
            <Alternar marcado={est.agc} rotulo="Controle automático de volume (AGC)" aoMudar={(v) => receptor.definirAudio({ agc: v })} />
            {#if !est.agc}
              <label>
                <span class="rotulo">Ganho do áudio: {est.ganho_audio_db} dB</span>
                <input type="range" min="-30" max="60" step="1" value={est.ganho_audio_db} oninput={(e) => receptor.definirAudio({ ganho_audio_db: Number(e.currentTarget.value) })} />
              </label>
            {/if}
            {#if est.modo === 'WFM'}
              <Alternar marcado={est.estereo} rotulo="Estéreo" aoMudar={(v) => receptor.definirAudio({ estereo: v })} />
              <Alternar marcado={est.rds} rotulo="Decodificar RDS" aoMudar={(v) => receptor.definirAudio({ rds: v })} />
            {/if}
            {#if est.modo === 'WFM' || est.modo === 'NFM'}
              <label>
                <span class="rotulo">De-ênfase</span>
                <select class="campo" value={est.deenfase_us} onchange={(e) => receptor.definirAudio({ deenfase_us: Number(e.currentTarget.value) })}>
                  <option value={75}>75 µs (Brasil e Américas)</option>
                  <option value={50}>50 µs (Europa)</option>
                  <option value={0}>Desligada</option>
                </select>
              </label>
            {/if}
            {#if est.modo === 'CW'}
              <label>
                <span class="rotulo">Tom do CW: {est.cw_tom_hz} Hz</span>
                <input type="range" min="300" max="1500" step="10" value={est.cw_tom_hz} oninput={(e) => receptor.definirAudio({ cw_tom_hz: Number(e.currentTarget.value) })} />
              </label>
            {/if}
            <label>
              <span class="rotulo">Largura do filtro: {formatarLargura(est.largura_hz)}</span>
              <input
                type="range"
                min={LARGURAS_LIMITES[est.modo][0]}
                max={LARGURAS_LIMITES[est.modo][1]}
                step={est.modo === 'WFM' ? 5000 : est.modo === 'CW' ? 10 : 100}
                value={est.largura_hz}
                oninput={(e) => receptor.definirLargura(Number(e.currentTarget.value))}
              />
            </label>
          {/if}
        </Secao>

        <Secao titulo="Squelch" id="squelch">
          {#if est}
            <Alternar marcado={est.squelch_ativo} rotulo="Silenciar quando não houver sinal" aoMudar={(v) => receptor.definirSquelch(v)} />
            <label>
              <span class="rotulo">Limiar: {est.squelch_db} dBFS {#if rodando && med}(sinal agora: {med.nivel_db.toFixed(0)}){/if}</span>
              <input type="range" min="-130" max="0" step="1" value={est.squelch_db} disabled={!est.squelch_ativo} oninput={(e) => receptor.definirSquelch(undefined, Number(e.currentTarget.value))} />
            </label>
            <p class="dica">Dica: clique no medidor de sinal para posicionar o limiar.</p>
          {/if}
        </Secao>

        <Secao titulo="Dongle" id="dongle">
          {#if ganhoDongle}
            <Alternar
              marcado={ganhoDongle.auto}
              rotulo="Ganho automático do tuner"
              aoMudar={(v) => mudarGanho(v, ganhoDongle!.db)}
            />
            <label>
              <span class="rotulo">Ganho do tuner (RF): {ganhoDongle.db.toFixed(1)} dB</span>
              <input
                type="range"
                min="0"
                max={GANHOS_R828D.length - 1}
                step="1"
                value={indiceGanho}
                disabled={ganhoDongle.auto}
                oninput={(e) => mudarGanho(false, GANHOS_R828D[Number(e.currentTarget.value)])}
              />
            </label>
          {:else}
            <p class="dica">Nenhum dongle configurado.</p>
          {/if}
          <p class="dica">PPM, taxa de amostragem e bias-tee ficam em <a href="#/configuracoes">Configurações</a>.</p>
        </Secao>

        <Secao titulo="Exibição" id="exibicao" abertaPorPadrao={false}>
          <label>
            <span class="rotulo">Paleta da cascata</span>
            <select class="campo" bind:value={paleta} onchange={salvarExibicao}>
              {#each PALETAS as p (p.id)}<option value={p.id}>{p.nome}</option>{/each}
            </select>
          </label>
          <Alternar marcado={escalaAuto} rotulo="Escala automática (segue o ruído)" aoMudar={definirEscalaAuto} />
          <label>
            <span class="rotulo">Topo da escala: {dbMax} dB</span>
            <input type="range" min="-100" max="10" step="1" value={dbMax} oninput={(e) => definirEscala(dbMin, Number(e.currentTarget.value))} />
          </label>
          <label>
            <span class="rotulo">Base da escala: {dbMin} dB</span>
            <input type="range" min="-150" max="-20" step="1" value={dbMin} oninput={(e) => definirEscala(Number(e.currentTarget.value), dbMax)} />
          </label>
          {#if est}
            <label>
              <span class="rotulo">Resolução (tamanho da FFT)</span>
              <select class="campo" value={est.fft_tamanho} onchange={(e) => receptor.definirFft(Number(e.currentTarget.value))}>
                {#each TAMANHOS_FFT as t (t)}
                  <option value={t}>{t} pontos ({formatarLargura(Math.round(est.taxa / t))}/ponto)</option>
                {/each}
              </select>
            </label>
            <label>
              <span class="rotulo">Suavização: {Math.round(est.fft_media * 100)}%</span>
              <input type="range" min="0" max="0.95" step="0.05" value={est.fft_media} onchange={(e) => receptor.definirFft(undefined, Number(e.currentTarget.value))} />
            </label>
          {/if}
          <Alternar marcado={picos} rotulo="Mostrar retenção de picos" aoMudar={(v) => (picos = v)} />
        </Secao>

        <Secao titulo="Faixas" id="bandas" abertaPorPadrao={false}>
          <ListaBandas aoEscolher={escolherBanda} vfo={est?.vfo_hz ?? null} />
        </Secao>

        <Secao titulo="Memórias" id="memorias">
          <ListaMemorias estado={est} nomeSugerido={med?.rds?.ps?.trim() ?? ''} aoEscolher={escolherMemoria} />
        </Secao>
      </aside>
    {/if}
  </div>

  <footer class="rodape">
    <span class="estado" class:erro={est?.estado === 'aguardando'}>
      <span class="ponto" class:ok={est?.estado === 'rodando'} aria-hidden="true"></span>
      {textoEstado}
    </span>
    {#if est && rodando}
      <span>Centro {formatarFrequencia(est.centro_hz)}</span>
      <span>Taxa {(est.taxa / 1e6).toLocaleString('pt-BR')} MS/s</span>
      {#if med && med.perdas > 0}<span title="Blocos de amostras descartados por lentidão">Perdas: {med.perdas}</span>{/if}
    {/if}
    <span class="atalhos dica">← → muda a frequência · Shift ×10 · Ctrl + roda: zoom · M: mudo</span>
  </footer>
</div>

<style>
  .receptor {
    height: 100%;
    display: flex;
    flex-direction: column;
    min-height: 420px;
  }
  .barra {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.6rem 0.9rem;
    padding: 0.5rem 0.75rem;
    background: var(--fundo-2);
    border-bottom: 1px solid var(--borda);
  }
  .liga {
    min-width: 7.5em;
    font-weight: 600;
  }
  .liga.ligado {
    border-color: var(--sucesso);
    color: var(--sucesso);
  }
  .grupo-modos {
    display: flex;
    gap: 2px;
  }
  .grupo-modos .botao {
    min-width: 3.1em;
    font-weight: 600;
  }
  .controle {
    display: flex;
    align-items: center;
    gap: 0.35rem;
  }
  .controle .rotulo {
    margin: 0;
  }
  .controle .campo {
    min-height: 28px;
    padding: 0.15em 0.4em;
  }
  .volume {
    display: flex;
    align-items: center;
    gap: 0.3rem;
    width: 150px;
  }
  .alternar-lateral {
    margin-left: auto;
  }
  .faixa-audio {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 0.8rem;
    margin: 0.4rem 0.75rem 0;
    padding: 0.35rem 0.8rem;
  }
  .corpo {
    flex: 1;
    min-height: 0;
    display: flex;
  }
  .principal {
    flex: 1;
    min-width: 0;
    min-height: 260px;
  }
  .lateral {
    width: 300px;
    flex: none;
    overflow-x: hidden;
    overflow-y: auto;
    background: var(--fundo-2);
    border-left: 1px solid var(--borda);
  }
  .lateral label {
    display: block;
  }
  .lateral .campo {
    width: 100%;
  }
  .lateral p {
    margin: 0;
  }
  .rodape {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.3rem 1.2rem;
    padding: 0.3rem 0.75rem;
    background: var(--fundo-2);
    border-top: 1px solid var(--borda);
    font-size: 0.82em;
    color: var(--texto-2);
  }
  .estado {
    display: flex;
    align-items: center;
    gap: 0.4rem;
    color: var(--texto);
  }
  .estado.erro {
    color: var(--aviso);
  }
  .ponto {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--texto-3);
  }
  .ponto.ok {
    background: var(--sucesso);
  }
  .atalhos {
    margin-left: auto;
  }
  @media (max-width: 900px) {
    .corpo {
      position: relative;
    }
    .lateral {
      position: absolute;
      top: 0;
      right: 0;
      bottom: 0;
      z-index: 10;
      width: min(320px, 88vw);
      box-shadow: var(--sombra);
    }
    .atalhos {
      display: none;
    }
    .volume {
      width: 120px;
    }
  }
</style>
