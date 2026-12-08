/** Desenha embarcações, estações costeiras e auxílios à navegação no mapa. */
import L from 'leaflet';
import type { Navio } from '../../lib/api/tipos-abas';
import { corNavio } from '../../lib/util/geo';

/** Casco apontando para o norte (gira pelo rumo). */
const CASCO = 'M12 2.5l4.2 6.3v12.2H7.8V8.8z';
/** Embarcação parada ou sem rumo: losango sem direção. */
const PARADO = 'M12 6l5 6-5 6-5-6z';
const BASE = 'M6.5 6.5h11v11h-11z';
const AUXILIO = 'M12 3.5l8.5 8.5-8.5 8.5L3.5 12z M12 8.5v7 M8.5 12h7';
const AVIAO = 'M12 2.5c.7 0 1.1.7 1.1 1.5v4.6l6.6 3.9v1.8l-6.6-2v4.1l1.9 1.4v1.4L12 18.6l-3 .6v-1.4l1.9-1.4v-4.1l-6.6 2v-1.8l6.6-3.9V4c0-.8.4-1.5 1.1-1.5z';

function forma(n: Navio): { caminho: string; gira: boolean } {
  if (n.classe === 'base') return { caminho: BASE, gira: false };
  if (n.classe === 'AtoN') return { caminho: AUXILIO, gira: false };
  if (n.classe === 'SAR') return { caminho: AVIAO, gira: true };
  const rumo = n.proa ?? n.rumo;
  const andando = (n.velocidade_kn ?? 0) >= 0.5 && rumo !== null;
  return andando ? { caminho: CASCO, gira: true } : { caminho: PARADO, gira: false };
}

function escapar(texto: string): string {
  return texto.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

interface Desenho {
  marcador: L.Marker;
  chaveForma: string;
  rotulo: string;
  rastro: L.Polyline | null;
  pontos: number;
}

export class CamadaNavios {
  private desenhos = new Map<string, Desenho>();
  private grupoRastros = L.layerGroup();
  private grupoMarcadores = L.layerGroup();
  selecionado: string | null = null;
  rastros = true;
  rotulos = false;

  constructor(
    mapa: L.Map,
    private readonly aoSelecionar: (mmsi: number) => void,
  ) {
    this.grupoRastros.addTo(mapa);
    this.grupoMarcadores.addTo(mapa);
  }

  destruir(): void {
    this.grupoRastros.remove();
    this.grupoMarcadores.remove();
    this.desenhos.clear();
  }

  atualizar(navios: Navio[], rastros: Map<string, [number, number][]>): void {
    const vistos = new Set<string>();
    for (const n of navios) {
      if (n.lat === null || n.lon === null) continue;
      const chave = String(n.mmsi);
      vistos.add(chave);
      const { caminho, gira } = forma(n);
      const rotacao = gira ? Math.round(n.proa ?? n.rumo ?? 0) : 0;
      const cor = corNavio(n.categoria);
      const chaveForma = `${caminho}|${rotacao}|${cor}`;
      let d = this.desenhos.get(chave);
      if (!d) {
        const marcador = L.marker([n.lat, n.lon], { keyboard: true, title: n.nome ?? chave });
        const mmsi = n.mmsi;
        marcador.on('click', (ev) => {
          L.DomEvent.stopPropagation(ev);
          this.aoSelecionar(mmsi);
        });
        marcador.bindTooltip('', { direction: 'top', offset: [0, -10] });
        marcador.addTo(this.grupoMarcadores);
        d = { marcador, chaveForma: '', rotulo: '', rastro: null, pontos: 0 };
        this.desenhos.set(chave, d);
      } else {
        d.marcador.setLatLng([n.lat, n.lon]);
      }
      if (d.chaveForma !== chaveForma) {
        d.marcador.setIcon(
          L.divIcon({
            className: 'icone-navio',
            html: `<svg viewBox="0 0 24 24" width="22" height="22" style="transform: rotate(${rotacao}deg)"><path d="${caminho}" style="fill: ${cor}"/></svg>`,
            iconSize: [22, 22],
            iconAnchor: [11, 11],
          }),
        );
        d.chaveForma = chaveForma;
      }
      const el = d.marcador.getElement();
      if (el) {
        el.classList.toggle('selecionado', chave === this.selecionado);
        el.classList.toggle('antigo', (n.idade_posicao ?? 0) > 600);
      }
      const rotulo = `<strong>${escapar(n.nome ?? `MMSI ${n.mmsi}`)}</strong><br>${escapar(n.tipo_texto)}`;
      const permanente = this.rotulos || chave === this.selecionado;
      const tooltip = d.marcador.getTooltip();
      if (rotulo !== d.rotulo || (tooltip && tooltip.options.permanent !== permanente)) {
        d.marcador.unbindTooltip();
        d.marcador.bindTooltip(rotulo, { direction: 'top', offset: [0, -10], permanent: permanente });
        d.rotulo = rotulo;
      }
      this.desenharRastro(chave, d, rastros.get(chave) ?? [], cor);
    }
    for (const [chave, d] of this.desenhos) {
      if (!vistos.has(chave)) {
        d.marcador.remove();
        d.rastro?.remove();
        this.desenhos.delete(chave);
      }
    }
  }

  private desenharRastro(chave: string, d: Desenho, pontos: [number, number][], cor: string): void {
    const visivel = this.rastros || chave === this.selecionado;
    if (!visivel || pontos.length < 2) {
      d.rastro?.remove();
      d.rastro = null;
      d.pontos = 0;
      return;
    }
    if (!d.rastro || pontos.length < d.pontos) {
      d.rastro?.remove();
      d.rastro = L.polyline(pontos, { color: cor, weight: 2, opacity: 0.75, interactive: false }).addTo(this.grupoRastros);
    } else {
      for (let i = d.pontos; i < pontos.length; i++) d.rastro.addLatLng(pontos[i]);
    }
    d.pontos = pontos.length;
  }

  redesenhar(navios: Navio[], rastros: Map<string, [number, number][]>): void {
    for (const d of this.desenhos.values()) {
      d.rastro?.remove();
      d.rastro = null;
      d.pontos = 0;
      d.rotulo = '';
    }
    this.atualizar(navios, rastros);
  }
}
