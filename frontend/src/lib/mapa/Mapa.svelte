<script lang="ts">
  /**
   * Mapa (Leaflet + blocos OpenStreetMap ou o servidor configurado em Configurações).
   * A aba recebe o `L.Map` em `aoPronto` e desenha as próprias camadas.
   */
  import L from 'leaflet';
  import 'leaflet/dist/leaflet.css';
  import { onMount, type Snippet } from 'svelte';
  import type { Posicao } from '../api/tipos-abas';
  import { estado } from '../app/sistema.svelte';
  import { destino } from '../util/geo';
  import { distancia, type UnidadesAviacao, type UnidadesNauticas } from '../util/unidades';

  interface Props {
    /** Identificador para lembrar o enquadramento (centro e zoom) entre visitas. */
    id: string;
    estacao: Posicao | null;
    /** Raios dos anéis de distância em km (vazio = sem anéis). */
    aneisKm?: number[];
    unidades?: UnidadesAviacao | UnidadesNauticas;
    /** Centro usado quando não há enquadramento salvo nem localização da estação. */
    centroPadrao?: [number, number];
    zoomPadrao?: number;
    aoPronto?: (mapa: L.Map) => void;
    aoClicarFundo?: () => void;
    children?: Snippet;
  }
  let {
    id,
    estacao,
    aneisKm = [],
    unidades = 'metrico',
    centroPadrao = [-23.5505, -46.6333],
    zoomPadrao = 8,
    aoPronto,
    aoClicarFundo,
    children,
  }: Props = $props();

  let elemento = $state<HTMLDivElement>();
  let mapa = $state<L.Map | null>(null);
  let semBlocos = $state(false);
  let camadaEstacao: L.LayerGroup | null = null;
  const chave = $derived(`sdrstudio.mapa.${id}`);

  function lerVista(): { centro: [number, number]; zoom: number } | null {
    try {
      const v = JSON.parse(localStorage.getItem(chave) ?? 'null');
      if (v && Array.isArray(v.centro) && typeof v.zoom === 'number') return v;
    } catch {
      /* ignore */
    }
    return null;
  }

  /**
   * A atribuição vem da configuração e é exibida como HTML pelo Leaflet: só passam
   * texto e links http(s), o resto vira texto puro.
   */
  function limparAtribuicao(html: string): string {
    const doc = new DOMParser().parseFromString(`<div>${html}</div>`, 'text/html');
    const escapar = (t: string) => t.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
    const saida: string[] = [];
    const visitar = (no: Node) => {
      for (const filho of Array.from(no.childNodes)) {
        if (filho.nodeType === Node.TEXT_NODE) saida.push(escapar(filho.textContent ?? ''));
        else if (filho instanceof HTMLAnchorElement && /^https?:\/\//i.test(filho.getAttribute('href') ?? '')) {
          saida.push(`<a href="${escapar(filho.getAttribute('href') ?? '')}" target="_blank" rel="noopener noreferrer">${escapar(filho.textContent ?? '')}</a>`);
        } else visitar(filho);
      }
    };
    visitar(doc.body.firstChild ?? doc.body);
    return saida.join('');
  }

  /** Verdadeiro quando o usuário ainda não mexeu no mapa (a aba pode enquadrar os alvos). */
  export function semVistaSalva(): boolean {
    return lerVista() === null;
  }

  onMount(() => {
    if (!elemento) return;
    const vista = lerVista();
    const centro: [number, number] = vista?.centro ?? (estacao ? [estacao.lat, estacao.lon] : centroPadrao);
    const m = L.map(elemento, {
      center: centro,
      zoom: vista?.zoom ?? zoomPadrao,
      preferCanvas: true,
      zoomControl: true,
      worldCopyJump: true,
    });
    const cfg = estado.config?.mapa as { url_blocos?: string; atribuicao?: string } | undefined;
    const blocos = L.tileLayer(cfg?.url_blocos || 'https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 18,
      attribution: limparAtribuicao(cfg?.atribuicao ?? ''),
      crossOrigin: false,
    });
    let erros = 0;
    blocos.on('tileerror', () => {
      erros++;
      if (erros >= 4) semBlocos = true;
    });
    blocos.on('tileload', () => {
      erros = 0;
      semBlocos = false;
    });
    blocos.addTo(m);
    L.control.scale({ imperial: false, position: 'bottomleft' }).addTo(m);
    m.on('moveend', () => {
      const c = m.getCenter();
      try {
        localStorage.setItem(chave, JSON.stringify({ centro: [c.lat, c.lng], zoom: m.getZoom() }));
      } catch {
        /* ignore */
      }
    });
    m.on('click', () => aoClicarFundo?.());
    const observador = new ResizeObserver(() => m.invalidateSize());
    observador.observe(elemento);
    mapa = m;
    aoPronto?.(m);
    return () => {
      observador.disconnect();
      m.remove();
      mapa = null;
    };
  });

  // Estação e anéis de distância.
  $effect(() => {
    const m = mapa;
    if (!m) return;
    const aneis = aneisKm;
    const u = unidades;
    camadaEstacao?.remove();
    camadaEstacao = null;
    if (!estacao) return;
    const grupo = L.layerGroup();
    for (const km of aneis) {
      L.circle([estacao.lat, estacao.lon], {
        radius: km * 1000,
        color: '#64748b',
        weight: 1,
        opacity: 0.7,
        fill: false,
        interactive: false,
      }).addTo(grupo);
      const [la, lo] = destino(estacao.lat, estacao.lon, 0, km);
      L.marker([la, lo], {
        interactive: false,
        icon: L.divIcon({ className: 'rotulo-anel', html: `<span>${distancia(km, u)}</span>`, iconSize: [0, 0] }),
      }).addTo(grupo);
    }
    L.circleMarker([estacao.lat, estacao.lon], {
      radius: 6,
      color: '#ffffff',
      weight: 2,
      fillColor: '#0ea5e9',
      fillOpacity: 1,
    })
      .bindTooltip('Sua estação', { direction: 'top' })
      .addTo(grupo);
    grupo.addTo(m);
    camadaEstacao = grupo;
  });

  export function centralizar(lat: number, lon: number, zoom?: number): void {
    mapa?.setView([lat, lon], zoom ?? Math.max(mapa.getZoom(), 9));
  }

  export function enquadrar(pontos: [number, number][]): void {
    if (!mapa || pontos.length === 0) return;
    const todos = estacao ? [...pontos, [estacao.lat, estacao.lon] as [number, number]] : pontos;
    // O tamanho do contêiner pode ter mudado desde a criação (painéis carregando).
    mapa.invalidateSize();
    mapa.fitBounds(L.latLngBounds(todos), { padding: [40, 40], maxZoom: 11, animate: false });
  }
