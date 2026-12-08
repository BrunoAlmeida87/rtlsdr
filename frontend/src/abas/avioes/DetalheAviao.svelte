<script lang="ts">
  import type { Aviao } from '../../lib/api/tipos-abas';
  import { corAltitude } from '../../lib/util/geo';
  import {
    altitude,
    coordenadas,
    dataHora,
    distancia,
    ha,
    numero,
    razaoSubida,
    rumo,
    velocidadeAviao,
    type UnidadesAviacao,
  } from '../../lib/util/unidades';

  interface Props {
    aviao: Aviao;
    unidades: UnidadesAviacao;
    aoFechar: () => void;
    aoCentralizar: () => void;
  }
  let { aviao: a, unidades, aoFechar, aoCentralizar }: Props = $props();
</script>

<section class="detalhe" aria-label="Detalhes do avião {a.indicativo ?? a.icao}">
  <header>
    <div>
      <h3>{a.indicativo ?? 'Sem indicativo'}</h3>
      <span class="mono icao">ICAO {a.icao}{a.pais ? ` · ${a.pais}` : ''}</span>
    </div>
    <button class="botao icone pequeno" onclick={aoFechar} aria-label="Fechar detalhes">✕</button>
  </header>
  {#if a.emergencia}
    <div class="emergencia" role="alert">⚠️ {a.emergencia.charAt(0).toUpperCase() + a.emergencia.slice(1)}{a.squawk ? ` (squawk ${a.squawk})` : ''}</div>
  {/if}
  <dl>
    <dt>Altitude</dt>
    <dd><i class="cor" style:background={corAltitude(a.altitude_ft, a.no_solo)}></i>{altitude(a.altitude_ft, unidades, a.no_solo)}</dd>
    {#if a.altitude_gnss_ft !== null}<dt>Altitude GNSS</dt><dd>{altitude(a.altitude_gnss_ft, unidades)}</dd>{/if}
    <dt>Razão vertical</dt>
    <dd>{razaoSubida(a.razao_fpm, unidades)}</dd>
    <dt>Velocidade solo</dt>
    <dd>{velocidadeAviao(a.velocidade_kt, unidades)}</dd>
    {#if a.velocidade_ar_kt !== null}<dt>Velocidade ar</dt><dd>{velocidadeAviao(a.velocidade_ar_kt, unidades)}</dd>{/if}
    <dt>Rumo</dt>
    <dd>{rumo(a.rumo ?? a.proa)}</dd>
    <dt>Squawk</dt>
    <dd class="mono">{a.squawk ?? '—'}</dd>
    <dt>Categoria</dt>
    <dd>{a.categoria ?? '—'}</dd>
    <dt>Posição</dt>
    <dd>{coordenadas(a.lat, a.lon)}{a.idade_posicao !== null && a.idade_posicao > 5 ? ` (há ${ha(a.idade_posicao)})` : ''}</dd>
    <dt>Distância</dt>
    <dd>{distancia(a.distancia_km, unidades)}{a.rumo_estacao !== null ? ` · ${rumo(a.rumo_estacao)}` : ''}</dd>
    <dt>Sinal</dt>
    <dd>{a.nivel_db === null ? '—' : `${numero(a.nivel_db, 1)} dBFS`}</dd>
    <dt>Mensagens</dt>
    <dd>{numero(a.mensagens)}{a.adsb ? '' : ' (só Mode S, sem ADS-B)'}</dd>
    <dt>Visto desde</dt>
    <dd>{dataHora(a.primeiro)}</dd>
  </dl>
  {#if a.lat !== null}
    <button class="botao pequeno" onclick={aoCentralizar}>⌖ Centralizar no mapa</button>
  {/if}
</section>

<style>
  .detalhe {
    display: flex;
    flex-direction: column;
    gap: 0.45rem;
  }
  header {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 0.5rem;
  }
  h3 {
    font-size: 1.1rem;
  }
  .icao {
    font-size: 0.82em;
    color: var(--texto-2);
  }
  .emergencia {
    background: color-mix(in srgb, var(--erro) 18%, transparent);
    border: 1px solid var(--erro);
    border-radius: var(--raio-p);
    padding: 0.3rem 0.5rem;
    font-weight: 600;
  }
  dl {
    display: grid;
    grid-template-columns: max-content 1fr;
    gap: 0.18rem 0.8rem;
    margin: 0;
    font-size: 0.88em;
    font-variant-numeric: tabular-nums;
  }
  dt {
    color: var(--texto-2);
  }
  dd {
    margin: 0;
  }
  .cor {
    display: inline-block;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    margin-right: 0.35rem;
  }
  button.pequeno {
    align-self: flex-start;
  }
</style>
