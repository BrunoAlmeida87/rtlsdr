/** Desenha aviões e rastros no mapa Leaflet, reaproveitando os marcadores a cada quadro. */
import L from 'leaflet';
import type { Aviao, PontoRastro } from '../../lib/api/tipos-abas';
import { corAltitude } from '../../lib/util/geo';
import { altitude, type UnidadesAviacao } from '../../lib/util/unidades';

const ICONE_AVIAO =
  'M12 1.6c.8 0 1.3.8 1.3 1.8v5.5l7.9 4.7v2.2l-7.9-2.4v4.9l2.3 1.7v1.7L12 21l-3.6.9v-1.7l2.3-1.7v-4.9l-7.9 2.4v-2.2l7.9-4.7V3.4c0-1 .5-1.8 1.3-1.8z';

export type ModoRastros = 'todos' | 'selecionado' | 'nenhum';

interface Desenho {
  marcador: L.Marker;
  forma: SVGPathElement | null;
  cor: string;
  rotacao: number;
  rotulo: string;
  segmentos: { cor: string; linha: L.Polyline }[];
  pontos: number;
}

function escapar(texto: string): string {
  return texto.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

/** Cor do rastro arredondada a cada 1.000 ft (menos segmentos, mesma leitura). */
function corRastro(alt: number | null): string {
  return corAltitude(alt === null ? null : Math.round(alt / 1000) * 1000, alt === 0);
}

export class CamadaAvioes {
  private desenhos = new Map<string, Desenho>();
  private grupoRastros = L.layerGroup();
  private grupoMarcadores = L.layerGroup();
  private grupoAlcance = L.layerGroup();
  selecionado: string | null = null;
  modoRastros: ModoRastros = 'todos';
  rotulos = false;
  unidades: UnidadesAviacao = 'aviacao';

  constructor(
    mapa: L.Map,
    private readonly aoSelecionar: (icao: string) => void,
  ) {
    this.grupoAlcance.addTo(mapa);
    this.grupoRastros.addTo(mapa);
    this.grupoMarcadores.addTo(mapa);
  }

  destruir(): void {
    this.grupoAlcance.remove();
    this.grupoRastros.remove();
    this.grupoMarcadores.remove();
    this.desenhos.clear();
  }

  private textoRotulo(a: Aviao): string {
    const nome = a.indicativo ?? a.icao;
    return `<strong>${escapar(nome)}</strong><br>${escapar(altitude(a.altitude_ft, this.unidades, a.no_solo))}`;
  }

  atualizar(avioes: Aviao[], rastros: Map<string, PontoRastro[]>): void {
    const vistos = new Set<string>();
    for (const a of avioes) {
      if (a.lat === null || a.lon === null) continue;
      vistos.add(a.icao);
      const cor = corAltitude(a.altitude_ft, a.no_solo);
      const rotacao = Math.round(a.rumo ?? a.proa ?? 0);
      let d = this.desenhos.get(a.icao);
      if (!d) {
        const marcador = L.marker([a.lat, a.lon], {
          icon: L.divIcon({
            className: 'icone-aviao',
            html: `<svg viewBox="0 0 24 24" width="26" height="26"><path d="${ICONE_AVIAO}"/></svg>`,
            iconSize: [26, 26],
            iconAnchor: [13, 13],
          }),
          keyboard: true,
          title: a.indicativo ?? a.icao,
        });
        const icao = a.icao;
        marcador.on('click', (ev) => {
          L.DomEvent.stopPropagation(ev);
          this.aoSelecionar(icao);
        });
        marcador.bindTooltip('', { direction: 'top', offset: [0, -12] });
        marcador.addTo(this.grupoMarcadores);
        d = { marcador, forma: null, cor: '', rotacao: -1, rotulo: '', segmentos: [], pontos: 0 };
        this.desenhos.set(a.icao, d);
      } else {
        d.marcador.setLatLng([a.lat, a.lon]);
      }
      const el = d.marcador.getElement();
      if (el) {
        d.forma ??= el.querySelector('path');
        const svg = el.querySelector('svg');
        if (svg && d.rotacao !== rotacao) {
          svg.style.transform = `rotate(${rotacao}deg)`;
          d.rotacao = rotacao;
        }
        if (d.forma && d.cor !== cor) {
          d.forma.setAttribute('fill', cor);
          d.cor = cor;
        }
        el.classList.toggle('selecionado', a.icao === this.selecionado);
        el.classList.toggle('emergencia', Boolean(a.emergencia));
        el.classList.toggle('antigo', (a.idade_posicao ?? 0) > 60);
      }
      const rotulo = this.textoRotulo(a);
      if (rotulo !== d.rotulo) {
        d.marcador.setTooltipContent(rotulo);
        d.rotulo = rotulo;
      }
      const permanente = this.rotulos || a.icao === this.selecionado;
      const tooltip = d.marcador.getTooltip();
      if (tooltip && tooltip.options.permanent !== permanente) {
        d.marcador.unbindTooltip();
        d.marcador.bindTooltip(rotulo, { direction: 'top', offset: [0, -12], permanent: permanente });
        if (permanente) d.marcador.openTooltip();
      }
      this.desenharRastro(a.icao, d, rastros.get(a.icao) ?? []);
    }
    for (const [icao, d] of this.desenhos) {
      if (!vistos.has(icao)) {
        d.marcador.remove();
        for (const s of d.segmentos) s.linha.remove();
        this.desenhos.delete(icao);
      }
    }
  }

  private rastroVisivel(icao: string): boolean {
    return this.modoRastros === 'todos' || (this.modoRastros === 'selecionado' && icao === this.selecionado);
  }

  private desenharRastro(icao: string, d: Desenho, pontos: PontoRastro[]): void {
    if (!this.rastroVisivel(icao)) {
      if (d.segmentos.length) {
        for (const s of d.segmentos) s.linha.remove();
        d.segmentos = [];
        d.pontos = 0;
      }
      return;
    }
    if (pontos.length < d.pontos) {
      // O rastro foi trocado (reconexão) ou encurtado: redesenha.
      for (const s of d.segmentos) s.linha.remove();
      d.segmentos = [];
      d.pontos = 0;
    }
    const peso = icao === this.selecionado ? 3 : 2;
    for (let i = d.pontos; i < pontos.length; i++) {
      const [lat, lon, alt] = pontos[i];
      const cor = corRastro(alt);
      const ultimo = d.segmentos[d.segmentos.length - 1];
      if (ultimo && ultimo.cor === cor) {
        ultimo.linha.addLatLng([lat, lon]);
      } else {
        const anterior = i > 0 ? pontos[i - 1] : null;
        const inicio: L.LatLngExpression[] = anterior ? [[anterior[0], anterior[1]]] : [];
        const linha = L.polyline([...inicio, [lat, lon]], {
          color: cor,
          weight: peso,
          opacity: 0.85,
          interactive: false,
          lineCap: 'round',
          lineJoin: 'round',
        }).addTo(this.grupoRastros);
        d.segmentos.push({ cor, linha });
      }
    }
    d.pontos = pontos.length;
    for (const s of d.segmentos) if (s.linha.options.weight !== peso) s.linha.setStyle({ weight: peso });
  }

  /** Redesenha todos os rastros (troca de modo, seleção ou reconexão). */
  redesenharRastros(avioes: Aviao[], rastros: Map<string, PontoRastro[]>): void {
    for (const d of this.desenhos.values()) {
      for (const s of d.segmentos) s.linha.remove();
      d.segmentos = [];
      d.pontos = 0;
    }
    this.atualizar(avioes, rastros);
  }

  /**
   * Alcance máximo da antena: cada setor de 10° vira um arco na distância recorde,
   * formando a mesma "roseta" do diagrama polar das estatísticas.
   */
  mostrarAlcance(
    estacao: { lat: number; lon: number } | null,
    setoresKm: number[],
    destino: (lat: number, lon: number, rumo: number, km: number) => [number, number],
  ): void {
    this.grupoAlcance.clearLayers();
    if (!estacao || !setoresKm.some((d) => d > 0)) return;
    const passo = 360 / setoresKm.length;
    const pontos: [number, number][] = [];
    setoresKm.forEach((km, i) => {
      if (km <= 0) {
        pontos.push([estacao.lat, estacao.lon]);
        return;
      }
      for (let k = 0; k <= 4; k++) pontos.push(destino(estacao.lat, estacao.lon, i * passo + (k * passo) / 4, km));
    });
    L.polygon(pontos, {
      color: '#0ea5e9',
      weight: 1.5,
      opacity: 0.8,
      fillColor: '#0ea5e9',
      fillOpacity: 0.07,
      interactive: false,
    }).addTo(this.grupoAlcance);
  }
}
