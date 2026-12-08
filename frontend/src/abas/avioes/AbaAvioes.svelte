<script lang="ts">
  import L from 'leaflet';
  import { onMount, untrack } from 'svelte';
  import { api } from '../../lib/api/cliente';
  import type { ConfigAvioes, EstatisticasAvioesHistorico, PosicaoHistorica } from '../../lib/api/tipos-abas';
  import { estado } from '../../lib/app/sistema.svelte';
  import ControleAba from '../../lib/componentes/ControleAba.svelte';
  import Mapa from '../../lib/mapa/Mapa.svelte';
  import { corAltitude, destino, LEGENDA_ALTITUDE } from '../../lib/util/geo';
  import { altitude, numero } from '../../lib/util/unidades';
  import AjustesAvioes from './AjustesAvioes.svelte';
  import { abaAvioes } from './avioes.svelte';
  import { CamadaAvioes, type ModoRastros } from './camada-avioes';
  import DetalheAviao from './DetalheAviao.svelte';
  import EstatisticasAvioes from './EstatisticasAvioes.svelte';
  import HistoricoAvioes from './HistoricoAvioes.svelte';
  import TabelaAvioes from './TabelaAvioes.svelte';

  type Painel = 'agora' | 'historico' | 'estatisticas' | 'ajustes';

  function ler<T>(chave: string, padrao: T): T {
    try {
      const v = localStorage.getItem(`sdrstudio.avioes.${chave}`);
      return v === null ? padrao : (JSON.parse(v) as T);
    } catch {
      return padrao;
    }
  }
  function gravar(chave: string, valor: unknown) {
    try {
      localStorage.setItem(`sdrstudio.avioes.${chave}`, JSON.stringify(valor));
    } catch {
      /* ignore */
    }
  }

  let painel = $state<Painel>(ler('painel', 'agora'));
  let selecionado = $state<string | null>(null);
  let modoRastros = $state<ModoRastros>(ler('rastros', 'todos'));
  let rotulos = $state<boolean>(ler('rotulos', false));
  let mostrarAlcance = $state<boolean>(ler('alcance', true));
  let camada: CamadaAvioes | null = null;
  let mapa: L.Map | null = null;
  let componenteMapa = $state<ReturnType<typeof Mapa>>();
  let trajetoria: { icao: string; nome: string; camada: L.LayerGroup } | null = $state(null);
  let enquadrado = false;
  let recordeGravado = $state<number[]>([]);

  async function carregarRecorde() {
    try {
      const e = await api.get<EstatisticasAvioesHistorico>('/api/avioes/estatisticas');
      recordeGravado = e.alcance.map((s) => s.distancia_km);
    } catch {
      /* o contorno usa só a sessão */
    }
  }

  onMount(() => {
    void carregarRecorde();
    const t = setInterval(carregarRecorde, 60_000);
    return () => clearInterval(t);
  });

  const conexao = abaAvioes.conexao;
  const cfg = $derived(estado.config?.avioes as ConfigAvioes | undefined);
  const unidades = $derived(cfg?.unidades ?? 'aviacao');
  const estacao = $derived(conexao.estado?.estacao ?? null);
  const aviaoSelecionado = $derived(abaAvioes.avioes.find((a) => a.icao === selecionado) ?? null);
  const emergencias = $derived(abaAvioes.avioes.filter((a) => a.emergencia));
  const aneis = $derived(unidades === 'aviacao' ? [92.6, 185.2, 277.8, 370.4] : [100, 200, 300, 400]);

  $effect(() => conexao.abrir());

  $effect(() => {
    gravar('painel', painel);
    gravar('rastros', modoRastros);
    gravar('rotulos', rotulos);
    gravar('alcance', mostrarAlcance);
  });

  function aoMapaPronto(m: L.Map) {
    mapa = m;
    camada = new CamadaAvioes(m, (icao) => selecionar(icao, false));
    camada.modoRastros = modoRastros;
    camada.rotulos = rotulos;
    camada.unidades = unidades;
    camada.atualizar(abaAvioes.avioes, abaAvioes.rastros);
  }

  // A cada quadro: atualiza marcadores e rastros.
  $effect(() => {
    const lista = abaAvioes.avioes;
    void abaAvioes.instante;
    untrack(() => {
      camada?.atualizar(lista, abaAvioes.rastros);
      if (!enquadrado && componenteMapa?.semVistaSalva()) {
        const pontos = lista.filter((a) => a.lat !== null).map((a) => [a.lat, a.lon] as [number, number]);
        if (pontos.length >= 3) {
          componenteMapa.enquadrar(pontos);
          enquadrado = true;
        }
      }
    });
  });

  // Rastros trocados inteiros (reconexão) ou opções de exibição mudaram.
  $effect(() => {
    void abaAvioes.versaoRastros;
    const modo = modoRastros;
    const r = rotulos;
    const sel = selecionado;
    const u = unidades;
    untrack(() => {
      if (!camada) return;
      camada.modoRastros = modo;
      camada.rotulos = r;
      camada.selecionado = sel;
      camada.unidades = u;
      camada.redesenharRastros(abaAvioes.avioes, abaAvioes.rastros);
    });
  });

  // Contorno do alcance no mapa.
  $effect(() => {
    const mostrar = mostrarAlcance;
    const est = estacao;
    const sessao = abaAvioes.alcanceSessao;
    const gravado = recordeGravado;
    const recorde = Array.from({ length: Math.max(sessao.length, gravado.length) }, (_, i) =>
      Math.max(sessao[i] ?? 0, gravado[i] ?? 0),
    );
    untrack(() => camada?.mostrarAlcance(mostrar ? est : null, recorde, destino));
  });

  $effect(() => () => {
    camada?.destruir();
    camada = null;
  });

  function selecionar(icao: string | null, centralizar = true) {
    selecionado = icao;
    if (icao && centralizar) {
      const a = abaAvioes.avioes.find((x) => x.icao === icao);
      if (a && a.lat !== null && a.lon !== null) componenteMapa?.centralizar(a.lat, a.lon);
    }
  }

  function mostrarTrajetoria(icao: string, indicativo: string | null, posicoes: PosicaoHistorica[]) {
    limparTrajetoria();
    if (!mapa) return;
    const grupo = L.layerGroup();
    for (let i = 1; i < posicoes.length; i++) {
      const p0 = posicoes[i - 1];
      const p1 = posicoes[i];
      // Lacuna de mais de 10 min: avião saiu do alcance e voltou.
      if (p1.instante - p0.instante > 600) continue;
      L.polyline(
        [
          [p0.lat, p0.lon],
          [p1.lat, p1.lon],
        ],
        { color: corAltitude(p1.altitude_ft), weight: 3, opacity: 0.9, interactive: false },
      ).addTo(grupo);
    }
    const ultimo = posicoes[posicoes.length - 1];
    L.circleMarker([ultimo.lat, ultimo.lon], { radius: 5, color: '#fff', weight: 2, fillColor: '#0ea5e9', fillOpacity: 1 })
      .bindTooltip(`${indicativo ?? icao}: última posição gravada`)
      .addTo(grupo);
    grupo.addTo(mapa);
    trajetoria = { icao, nome: indicativo ?? icao, camada: grupo };
    mapa.fitBounds(L.latLngBounds(posicoes.map((p) => [p.lat, p.lon] as [number, number])), { padding: [30, 30], maxZoom: 11 });
  }

  function limparTrajetoria() {
    trajetoria?.camada.remove();
    trajetoria = null;
  }

  const PAINEIS: { id: Painel; nome: string }[] = [
    { id: 'agora', nome: 'Agora' },
    { id: 'historico', nome: 'Histórico' },
    { id: 'estatisticas', nome: 'Estatísticas' },
    { id: 'ajustes', nome: 'Ajustes' },
  ];
