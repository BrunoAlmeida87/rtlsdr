<script lang="ts">
  import { onMount } from 'svelte';
  import { api, mensagemDeErro } from '../../lib/api/cliente';
  import type { EstatisticasAvioes, EstatisticasAvioesHistorico } from '../../lib/api/tipos-abas';
  import { avisos } from '../../lib/app/avisos.svelte';
  import { confirmar } from '../../lib/app/confirmacao.svelte';
  import GraficoAlcance from '../../lib/graficos/GraficoAlcance.svelte';
  import GraficoBarras from '../../lib/graficos/GraficoBarras.svelte';
  import { dataHora, distancia, numero, type UnidadesAviacao } from '../../lib/util/unidades';

  interface Props {
    unidades: UnidadesAviacao;
    alcanceSessao: number[];
    agora: EstatisticasAvioes | null;
  }
  let { unidades, alcanceSessao, agora }: Props = $props();

  let dados = $state<EstatisticasAvioesHistorico | null>(null);

  async function carregar() {
    try {
      dados = await api.get<EstatisticasAvioesHistorico>('/api/avioes/estatisticas');
    } catch (e) {
      const m = mensagemDeErro(e);
      avisos.erro(m.mensagem, m.dica);
    }
  }

  onMount(() => {
    void carregar();
    const t = setInterval(carregar, 30_000);
    return () => clearInterval(t);
  });

  /** O recorde exibido inclui o que esta sessão já superou (o banco é atualizado aos poucos). */
  const recorde = $derived(
    (dados?.alcance ?? []).map((s, i) => Math.max(s.distancia_km, alcanceSessao[i] ?? 0)),
  );

  const porHora = $derived.by(() => {
    const agoraH = Math.floor(Date.now() / 3_600_000) * 3600;
    const mapa = new Map((dados?.por_hora ?? []).map((h) => [h.hora, h.avioes]));
    return Array.from({ length: 24 }, (_, k) => {
      const hora = agoraH - (23 - k) * 3600;
      const d = new Date(hora * 1000);
      const v = mapa.get(hora) ?? 0;
      const rotulo = `${String(d.getHours()).padStart(2, '0')}h`;
      return { rotulo, valor: v, dica: `${rotulo}: ${v} ${v === 1 ? 'avião' : 'aviões'}` };
    });
  });

  const porDia = $derived.by(() => {
    const mapa = new Map((dados?.por_dia ?? []).map((d) => [d.dia, d.avioes]));
    const hoje = new Date();
    return Array.from({ length: 30 }, (_, k) => {
      const d = new Date(hoje.getFullYear(), hoje.getMonth(), hoje.getDate() - (29 - k));
      const chave = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
      const v = mapa.get(chave) ?? 0;
      const rotulo = `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`;
      return { rotulo, valor: v, dica: `${rotulo}: ${v} ${v === 1 ? 'avião' : 'aviões'}` };
    });
  });

  function detalheSetor(setor: number): string | null {
    const s = dados?.alcance[setor];
    if (!s?.icao) return null;
    return `${s.icao}, ${dataHora(s.instante)}`;
  }

  async function zerar() {
    const ok = await confirmar({
      titulo: 'Zerar o recorde de alcance?',
      mensagem: 'O diagrama volta a ser montado do zero com os próximos aviões. Útil depois de trocar a antena.',
      confirmar: 'Zerar',
      perigo: true,
    });
    if (!ok) return;
    try {
      await api.delete('/api/avioes/alcance');
      await carregar();
      avisos.sucesso('Recorde de alcance zerado.');
    } catch (e) {
      const m = mensagemDeErro(e);
      avisos.erro(m.mensagem, m.dica);
    }
  }
</script>

<div class="estatisticas">
  <div class="numeros">
    <div class="numero"><span class="rotulo">Aviões agora</span><strong>{agora?.avioes ?? 0}</strong></div>
    <div class="numero"><span class="rotulo">Com posição</span><strong>{agora?.com_posicao ?? 0}</strong></div>
    <div class="numero"><span class="rotulo">Mensagens/s</span><strong>{numero(agora?.mensagens_por_segundo ?? 0, 1)}</strong></div>
    <div class="numero"><span class="rotulo">Mais distante</span><strong>{distancia(agora?.mais_distante_km, unidades)}</strong></div>
  </div>
  {#if !dados?.estacao}
    <p class="caixa-info dica">
      Informe a localização da estação em Configurações para calcular distâncias e o alcance da antena.
    </p>
  {/if}
  <GraficoAlcance recorde={recorde} sessao={alcanceSessao} detalhes={detalheSetor} {unidades} />
  <button class="botao pequeno zerar" onclick={zerar}>Zerar recorde de alcance</button>
  <GraficoBarras titulo="Aviões com posição por hora (últimas 24 h)" itens={porHora} rotuloACada={4} />
  <GraficoBarras titulo="Aviões diferentes por dia (últimos 30 dias)" itens={porDia} rotuloACada={5} />
</div>

<style>
  .estatisticas {
    display: flex;
    flex-direction: column;
    gap: 0.9rem;
    overflow: auto;
    min-height: 0;
    flex: 1;
    padding-bottom: 0.5rem;
  }
  .numeros {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 0.5rem;
  }
  .numero {
    display: flex;
    flex-direction: column;
    padding: 0.45rem 0.6rem;
    background: var(--fundo-3);
    border-radius: var(--raio-p);
  }
  .numero .rotulo {
    margin: 0;
  }
  .numero strong {
    font-size: 1.15rem;
    font-weight: 600;
  }
  .zerar {
    align-self: flex-end;
  }
  p {
    margin: 0;
  }
</style>
