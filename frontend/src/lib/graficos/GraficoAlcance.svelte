<script lang="ts">
  /**
   * Alcance da antena por direção (diagrama polar de 36 setores de 10°):
   * o recorde de todos os tempos e o desta sessão, com legenda e balão por setor.
   */
  import { distancia, KM_POR_MILHA_NAUTICA, pontoCardeal, type UnidadesAviacao } from '../util/unidades';
  import { aneisAlcance } from '../util/geo';

  interface Props {
    recorde: number[];
    sessao: number[];
    detalhes?: (setor: number) => string | null;
    unidades: UnidadesAviacao;
  }
  let { recorde, sessao, detalhes, unidades }: Props = $props();

  let ativo = $state<number | null>(null);
  const TAM = 300;
  const C = TAM / 2;
  const R = C - 28;
  const n = $derived(Math.max(recorde.length, sessao.length, 36));
  const maximo = $derived(Math.max(10, ...recorde, ...sessao));
  // Anéis "redondos" na unidade exibida (NM ou km).
  const fator = $derived(unidades === 'aviacao' ? KM_POR_MILHA_NAUTICA : 1);
  const aneis = $derived(aneisAlcance(maximo / fator, 3).map((v) => v * fator));
  const escala = $derived(R / aneis[aneis.length - 1]);

  function ponto(graus: number, km: number): string {
    const ang = (graus * Math.PI) / 180;
    return `${(C + Math.sin(ang) * km * escala).toFixed(1)},${(C - Math.cos(ang) * km * escala).toFixed(1)}`;
  }

  /** Cada setor vira um arco na sua distância (setores vazios encostam no centro). */
  function poligono(valores: number[]): string {
    const passo = 360 / n;
    const pontos: string[] = [];
    valores.forEach((km, i) => {
      if (km <= 0) {
        pontos.push(`${C},${C}`);
        return;
      }
      for (let k = 0; k <= 4; k++) pontos.push(ponto(i * passo + (k * passo) / 4, km));
    });
    return pontos.join(' ');
  }

  function fatia(setor: number): string {
    const a0 = (setor * (360 / n) * Math.PI) / 180;
    const a1 = ((setor + 1) * (360 / n) * Math.PI) / 180;
    return `M${C},${C}L${C + Math.sin(a0) * R},${C - Math.cos(a0) * R}A${R},${R} 0 0 1 ${C + Math.sin(a1) * R},${C - Math.cos(a1) * R}Z`;
  }

  const temDados = $derived(recorde.some((v) => v > 0) || sessao.some((v) => v > 0));
</script>

<figure class="alcance">
  <figcaption>Alcance por direção</figcaption>
  <div class="legenda">
    <span><i class="chave recorde"></i>Recorde (todos os dias)</span>
    <span><i class="chave sessao"></i>Desde que a aba foi ligada</span>
  </div>
  <svg viewBox="0 0 {TAM} {TAM}" role="img" aria-label="Diagrama polar do alcance da antena por direção" onpointerleave={() => (ativo = null)}>
    {#each aneis as km (km)}
      <circle class="anel" cx={C} cy={C} r={km * escala} />
      <text class="eixo" x={C + 3} y={C - km * escala - 3}>{distancia(km, unidades)}</text>
    {/each}
    {#each ['N', 'L', 'S', 'O'] as p, i (p)}
      {@const ang = (i * 90 * Math.PI) / 180}
      <line class="anel" x1={C} y1={C} x2={C + Math.sin(ang) * R} y2={C - Math.cos(ang) * R} />
      <text class="cardeal" x={C + Math.sin(ang) * (R + 14)} y={C - Math.cos(ang) * (R + 14)} text-anchor="middle" dominant-baseline="middle">{p}</text>
    {/each}
    {#if temDados}
      <polygon class="recorde" points={poligono(recorde)} />
      <polygon class="sessao" points={poligono(sessao)} />
    {/if}
    {#each Array.from({ length: n }, (_, i) => i) as i (i)}
      <path class="alvo" class:ativo={ativo === i} d={fatia(i)} role="presentation" onpointerenter={() => (ativo = i)} />
    {/each}
  </svg>
  <p class="detalhe" aria-live="polite">
    {#if ativo !== null}
      {@const graus = ativo * (360 / n)}
      <strong>{graus}°–{graus + 360 / n}° ({pontoCardeal(graus + 180 / n)})</strong>:
      recorde {distancia(recorde[ativo] || null, unidades)}{detalhes?.(ativo) ? ` (${detalhes(ativo)})` : ''},
      sessão {distancia(sessao[ativo] || null, unidades)}
    {:else if !temDados}
      Ainda sem posições recebidas. O diagrama se forma conforme os aviões aparecem.
    {:else}
      Passe o mouse sobre uma direção para ver a distância.
    {/if}
  </p>
</figure>

<style>
  .alcance {
    margin: 0;
  }
  figcaption {
    font-size: 0.85em;
    color: var(--texto-2);
  }
  svg {
    display: block;
    width: 100%;
    max-width: 340px;
    margin: 0 auto;
  }
  .legenda {
    display: flex;
    flex-wrap: wrap;
    gap: 0.2rem 1rem;
    font-size: 0.82em;
    color: var(--texto-2);
    margin: 0.3rem 0;
  }
  .chave {
    display: inline-block;
    width: 14px;
    height: 3px;
    border-radius: 2px;
    vertical-align: middle;
    margin-right: 0.35rem;
  }
  .chave.recorde {
    background: var(--serie-1);
  }
  .chave.sessao {
    background: var(--serie-2);
  }
  .anel {
    fill: none;
    stroke: var(--grafico-grade);
    stroke-width: 1;
  }
  .eixo {
    fill: var(--texto-3);
    font-size: 10px;
  }
  .cardeal {
    fill: var(--texto-2);
    font-size: 11px;
    font-weight: 600;
  }
  .recorde {
    fill: color-mix(in srgb, var(--serie-1) 10%, transparent);
    stroke: var(--serie-1);
    stroke-width: 2;
    stroke-linejoin: round;
  }
  .sessao {
    fill: none;
    stroke: var(--serie-2);
    stroke-width: 2;
    stroke-linejoin: round;
  }
  .alvo {
    fill: transparent;
  }
  .alvo.ativo {
    fill: color-mix(in srgb, var(--texto) 8%, transparent);
  }
  .detalhe {
    margin: 0.3rem 0 0;
    font-size: 0.85em;
    color: var(--texto-2);
    min-height: 2.4em;
  }
</style>