</script>

<div class="mapa-envoltorio">
  <div class="mapa" bind:this={elemento} role="application" aria-label="Mapa"></div>
  {#if semBlocos}
    <div class="sem-blocos" role="status">
      Sem acesso aos blocos do mapa. Confira a internet ou o servidor de mapas em Configurações › Mapa.
    </div>
  {/if}
  {#if children}{@render children()}{/if}
</div>

<style>
  .mapa-envoltorio {
    position: relative;
    width: 100%;
    height: 100%;
    min-height: 240px;
  }
  .mapa {
    position: absolute;
    inset: 0;
    background: var(--fundo-3);
  }
  .sem-blocos {
    position: absolute;
    left: 0.6rem;
    bottom: 2.2rem;
    z-index: 500;
    max-width: min(420px, calc(100% - 1.2rem));
    padding: 0.35rem 0.7rem;
    border-radius: var(--raio-p);
    background: var(--fundo-2);
    border: 1px solid var(--aviso);
    font-size: 0.85em;
    box-shadow: var(--sombra);
  }
  /* Tema escuro: blocos do mapa escurecidos (sem precisar de outro servidor de mapas). */
  :global([data-tema='escuro'] .mapa .leaflet-tile-pane) {
    filter: invert(1) hue-rotate(180deg) brightness(0.92) contrast(0.88) saturate(0.6);
  }
  :global(.mapa.leaflet-container) {
    font: inherit;
    font-size: 0.85rem;
  }
  :global(.mapa .leaflet-control-attribution) {
    font-size: 0.7rem;
  }
  :global(.rotulo-anel span) {
    position: absolute;
    transform: translate(-50%, -110%);
    white-space: nowrap;
    font-size: 0.72rem;
    color: #475569;
    text-shadow:
      0 0 3px #fff,
      0 0 3px #fff;
  }
  :global([data-tema='escuro'] .rotulo-anel span) {
    color: #cbd5e1;
    text-shadow:
      0 0 3px #000,
      0 0 3px #000;
  }
  :global(.mapa .leaflet-tooltip) {
    font-size: 0.8rem;
    padding: 2px 6px;
  }
</style>
