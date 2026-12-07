<script lang="ts">
  /**
   * Espectro (em cima) + cascata (embaixo).
   * - Clique: sintoniza (ajustado ao passo). Arrastar a faixa amarela: sintoniza continuamente.
   * - Arrastar em outro ponto: desloca a vista (com zoom). Duplo clique: mostra tudo.
   * - Roda do mouse: muda a frequência um passo. Ctrl + roda ou pinça: zoom.
   */
  import { onDestroy, onMount } from 'svelte';
  import type { Modo } from '../../lib/api/tipos';
  import { Cascata } from '../../lib/espectro/cascata';
  import {
    type Vista,
    deslocarVista,
    freqParaX,
    largura as larguraVista,
    limitarVista,
    reamostrarLinha,
    vistasIguais,
    xParaFreq,
    zoomVista,
  } from '../../lib/espectro/vista';
  import { receptor } from '../../lib/motor/receptor.svelte';
  import type { QuadroEspectro } from '../../lib/protocolo';
  import {
    ajustarAoPasso,
    formatarFrequencia,
    passoGrade,
    rotuloGrade,
  } from '../../lib/util/formatos';

  interface Props {
    paleta: string;
    dbMin: number;
    dbMax: number;
    picos: boolean;
    /** Ajusta a escala de dB sozinho, acompanhando o piso de ruído. */
    escalaAuto: boolean;
    aoAutoEscala: (min: number, max: number, automatico: boolean) => void;
  }
  let { paleta, dbMin, dbMax, picos, escalaAuto, aoAutoEscala }: Props = $props();

  const LARGURA_MIN_VISTA = 2_000;
  const ALTURA_EIXO = 20; // px (CSS) reservados para os rótulos de frequência

  let raiz = $state<HTMLDivElement>();
  let canvasEspectro = $state<HTMLCanvasElement>();
  let canvasCascata = $state<HTMLCanvasElement>();
  let proporcao = $state(lerProporcao());
  let vista = $state<Vista>({ inicio: 0, fim: 1 });
  let larguraCss = $state(0);
  let cursor = $state<{ x: number; hz: number; db: number | null } | null>(null);
  let modoCascata = $state<'webgl' | 'canvas'>('webgl');

  let cascata: Cascata | null = null;
  let ultimo: QuadroEspectro | null = null;
  let linhaVista = new Uint8Array(0);
  let linhaPico = new Float32Array(0);
  let sujo = true;
  let quadroAnimacao = 0;
  let pararOuvir: (() => void) | null = null;
  let limitesAnteriores: Vista | null = null;

  const est = $derived(receptor.estado);
  const limites = $derived<Vista | null>(
    est ? { inicio: est.centro_hz - est.taxa / 2, fim: est.centro_hz + est.taxa / 2 } : null,
  );
  const dpr = () => Math.min(window.devicePixelRatio || 1, 2);

  function lerProporcao(): number {
    try {
      const v = Number(localStorage.getItem('sdrstudio.proporcaoEspectro'));
      return v >= 0.15 && v <= 0.85 ? v : 0.4;
    } catch {
      return 0.4;
    }
  }

  // Acompanha mudanças na faixa recebida (troca de centro ou de taxa).
  $effect(() => {
    const l = limites;
    if (!l || !est) return;
    const ant = limitesAnteriores;
    if (!ant || !vistasIguais(ant, l)) {
      const estavaTudo = !ant || vistasIguais(vista, ant, larguraVista(ant) * 0.001);
      let nova: Vista;
      if (estavaTudo) {
        nova = { ...l };
      } else {
        const w = larguraVista(vista);
        const deslocamento = vista.inicio - (ant?.inicio ?? l.inicio);
        nova = limitarVista({ inicio: l.inicio + deslocamento, fim: l.inicio + deslocamento + w }, l, LARGURA_MIN_VISTA);
        if (est.vfo_hz < nova.inicio || est.vfo_hz > nova.fim) {
          nova = limitarVista({ inicio: est.vfo_hz - w / 2, fim: est.vfo_hz + w / 2 }, l, LARGURA_MIN_VISTA);
        }
      }
      limitesAnteriores = { ...l };
      vista = nova;
    }
  });

  // Pede ao backend o trecho visível com um ponto por pixel.
  $effect(() => {
    const v = vista;
    const pontos = Math.max(64, Math.min(4096, Math.round(larguraCss * dpr())));
    if (larguraCss > 0 && v.fim > v.inicio) {
      receptor.definirVista(v.inicio, v.fim, pontos);
      cascata?.definirVista(v);
      sujo = true;
    }
  });

  $effect(() => {
    cascata?.definirPaleta(paleta);
  });

  $effect(() => {
    const e = est;
    cascata?.definirEscala(e?.db_piso ?? -150, e?.db_passo ?? 160 / 255, dbMin, dbMax);
    sujo = true;
  });

  $effect(() => {
    // redesenha ao mudar VFO, largura, modo ou opções de exibição
    void est?.vfo_hz;
    void est?.largura_hz;
    void est?.modo;
    void picos;
    sujo = true;
  });

  let ultimaAutoEscala = 0;
  let ruidoSuave: number | null = null;

  function aoQuadro(q: QuadroEspectro): void {
    ultimo = q;
    cascata?.adicionarLinha(q.valores, q.inicioHz, q.fimHz);
    sujo = true;
    if (escalaAuto && performance.now() - ultimaAutoEscala > 1000) {
      ultimaAutoEscala = performance.now();
      escalaAutomatica();
    }
  }

  /** Piso de ruído = percentil 20 do quadro; a escala vai de ruído−10 a ruído+55 dB. */
  function escalaAutomatica(): void {
    const e = est;
    if (!ultimo || !e || ultimo.valores.length < 16) return;
    const ordenados = Uint8Array.from(ultimo.valores).sort();
    const ruido = e.db_piso + ordenados[Math.floor(ordenados.length * 0.2)] * e.db_passo;
    ruidoSuave = ruidoSuave === null ? ruido : ruidoSuave * 0.7 + ruido * 0.3;
    const min = Math.round((ruidoSuave - 10) / 5) * 5;
    const max = min + 65;
    if (Math.abs(min - dbMin) >= 5 || Math.abs(max - dbMax) >= 5) {
      aoAutoEscala(Math.max(-150, min), Math.min(10, max), true);
    }
  }

  function redimensionar(): void {
    if (!raiz || !canvasEspectro || !canvasCascata) return;
    const r = dpr();
    const caixaE = canvasEspectro.getBoundingClientRect();
    const caixaC = canvasCascata.getBoundingClientRect();
    larguraCss = caixaE.width;
    canvasEspectro.width = Math.max(1, Math.round(caixaE.width * r));
    canvasEspectro.height = Math.max(1, Math.round(caixaE.height * r));
    cascata?.redimensionar(Math.round(caixaC.width * r), Math.round(caixaC.height * r), Math.round(caixaC.height));
    sujo = true;
  }

  // ------------------------------------------------------------------ desenho do espectro
  function faixaCanal(vfo: number, bw: number, modo: Modo): [number, number] {
    if (modo === 'USB') return [vfo, vfo + bw];
    if (modo === 'LSB') return [vfo - bw, vfo];
    return [vfo - bw / 2, vfo + bw / 2];
  }

  function estilo(nome: string): string {
    return getComputedStyle(raiz!).getPropertyValue(nome).trim() || '#888';
  }

  function desenharEspectro(): void {
    const c = canvasEspectro;
    if (!c || !raiz) return;
    const g = c.getContext('2d');
    if (!g) return;
    const r = dpr();
    const W = c.width;
    const H = c.height;
    const eixo = ALTURA_EIXO * r;
    const hGrafico = H - eixo;
    g.fillStyle = estilo('--espectro-fundo');
    g.fillRect(0, 0, W, H);
    if (vista.fim <= vista.inicio) return;
    const yDe = (db: number) => ((dbMax - db) / (dbMax - dbMin)) * hGrafico;

    // Grade horizontal (dB)
    g.font = `${11 * r}px ${getComputedStyle(raiz).fontFamily}`;
    g.lineWidth = 1;
    g.strokeStyle = estilo('--espectro-grade');
    g.fillStyle = estilo('--espectro-rotulo');
    const passoDb = dbMax - dbMin > 80 ? 20 : 10;
    g.textBaseline = 'middle';
    g.textAlign = 'left';
    for (let db = Math.ceil(dbMin / passoDb) * passoDb; db <= dbMax; db += passoDb) {
      const y = Math.round(yDe(db)) + 0.5;
      g.beginPath();
      g.moveTo(0, y);
      g.lineTo(W, y);
      g.stroke();
      if (y > 8 * r && y < hGrafico - 6 * r) g.fillText(`${db}`, 4 * r, y);
    }

    // Grade vertical (frequência)
    const passoF = passoGrade(larguraVista(vista), Math.max(2, larguraCss / 110));
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    for (let f = Math.ceil(vista.inicio / passoF) * passoF; f <= vista.fim; f += passoF) {
      const x = Math.round(freqParaX(f, vista, W)) + 0.5;
      g.beginPath();
      g.moveTo(x, 0);
      g.lineTo(x, hGrafico);
      g.stroke();
      g.fillText(rotuloGrade(f, passoF), x, hGrafico + eixo / 2);
    }

    // Faixa do canal (VFO)
    if (est) {
      const [a, b] = faixaCanal(est.vfo_hz, est.largura_hz, est.modo);
      const xa = freqParaX(a, vista, W);
      const xb = freqParaX(b, vista, W);
      g.fillStyle = estilo('--vfo-faixa');
      g.fillRect(xa, 0, Math.max(1, xb - xa), hGrafico);
      const xv = Math.round(freqParaX(est.vfo_hz, vista, W)) + 0.5;
      g.strokeStyle = estilo('--vfo');
      g.lineWidth = Math.max(1, r);
      g.beginPath();
      g.moveTo(xv, 0);
      g.lineTo(xv, hGrafico);
      g.stroke();
    }

    // Traço do espectro
    const q = ultimo;
    if (q && est) {
      if (linhaVista.length !== W) {
        linhaVista = new Uint8Array(W);
        linhaPico = new Float32Array(W).fill(-999);
      }
      reamostrarLinha(q.valores, { inicio: q.inicioHz, fim: q.fimHz }, vista, linhaVista);
      const piso = est.db_piso;
      const passo = est.db_passo;
      const pontos: number[] = new Array(W);
      for (let x = 0; x < W; x++) {
        const db = piso + linhaVista[x] * passo;
        pontos[x] = Math.min(hGrafico, Math.max(0, yDe(db)));
        if (picos) {
          linhaPico[x] = db > linhaPico[x] ? db : linhaPico[x] - 0.15;
        }
      }
      const grad = g.createLinearGradient(0, 0, 0, hGrafico);
      grad.addColorStop(0, estilo('--espectro-preench'));
      grad.addColorStop(1, 'rgba(0,0,0,0)');
      g.beginPath();
      g.moveTo(0, hGrafico);
      for (let x = 0; x < W; x++) g.lineTo(x, pontos[x]);
      g.lineTo(W - 1, hGrafico);
      g.closePath();
      g.fillStyle = grad;
      g.fill();
      g.beginPath();
      for (let x = 0; x < W; x++) {
        if (x === 0) g.moveTo(x, pontos[x]);
        else g.lineTo(x, pontos[x]);
      }
      g.strokeStyle = estilo('--espectro-linha');
      g.lineWidth = Math.max(1, r);
      g.stroke();
      if (picos) {
        g.beginPath();
        for (let x = 0; x < W; x++) {
          const y = Math.min(hGrafico, Math.max(0, yDe(linhaPico[x])));
          if (x === 0) g.moveTo(x, y);
          else g.lineTo(x, y);
        }
        g.strokeStyle = 'rgba(251, 191, 36, 0.55)';
        g.lineWidth = 1;
        g.stroke();
      }
    } else if (!est || est.estado === 'parado') {
      g.fillStyle = estilo('--espectro-rotulo');
      g.textAlign = 'center';
      g.fillText('Receptor desligado', W / 2, hGrafico / 2);
    }

    // Cursor
    if (cursor) {
      const x = Math.round(cursor.x * r) + 0.5;
      g.strokeStyle = 'rgba(255,255,255,0.35)';
      g.lineWidth = 1;
      g.setLineDash([4 * r, 4 * r]);
      g.beginPath();
      g.moveTo(x, 0);
      g.lineTo(x, hGrafico);
      g.stroke();
      g.setLineDash([]);
    }
  }

  function laco(): void {
    quadroAnimacao = requestAnimationFrame(laco);
    if (sujo) {
      sujo = false;
      desenharEspectro();
    }
    cascata?.desenhar();
  }

  // ------------------------------------------------------------------ interação
  type Gesto =
    | { tipo: 'clique'; x0: number; vista0: Vista; id: number }
    | { tipo: 'arrastar-vfo'; id: number }
    | { tipo: 'deslocar'; x0: number; vista0: Vista; id: number }
    | { tipo: 'pinca'; d0: number; vista0: Vista; meio: number };
  let gesto: Gesto | null = null;
  const toques = new Map<number, number>();

  function xLocal(e: PointerEvent | WheelEvent | MouseEvent): number {
    const caixa = raiz!.getBoundingClientRect();
    return e.clientX - caixa.left;
  }

  function hzEm(x: number): number {
    return xParaFreq(x, vista, larguraCss);
  }

  function pertoDoVfo(x: number): boolean {
    if (!est) return false;
    const [a, b] = faixaCanal(est.vfo_hz, est.largura_hz, est.modo);
    const xa = freqParaX(a, vista, larguraCss);
    const xb = freqParaX(b, vista, larguraCss);
    const xv = freqParaX(est.vfo_hz, vista, larguraCss);
    return (x >= xa - 4 && x <= xb + 4) || Math.abs(x - xv) <= 6;
  }

  function sintonizarEm(x: number, ajustar = true): void {
    if (!est) return;
    const hz = hzEm(x);
    receptor.sintonizar(ajustar ? ajustarAoPasso(hz, est.passo_hz) : hz);
  }

  function aoPressionar(e: PointerEvent): void {
    if (e.button !== 0 || !limites) return;
    const x = xLocal(e);
    toques.set(e.pointerId, x);
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    if (toques.size === 2) {
      const [x1, x2] = [...toques.values()];
      gesto = { tipo: 'pinca', d0: Math.abs(x2 - x1) || 1, vista0: { ...vista }, meio: hzEm((x1 + x2) / 2) };
      return;
    }
    gesto = pertoDoVfo(x)
      ? { tipo: 'arrastar-vfo', id: e.pointerId }
      : { tipo: 'clique', x0: x, vista0: { ...vista }, id: e.pointerId };
  }

  function aoMover(e: PointerEvent): void {
    const x = xLocal(e);
    if (toques.has(e.pointerId)) toques.set(e.pointerId, x);
    atualizarCursor(e, x);
    if (!gesto || !limites) {
      if (raiz) raiz.style.cursor = pertoDoVfo(x) ? 'ew-resize' : 'crosshair';
      return;
    }
    if (gesto.tipo === 'pinca' && toques.size === 2) {
      const [x1, x2] = [...toques.values()];
      const fator = (Math.abs(x2 - x1) || 1) / gesto.d0;
      vista = zoomVista(gesto.vista0, fator, gesto.meio, limites, LARGURA_MIN_VISTA);
      return;
    }
    if (gesto.tipo === 'arrastar-vfo') {
      sintonizarEm(x);
      return;
    }
    if (gesto.tipo === 'clique' && Math.abs(x - gesto.x0) > 4) {
      gesto = { tipo: 'deslocar', x0: gesto.x0, vista0: gesto.vista0, id: gesto.id };
    }
    if (gesto.tipo === 'deslocar') {
      const deltaHz = -((x - gesto.x0) / larguraCss) * larguraVista(gesto.vista0);
      vista = deslocarVista(gesto.vista0, deltaHz, limites);
    }
  }

  function aoSoltar(e: PointerEvent): void {
    toques.delete(e.pointerId);
    if (gesto?.tipo === 'clique') sintonizarEm(xLocal(e));
    if (gesto?.tipo === 'pinca' && toques.size > 0) {
      gesto = null; // termina a pinça; o dedo restante não faz nada até soltar
      return;
    }
    gesto = null;
  }

  function atualizarCursor(e: PointerEvent | MouseEvent, x: number): void {
    if (e instanceof PointerEvent && e.pointerType === 'touch') return;
    let db: number | null = null;
    if (ultimo && est && larguraCss > 0) {
      const i = Math.round((x / larguraCss) * (linhaVista.length - 1));
      if (i >= 0 && i < linhaVista.length) db = est.db_piso + linhaVista[i] * est.db_passo;
    }
    cursor = { x, hz: hzEm(x), db };
    sujo = true;
  }

  let acumuladoRoda = 0;
  function aoRolar(e: WheelEvent): void {
    if (!limites || !est) return;
    e.preventDefault();
    if (e.ctrlKey || e.metaKey) {
      const fator = Math.exp(-e.deltaY * 0.0025);
      vista = zoomVista(vista, fator, hzEm(xLocal(e)), limites, LARGURA_MIN_VISTA);
      return;
    }
    acumuladoRoda += e.deltaMode === 1 ? e.deltaY * 33 : e.deltaY;
    if (Math.abs(acumuladoRoda) < 50) return;
    const passos = Math.trunc(acumuladoRoda / 50);
    acumuladoRoda -= passos * 50;
    const base = ajustarAoPasso(est.vfo_hz, est.passo_hz);
    receptor.sintonizar(base - passos * est.passo_hz);
  }

  export function zoom(fator: number): void {
    if (!limites || !est) return;
    const ancora = est.vfo_hz >= vista.inicio && est.vfo_hz <= vista.fim ? est.vfo_hz : (vista.inicio + vista.fim) / 2;
    vista = zoomVista(vista, fator, ancora, limites, LARGURA_MIN_VISTA);
  }

  export function verTudo(): void {
    if (limites) vista = { ...limites };
  }

  function autoEscala(): void {
    if (!ultimo || !est) return;
    const dbs = Array.from(ultimo.valores, (v) => est!.db_piso + v * est!.db_passo).sort((a, b) => a - b);
    const ruido = dbs[Math.floor(dbs.length * 0.2)];
    const pico = dbs[dbs.length - 1];
    const min = Math.floor((ruido - 10) / 5) * 5;
    const max = Math.ceil(Math.max(pico + 5, ruido + 40) / 5) * 5;
    aoAutoEscala(Math.max(-150, min), Math.min(10, max), true);
  }

  // Divisor ajustável entre espectro e cascata
  function arrastarDivisor(e: PointerEvent): void {
    const alvo = e.currentTarget as HTMLElement;
    alvo.setPointerCapture(e.pointerId);
    const caixa = raiz!.getBoundingClientRect();
    const mover = (ev: PointerEvent) => {
      proporcao = Math.min(0.85, Math.max(0.15, (ev.clientY - caixa.top) / caixa.height));
    };
    const soltar = () => {
      alvo.removeEventListener('pointermove', mover);
      alvo.removeEventListener('pointerup', soltar);
      try {
        localStorage.setItem('sdrstudio.proporcaoEspectro', String(proporcao));
      } catch {
        /* ignore */
      }
    };
    alvo.addEventListener('pointermove', mover);
    alvo.addEventListener('pointerup', soltar);
  }

  $effect(() => {
    void proporcao;
    requestAnimationFrame(redimensionar);
  });

  onMount(() => {
    cascata = new Cascata(canvasCascata!);
    modoCascata = cascata.modo;
    cascata.definirPaleta(paleta);
    const obs = new ResizeObserver(() => redimensionar());
    obs.observe(raiz!);
    redimensionar();
    if (limites) cascata.definirVista(vista);
    pararOuvir = receptor.ouvirEspectro(aoQuadro);
    raiz!.addEventListener('wheel', aoRolar, { passive: false });
    quadroAnimacao = requestAnimationFrame(laco);
    return () => {
      obs.disconnect();
      raiz?.removeEventListener('wheel', aoRolar);
    };
  });

  onDestroy(() => {
    cancelAnimationFrame(quadroAnimacao);
    pararOuvir?.();
  });

  const faixaCascata = $derived.by(() => {
    if (!est || larguraCss === 0) return null;
    const [a, b] = faixaCanal(est.vfo_hz, est.largura_hz, est.modo);
    const xa = freqParaX(a, vista, larguraCss);
    const xb = freqParaX(b, vista, larguraCss);
    return { esquerda: xa, largura: Math.max(1, xb - xa), vfo: freqParaX(est.vfo_hz, vista, larguraCss) };
  });
