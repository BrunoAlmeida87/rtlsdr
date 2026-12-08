<script lang="ts">
  import type { Navio } from '../../lib/api/tipos-abas';
  import { corNavio } from '../../lib/util/geo';
  import { coordenadas, dataHora, distancia, ha, numero, rumo, velocidadeNavio, type UnidadesNauticas } from '../../lib/util/unidades';

  interface Props {
    navio: Navio;
    unidades: UnidadesNauticas;
    aoFechar: () => void;
    aoCentralizar: () => void;
  }
  let { navio: n, unidades, aoFechar, aoCentralizar }: Props = $props();

  const CLASSES: Record<string, string> = {
    A: 'Classe A (navios obrigados por norma)',
    B: 'Classe B (embarcações menores)',
    base: 'Estação costeira',
    AtoN: 'Auxílio à navegação',
    SAR: 'Aeronave de busca e salvamento',
  };
</script>

<section class="detalhe" aria-label="Detalhes da embarcação {n.nome ?? n.mmsi}">
  <header>
    <div>
      <h3>{n.nome ?? 'Sem nome'}</h3>
      <span class="sub"><i class="cor" style:background={corNavio(n.categoria)}></i>{n.tipo_texto}</span>
    </div>
    <button class="botao icone pequeno" onclick={aoFechar} aria-label="Fechar detalhes">✕</button>
  </header>
  <dl>
    <dt>MMSI</dt>
    <dd class="mono">{n.mmsi}</dd>
    {#if n.indicativo}<dt>Indicativo</dt><dd class="mono">{n.indicativo}</dd>{/if}
    {#if n.imo}<dt>IMO</dt><dd class="mono">{n.imo}</dd>{/if}
    <dt>Transponder</dt>
    <dd>{CLASSES[n.classe] ?? n.classe}</dd>
    {#if n.status_texto}<dt>Situação</dt><dd>{n.status_texto}</dd>{/if}
    {#if n.destino}<dt>Destino</dt><dd>{n.destino}{n.eta ? ` · chegada prevista ${n.eta}` : ''}</dd>{/if}
    {#if n.classe !== 'base' && n.classe !== 'AtoN'}
      <dt>Velocidade</dt>
      <dd>{velocidadeNavio(n.velocidade_kn, unidades)}</dd>
      <dt>Rumo</dt>
      <dd>{rumo(n.rumo)}{n.proa !== null && n.proa !== n.rumo ? ` · proa ${Math.round(n.proa)}°` : ''}</dd>
    {/if}
    {#if n.comprimento_m || n.boca_m}
      <dt>Dimensões</dt>
      <dd>{n.comprimento_m ?? '?'} × {n.boca_m ?? '?'} m{n.calado_m ? ` · calado ${numero(n.calado_m, 1)} m` : ''}</dd>
    {/if}
    {#if n.altitude_m !== null}<dt>Altitude</dt><dd>{numero(n.altitude_m)} m</dd>{/if}
    <dt>Posição</dt>
    <dd>{coordenadas(n.lat, n.lon)}{n.idade_posicao !== null && n.idade_posicao > 30 ? ` (há ${ha(n.idade_posicao)})` : ''}</dd>
    <dt>Distância</dt>
    <dd>{distancia(n.distancia_km, unidades)}{n.rumo_estacao !== null ? ` · ${rumo(n.rumo_estacao)}` : ''}</dd>
    <dt>Recepção</dt>
    <dd>
      {numero(n.mensagens)} mensagens{n.canal ? ` · canal ${n.canal}` : ''}{n.nivel_db !== null ? ` · ${numero(n.nivel_db, 1)} dB` : ''}
    </dd>
    <dt>Visto desde</dt>
    <dd>{dataHora(n.primeiro)}</dd>
  </dl>
  {#if n.lat !== null}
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
  .sub {
    font-size: 0.85em;
    color: var(--texto-2);
  }
  .cor {
    display: inline-block;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    margin-right: 0.35rem;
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
  button.pequeno {
    align-self: flex-start;
  }
</style>
