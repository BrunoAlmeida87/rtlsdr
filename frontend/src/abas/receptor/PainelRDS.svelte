<script lang="ts">
  import type { EstadoRDS } from '../../lib/api/tipos';

  interface Props {
    rds: EstadoRDS | null;
    estereo: boolean;
  }
  let { rds, estereo }: Props = $props();

  const hora = $derived.by(() => {
    if (!rds?.ct) return null;
    const d = new Date(rds.ct);
    return Number.isNaN(d.getTime())
      ? null
      : d.toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' });
  });
</script>

<div class="rds">
  <div class="linha-ps">
    <span class="ps mono" class:vazio={!rds?.ps}>{rds?.ps?.trimEnd() || '········'}</span>
    <span class="etiqueta" class:ok={estereo}>{estereo ? 'Estéreo' : 'Mono'}</span>
    <span class="etiqueta" class:ok={rds?.sincronizado} title="Sincronismo RDS">RDS</span>
  </div>
  <div class="rt" class:vazio={!rds?.rt}>{rds?.rt || 'Sem RadioText'}</div>
  <dl>
    <dt>PI</dt>
    <dd class="mono">{rds?.pi ?? '—'}</dd>
    <dt>Tipo</dt>
    <dd>{rds?.pty_nome ?? '—'}</dd>
    {#if hora}<dt>Relógio</dt><dd>{hora}</dd>{/if}
    {#if rds?.tp}<dt>Trânsito</dt><dd>{rds.ta ? 'Boletim no ar' : 'Programa com boletins'}</dd>{/if}
  </dl>
  {#if rds}
    <div class="qualidade" title={`Qualidade da recepção RDS: ${rds.qualidade ?? 0}%`}>
      <span style:width={`${Math.min(100, Math.max(0, rds.qualidade ?? 0))}%`}></span>
    </div>
  {/if}
</div>

<style>
  .rds {
    display: flex;
    flex-direction: column;
    gap: 0.4rem;
  }
  .linha-ps {
    display: flex;
    align-items: center;
    gap: 0.4rem;
  }
  .ps {
    flex: 1;
    font-size: 1.35rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    white-space: pre;
  }
  .vazio {
    color: var(--texto-3);
  }
  .rt {
    font-size: 0.92em;
    min-height: 1.3em;
  }
  dl {
    display: grid;
    grid-template-columns: auto 1fr;
    gap: 0.15rem 0.6rem;
    margin: 0;
    font-size: 0.88em;
  }
  dt {
    color: var(--texto-2);
  }
  dd {
    margin: 0;
  }
  .qualidade {
    height: 4px;
    border-radius: 2px;
    background: var(--fundo-4);
    overflow: hidden;
  }
  .qualidade span {
    display: block;
    height: 100%;
    background: var(--sucesso);
  }
</style>