</script>

<div
  class="painel"
  bind:this={raiz}
  style:--proporcao={proporcao}
  role="application"
  aria-label="Espectro e cascata. Clique para sintonizar."
  onpointerdown={aoPressionar}
  onpointermove={aoMover}
  onpointerup={aoSoltar}
  onpointercancel={aoSoltar}
  onpointerleave={() => {
    cursor = null;
    sujo = true;
  }}
  ondblclick={verTudo}
>
  <div class="espectro">
    <canvas bind:this={canvasEspectro} aria-hidden="true"></canvas>
    <div class="ferramentas" role="toolbar" aria-label="Zoom">
      <button class="botao pequeno" title="Menos zoom" onpointerdown={(e) => e.stopPropagation()} onclick={() => zoom(0.5)}>−</button>
      <button class="botao pequeno" title="Mais zoom" onpointerdown={(e) => e.stopPropagation()} onclick={() => zoom(2)}>+</button>
      <button class="botao pequeno" title="Ver toda a faixa recebida (duplo clique)" onpointerdown={(e) => e.stopPropagation()} onclick={verTudo}>Tudo</button>
      <button class="botao pequeno" title="Ajustar a escala de dB automaticamente" onpointerdown={(e) => e.stopPropagation()} onclick={autoEscala}>Auto dB</button>
    </div>
    {#if cursor}
      <div
        class="leitura"
        style:left={`${Math.min(Math.max(cursor.x, 70), larguraCss - 70)}px`}
      >
        {formatarFrequencia(cursor.hz, 4)}{#if cursor.db !== null} · {cursor.db.toFixed(0)} dB{/if}
      </div>
    {/if}
  </div>
  <div
    class="divisor"
    role="separator"
    aria-orientation="horizontal"
    aria-label="Ajustar altura do espectro"
    onpointerdown={(e) => {
      e.stopPropagation();
      arrastarDivisor(e);
    }}
  ></div>
  <div class="cascata">
    <canvas bind:this={canvasCascata} aria-hidden="true"></canvas>
    {#if faixaCascata}
      <div class="faixa" style:left={`${faixaCascata.esquerda}px`} style:width={`${faixaCascata.largura}px`}></div>
      <div class="linha-vfo" style:left={`${faixaCascata.vfo}px`}></div>
    {/if}
    {#if modoCascata === 'canvas'}
      <span class="aviso-modo etiqueta">Sem WebGL: desenho simplificado</span>
    {/if}
  </div>
</div>

<style>
  .painel {
    position: relative;
    height: 100%;
    display: grid;
    grid-template-rows: calc(var(--proporcao) * 100%) 6px 1fr;
    background: var(--espectro-fundo);
    touch-action: none;
    user-select: none;
    cursor: crosshair;
    overflow: hidden;
  }
  .espectro,
  .cascata {
    position: relative;
    min-height: 0;
    overflow: hidden;
  }
  canvas {
    display: block;
    width: 100%;
    height: 100%;
  }
  .divisor {
    background: var(--fundo-3);
    border-top: 1px solid var(--borda);
    border-bottom: 1px solid var(--borda);
    cursor: row-resize;
  }
  .ferramentas {
    position: absolute;
    top: 6px;
    right: 6px;
    display: flex;
    gap: 4px;
    opacity: 0.75;
  }
  .ferramentas:hover {
    opacity: 1;
  }
  .ferramentas .botao {
    background: rgba(15, 20, 25, 0.75);
    border-color: rgba(255, 255, 255, 0.15);
    color: #e6edf3;
  }
  .leitura {
    position: absolute;
    top: 6px;
    transform: translateX(-50%);
    padding: 2px 8px;
    border-radius: 4px;
    background: rgba(15, 20, 25, 0.85);
    color: #e6edf3;
    font-family: var(--mono);
    font-size: 12px;
    pointer-events: none;
    white-space: nowrap;
  }
  .faixa {
    position: absolute;
    top: 0;
    bottom: 0;
    background: rgba(250, 204, 21, 0.1);
    border-left: 1px solid rgba(250, 204, 21, 0.35);
    border-right: 1px solid rgba(250, 204, 21, 0.35);
    pointer-events: none;
  }
  .linha-vfo {
    position: absolute;
    top: 0;
    bottom: 0;
    width: 1px;
    background: rgba(250, 204, 21, 0.6);
    pointer-events: none;
  }
  .aviso-modo {
    position: absolute;
    left: 6px;
    bottom: 6px;
  }
</style>