</script>

<div class="aba-avioes">
  <div class="barra">
    <ControleAba conexao={conexao} rotuloLigar="Receber aviões" dispositivo={cfg?.fonte === 'dongle' && cfg.dispositivo !== 'auto' ? cfg.dispositivo : undefined}>
      {#if conexao.estado?.fonte === 'rede' && conexao.rodando}
        <span class="etiqueta {conexao.estado.rede.conectada ? 'ok' : 'aviso'}">
          🌐 {conexao.estado.rede.host}:{conexao.estado.rede.porta} ({conexao.estado.rede.formato.toUpperCase()})
        </span>
      {/if}
      {#if abaAvioes.estatisticas && conexao.rodando}
        <span class="resumo" aria-live="off">
          <strong>{abaAvioes.estatisticas.avioes}</strong> aviões ·
          <strong>{abaAvioes.estatisticas.com_posicao}</strong> com posição ·
          <strong>{numero(abaAvioes.estatisticas.mensagens_por_segundo, 1)}</strong> msg/s
        </span>
      {/if}
    </ControleAba>
    {#each emergencias as a (a.icao)}
      <button class="alerta-emergencia" onclick={() => selecionar(a.icao)}>
        ⚠️ {a.indicativo ?? a.icao}: {a.emergencia}{a.squawk ? ` (squawk ${a.squawk})` : ''}
      </button>
    {/each}
  </div>

  <div class="corpo">
    <div class="area-mapa">
      <Mapa
        id="avioes"
        bind:this={componenteMapa}
        {estacao}
        aneisKm={aneis}
        {unidades}
        aoPronto={aoMapaPronto}
        aoClicarFundo={() => (selecionado = null)}
      >
        <div class="opcoes-mapa">
          <label>
            Rastros
            <select class="campo" bind:value={modoRastros}>
              <option value="todos">Todos</option>
              <option value="selecionado">Só o selecionado</option>
              <option value="nenhum">Nenhum</option>
            </select>
          </label>
          <label><input type="checkbox" bind:checked={rotulos} /> Rótulos</label>
          <label title="Contorno da maior distância já recebida em cada direção"><input type="checkbox" bind:checked={mostrarAlcance} /> Alcance</label>
        </div>
        <div class="legenda-altitude" aria-label="Legenda de cores por altitude">
          {#each LEGENDA_ALTITUDE as ft (ft)}
            <span><i style:background={corAltitude(ft)}></i>{altitude(ft, unidades).replace(' ', ' ')}</span>
          {/each}
          <span><i style:background={corAltitude(null, true)}></i>Solo</span>
        </div>
        {#if trajetoria}
          <div class="trajetoria">
            Trajetória gravada de <strong>{trajetoria.nome}</strong>
            <button class="botao pequeno" onclick={limparTrajetoria}>Limpar</button>
          </div>
        {/if}
        {#if aviaoSelecionado}
          <div class="cartao-detalhe">
            <DetalheAviao
              aviao={aviaoSelecionado}
              {unidades}
              aoFechar={() => (selecionado = null)}
              aoCentralizar={() => aviaoSelecionado?.lat != null && componenteMapa?.centralizar(aviaoSelecionado.lat, aviaoSelecionado.lon!)}
            />
          </div>
        {/if}
      </Mapa>
    </div>

    <aside class="painel">
      <div class="seletor-painel" role="tablist" aria-label="Painéis">
        {#each PAINEIS as p (p.id)}
          <button role="tab" aria-selected={painel === p.id} class:ativo={painel === p.id} onclick={() => (painel = p.id)}>
            {p.nome}
          </button>
        {/each}
      </div>
      <div class="conteudo-painel">
        {#if painel === 'agora'}
          {#if !conexao.rodando && abaAvioes.avioes.length === 0}
            <div class="inicio">
              <p>
                Recebe as mensagens ADS-B e Mode S que os aviões transmitem em <strong>1090 MHz</strong> e mostra
                posição, altitude, velocidade e identificação no mapa.
              </p>
              <p class="dica">
                Use uma antena para 1090 MHz (a antena telescópica do kit com cada elemento de ~6,9 cm funciona para
                começar). Ganho alto (40 dB ou mais) costuma dar o melhor alcance.
              </p>
              {#if !estacao}
                <p class="dica">Dica: informe a localização da estação em Configurações para ver distâncias e o alcance.</p>
              {/if}
            </div>
          {:else}
            <TabelaAvioes avioes={abaAvioes.avioes} {unidades} {selecionado} aoSelecionar={(i) => selecionar(i)} />
          {/if}
        {:else if painel === 'historico'}
          <HistoricoAvioes {unidades} mostrando={trajetoria?.icao ?? null} aoMostrar={mostrarTrajetoria} />
        {:else if painel === 'estatisticas'}
          <EstatisticasAvioes {unidades} alcanceSessao={abaAvioes.alcanceSessao} agora={abaAvioes.estatisticas} />
        {:else}
          <AjustesAvioes />
        {/if}
      </div>
    </aside>
  </div>
</div>

<style>
  .aba-avioes {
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
    font-variant-numeric: tabular-nums;
  }
  .resumo strong {
    color: var(--texto);
  }
  .alerta-emergencia {
    align-self: flex-start;
    border: 1px solid var(--erro);
    background: color-mix(in srgb, var(--erro) 18%, var(--fundo-2));
    color: var(--texto);
    font-weight: 600;
    border-radius: var(--raio-p);
    padding: 0.3rem 0.6rem;
    cursor: pointer;
  }
  .corpo {
    flex: 1;
    min-height: 0;
    display: flex;
  }
  .area-mapa {
    flex: 1;
    min-width: 0;
    position: relative;
  }
  .painel {
    width: 440px;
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
  .inicio p {
    margin: 0 0 0.6rem;
  }
  .opcoes-mapa {
    position: absolute;
    top: 0.6rem;
    right: 0.6rem;
    z-index: 500;
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem 0.7rem;
    align-items: center;
    padding: 0.35rem 0.55rem;
    background: color-mix(in srgb, var(--fundo-2) 92%, transparent);
    border: 1px solid var(--borda);
    border-radius: var(--raio-p);
    font-size: 0.85em;
    box-shadow: var(--sombra);
  }
  .opcoes-mapa label {
    display: flex;
    align-items: center;
    gap: 0.3rem;
    cursor: pointer;
  }
  .opcoes-mapa .campo {
    min-height: 26px;
    padding: 0.1em 0.3em;
  }
  .legenda-altitude {
    position: absolute;
    right: 0.6rem;
    bottom: 1.6rem;
    z-index: 500;
    display: flex;
    flex-wrap: wrap;
    gap: 0.15rem 0.55rem;
    max-width: calc(100% - 9rem);
    padding: 0.3rem 0.5rem;
    background: color-mix(in srgb, var(--fundo-2) 90%, transparent);
    border: 1px solid var(--borda);
    border-radius: var(--raio-p);
    font-size: 0.75em;
    font-variant-numeric: tabular-nums;
  }
  .legenda-altitude i {
    display: inline-block;
    width: 9px;
    height: 9px;
    border-radius: 50%;
    margin-right: 0.25rem;
    border: 1px solid rgba(0, 0, 0, 0.5);
  }
  .trajetoria {
    position: absolute;
    left: 50%;
    bottom: 1.6rem;
    transform: translateX(-50%);
    z-index: 500;
    display: flex;
    gap: 0.5rem;
    align-items: center;
    padding: 0.3rem 0.4rem 0.3rem 0.7rem;
    background: var(--fundo-2);
    border: 1px solid var(--destaque);
    border-radius: var(--raio-p);
    font-size: 0.88em;
  }
  .cartao-detalhe {
    position: absolute;
    top: 0.6rem;
    left: 3.4rem;
    z-index: 600;
    width: 290px;
    max-height: calc(100% - 2.5rem);
    overflow: auto;
    padding: 0.7rem 0.8rem;
    background: var(--fundo-2);
    border: 1px solid var(--borda);
    border-radius: var(--raio);
    box-shadow: var(--sombra);
  }
  /* Ícones dos aviões (criados pelo Leaflet fora deste componente). */
  :global(.icone-aviao) {
    background: none;
    border: none;
  }
  :global(.icone-aviao svg) {
    display: block;
    transition: transform 0.4s;
    overflow: visible;
  }
  :global(.icone-aviao path) {
    stroke: rgba(10, 14, 18, 0.85);
    stroke-width: 1;
    paint-order: stroke;
  }
  :global(.icone-aviao.selecionado path) {
    stroke: #fff;
    stroke-width: 2.2;
  }
  :global(.icone-aviao.selecionado) {
    z-index: 1000 !important;
  }
  :global(.icone-aviao.antigo) {
    opacity: 0.45;
  }
  :global(.icone-aviao.emergencia svg) {
    filter: drop-shadow(0 0 3px #ef4444) drop-shadow(0 0 6px #ef4444);
  }
  @media (max-width: 900px) {
    .opcoes-mapa {
      left: 3.3rem;
      justify-content: flex-end;
    }
    .corpo {
      flex-direction: column;
    }
    .area-mapa {
      flex: none;
      height: 52vh;
    }
    .painel {
      width: auto;
      flex: 1;
      border-left: none;
      border-top: 1px solid var(--borda);
    }
    .cartao-detalhe {
      left: 0.5rem;
      right: 0.5rem;
      width: auto;
      top: auto;
      bottom: 0.5rem;
      max-height: 60%;
    }
    .legenda-altitude {
      display: none;
    }
  }
</style>
