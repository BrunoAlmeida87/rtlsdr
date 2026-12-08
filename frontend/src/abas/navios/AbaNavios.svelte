<script lang="ts">
  import L from 'leaflet';
  import { untrack } from 'svelte';
  import type { ConfigNavios, PosicaoNavio } from '../../lib/api/tipos-abas';
  import { estado } from '../../lib/app/sistema.svelte';
  import AvisoDecodificador from '../../lib/componentes/AvisoDecodificador.svelte';
  import ControleAba from '../../lib/componentes/ControleAba.svelte';
  import RegistroProcesso from '../../lib/componentes/RegistroProcesso.svelte';
  import Mapa from '../../lib/mapa/Mapa.svelte';
  import { CORES_NAVIO } from '../../lib/util/geo';
  import AjustesNavios from './AjustesNavios.svelte';
  import { CamadaNavios } from './camada-navios';
  import DetalheNavio from './DetalheNavio.svelte';
  import HistoricoNavios from './HistoricoNavios.svelte';
  import { abaNavios } from './navios.svelte';
  import TabelaNavios from './TabelaNavios.svelte';

  type Painel = 'agora' | 'historico' | 'registro' | 'ajustes';

  function ler<T>(chave: string, padrao: T): T {
    try {
      const v = localStorage.getItem(`sdrstudio.navios.${chave}`);
      return v === null ? padrao : (JSON.parse(v) as T);
    } catch {
      return padrao;
    }
  }
  function gravar(chave: string, valor: unknown) {
    try {
      localStorage.setItem(`sdrstudio.navios.${chave}`, JSON.stringify(valor));
    } catch {
      /* ignore */
    }
  }

  let painel = $state<Painel>(ler('painel', 'agora'));
  let selecionado = $state<number | null>(null);
  let rastros = $state<boolean>(ler('rastros', true));
  let rotulos = $state<boolean>(ler('rotulos', false));
  let componenteMapa = $state<ReturnType<typeof Mapa>>();
  let camada: CamadaNavios | null = null;
  let mapa: L.Map | null = null;
  let trajeto: { mmsi: number; nome: string; camada: L.LayerGroup } | null = $state(null);
  let enquadrado = false;

  const conexao = abaNavios.conexao;
  const cfg = $derived(estado.config?.navios as ConfigNavios | undefined);
  const unidades = $derived(cfg?.unidades ?? 'nautico');
  const estacao = $derived(conexao.estado?.estacao ?? null);
  const navioSelecionado = $derived(abaNavios.navios.find((n) => n.mmsi === selecionado) ?? null);
  const aneis = $derived(unidades === 'nautico' ? [18.52, 37.04, 55.56, 74.08] : [20, 40, 60, 80]);
  const legenda = $derived.by(() => {
    const vistos = new Set<string>();
    const itens: { cor: string; nome: string }[] = [];
    for (const [cat, v] of Object.entries(CORES_NAVIO)) {
      if (vistos.has(v.nome) || cat === 'base' || cat === 'auxilio' || cat === 'sar') continue;
      vistos.add(v.nome);
      itens.push(v);
    }
    return itens;
  });

  $effect(() => conexao.abrir());

  $effect(() => {
    gravar('painel', painel);
    gravar('rastros', rastros);
    gravar('rotulos', rotulos);
  });

  function aoMapaPronto(m: L.Map) {
    mapa = m;
    camada = new CamadaNavios(m, (mmsi) => selecionar(mmsi, false));
    camada.rastros = rastros;
    camada.rotulos = rotulos;
    camada.atualizar(abaNavios.navios, abaNavios.rastros);
  }

  $effect(() => {
    const lista = abaNavios.navios;
    void abaNavios.instante;
    untrack(() => {
      camada?.atualizar(lista, abaNavios.rastros);
      if (!enquadrado && componenteMapa?.semVistaSalva()) {
        const pontos = lista.filter((n) => n.lat !== null).map((n) => [n.lat, n.lon] as [number, number]);
        if (pontos.length >= 2) {
          componenteMapa.enquadrar(pontos);
          enquadrado = true;
        }
      }
    });
  });

  $effect(() => {
    void abaNavios.versaoRastros;
    const r = rastros;
    const rot = rotulos;
    const sel = selecionado;
    untrack(() => {
      if (!camada) return;
      camada.rastros = r;
      camada.rotulos = rot;
      camada.selecionado = sel === null ? null : String(sel);
      camada.redesenhar(abaNavios.navios, abaNavios.rastros);
    });
  });

  $effect(() => () => {
    camada?.destruir();
    camada = null;
  });

  function selecionar(mmsi: number | null, centralizar = true) {
    selecionado = mmsi;
    if (mmsi !== null && centralizar) {
      const n = abaNavios.navios.find((x) => x.mmsi === mmsi);
      if (n && n.lat !== null && n.lon !== null) componenteMapa?.centralizar(n.lat, n.lon, 12);
    }
  }

  function mostrarTrajeto(mmsi: number, nome: string | null, posicoes: PosicaoNavio[]) {
    limparTrajeto();
    if (!mapa) return;
    const grupo = L.layerGroup();
    let trecho: [number, number][] = [];
    const fechar = () => {
      if (trecho.length > 1) L.polyline(trecho, { color: '#0ea5e9', weight: 3, opacity: 0.9, interactive: false }).addTo(grupo);
      trecho = [];
    };
    posicoes.forEach((p, i) => {
      // Mais de 1 h sem posição: fora do alcance, não liga os pontos.
      if (i > 0 && p.instante - posicoes[i - 1].instante > 3600) fechar();
      trecho.push([p.lat, p.lon]);
    });
    fechar();
    const ultimo = posicoes[posicoes.length - 1];
    L.circleMarker([ultimo.lat, ultimo.lon], { radius: 5, color: '#fff', weight: 2, fillColor: '#0ea5e9', fillOpacity: 1 })
      .bindTooltip(`${nome ?? mmsi}: última posição gravada`)
      .addTo(grupo);
    grupo.addTo(mapa);
    trajeto = { mmsi, nome: nome ?? String(mmsi), camada: grupo };
    mapa.fitBounds(L.latLngBounds(posicoes.map((p) => [p.lat, p.lon] as [number, number])), { padding: [30, 30], maxZoom: 13 });
  }

  function limparTrajeto() {
    trajeto?.camada.remove();
    trajeto = null;
  }

  const PAINEIS: { id: Painel; nome: string }[] = [
    { id: 'agora', nome: 'Agora' },
    { id: 'historico', nome: 'Histórico' },
    { id: 'registro', nome: 'Registro' },
    { id: 'ajustes', nome: 'Ajustes' },
  ];
</script>

<div class="aba-navios">
  <div class="barra">
    <ControleAba conexao={conexao} rotuloLigar="Receber navios" dispositivo={cfg && cfg.dispositivo !== 'auto' ? cfg.dispositivo : undefined}>
      {#if abaNavios.estatisticas && conexao.rodando}
        <span class="resumo">
          <strong>{abaNavios.estatisticas.navios}</strong> embarcações ·
          <strong>{abaNavios.estatisticas.com_posicao}</strong> com posição ·
          <strong>{abaNavios.estatisticas.mensagens_por_minuto}</strong> msg/min
        </span>
      {/if}
    </ControleAba>
    <AvisoDecodificador id="ais-catcher" />
  </div>

  <div class="corpo">
    <div class="area-mapa">
      <Mapa
        id="navios"
        bind:this={componenteMapa}
        {estacao}
        aneisKm={aneis}
        {unidades}
        centroPadrao={[-23.98, -46.3]}
        zoomPadrao={10}
        aoPronto={aoMapaPronto}
        aoClicarFundo={() => (selecionado = null)}
      >
        <div class="opcoes-mapa">
          <label><input type="checkbox" bind:checked={rastros} /> Rastros</label>
          <label><input type="checkbox" bind:checked={rotulos} /> Rótulos</label>
        </div>
        <div class="legenda" aria-label="Legenda de cores por tipo de embarcação">
          {#each legenda as item (item.nome)}
            <span><i style:background={item.cor}></i>{item.nome}</span>
          {/each}
          <span><i class="quadrado"></i>Estação costeira</span>
          <span><i class="losango"></i>Auxílio à navegação</span>
        </div>
        {#if trajeto}
          <div class="trajeto">
            Trajeto gravado de <strong>{trajeto.nome}</strong>
            <button class="botao pequeno" onclick={limparTrajeto}>Limpar</button>
          </div>
        {/if}
        {#if navioSelecionado}
          <div class="cartao-detalhe">
            <DetalheNavio
              navio={navioSelecionado}
              {unidades}
              aoFechar={() => (selecionado = null)}
              aoCentralizar={() => navioSelecionado?.lat != null && componenteMapa?.centralizar(navioSelecionado.lat, navioSelecionado.lon!, 12)}
            />
          </div>
        {/if}
      </Mapa>
    </div>

    <aside class="painel">
      <div class="seletor-painel" role="tablist" aria-label="Painéis">
        {#each PAINEIS as p (p.id)}
          <button role="tab" aria-selected={painel === p.id} class:ativo={painel === p.id} onclick={() => (painel = p.id)}>{p.nome}</button>
        {/each}
      </div>
      <div class="conteudo-painel">
        {#if painel === 'agora'}
          {#if !conexao.rodando && abaNavios.navios.length === 0}
            <div class="inicio">
              <p>
                Recebe o AIS que navios, embarcações, estações costeiras e boias transmitem em
                <strong>161,975 e 162,025 MHz</strong> e mostra nome, tipo, rumo, velocidade e destino no mapa.
              </p>
              <p class="dica">
                O alcance costuma ser de 20 a 40 milhas náuticas com uma antena vertical para VHF marítimo (cerca de
                46 cm por elemento) em lugar alto com visada para o mar ou rio.
              </p>
            </div>
          {:else}
            <TabelaNavios navios={abaNavios.navios} {unidades} {selecionado} aoSelecionar={(m) => selecionar(m)} />
          {/if}
        {:else if painel === 'historico'}
          <HistoricoNavios {unidades} mostrando={trajeto?.mmsi ?? null} aoMostrar={mostrarTrajeto} />
        {:else if painel === 'registro'}
          <RegistroProcesso aba="navios" processo={conexao.estado?.decodificador ?? null} />
        {:else}
          <AjustesNavios />
        {/if}
      </div>
    </aside>
  </div>
</div>

<style>
  .aba-navios {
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
    gap: 0.7rem;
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
  .legenda {
    position: absolute;
    right: 0.6rem;
    bottom: 1.6rem;
    z-index: 500;
    display: flex;
    flex-wrap: wrap;
    gap: 0.15rem 0.6rem;
    max-width: min(520px, calc(100% - 9rem));
    padding: 0.3rem 0.5rem;
    background: color-mix(in srgb, var(--fundo-2) 90%, transparent);
    border: 1px solid var(--borda);
    border-radius: var(--raio-p);
    font-size: 0.75em;
  }
  .legenda i {
    display: inline-block;
    width: 9px;
    height: 9px;
    border-radius: 50%;
    margin-right: 0.25rem;
    border: 1px solid rgba(0, 0, 0, 0.5);
  }
  .legenda i.quadrado {
    border-radius: 1px;
    background: var(--serie-neutra);
  }
  .legenda i.losango {
    border-radius: 1px;
    transform: rotate(45deg) scale(0.85);
    background: var(--serie-neutra);
  }
  .trajeto {
    position: absolute;
    left: 50%;
    top: 0.6rem;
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
    width: 300px;
    max-height: calc(100% - 2.5rem);
    overflow: auto;
    padding: 0.7rem 0.8rem;
    background: var(--fundo-2);
    border: 1px solid var(--borda);
    border-radius: var(--raio);
    box-shadow: var(--sombra);
  }
  :global(.icone-navio) {
    background: none;
    border: none;
  }
  :global(.icone-navio svg) {
    display: block;
    overflow: visible;
  }
  :global(.icone-navio path) {
    stroke: rgba(10, 14, 18, 0.85);
    stroke-width: 1;
    paint-order: stroke;
  }
  :global(.icone-navio.selecionado path) {
    stroke: #fff;
    stroke-width: 2.2;
  }
  :global(.icone-navio.selecionado) {
    z-index: 1000 !important;
  }
  :global(.icone-navio.antigo) {
    opacity: 0.45;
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
    .legenda {
      display: none;
    }
  }
</style>
