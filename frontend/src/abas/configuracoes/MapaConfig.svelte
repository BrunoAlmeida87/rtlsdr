<script lang="ts">
  /** Servidor de blocos dos mapas (Aviões, Navios e, nas próximas fases, APRS e Radiossondas). */
  import { mensagemDeErro } from '../../lib/api/cliente';
  import type { ConfigMapa } from '../../lib/api/tipos-abas';
  import { avisos } from '../../lib/app/avisos.svelte';
  import { estado } from '../../lib/app/sistema.svelte';

  const PADRAO: ConfigMapa = {
    url_blocos: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    atribuicao: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  };

  const atual = estado.config?.mapa as ConfigMapa | undefined;
  let url = $state(atual?.url_blocos ?? PADRAO.url_blocos);
  let atribuicao = $state(atual?.atribuicao ?? PADRAO.atribuicao);

  async function salvar(e: SubmitEvent) {
    e.preventDefault();
    if (!/^https?:\/\//.test(url) || !url.includes('{z}') || !url.includes('{x}') || !url.includes('{y}')) {
      avisos.erro('O endereço precisa começar com http(s):// e ter {z}, {x} e {y}.');
      return;
    }
    try {
      await estado.alterarConfig({ mapa: { url_blocos: url.trim(), atribuicao: atribuicao.trim() } });
      avisos.sucesso('Mapa salvo. Abra a aba Aviões ou Navios de novo para ver a mudança.');
    } catch (err) {
      const m = mensagemDeErro(err);
      avisos.erro(m.mensagem, m.dica);
    }
  }

  function restaurar() {
    url = PADRAO.url_blocos;
    atribuicao = PADRAO.atribuicao;
  }
</script>

<form class="mapa-config" onsubmit={salvar}>
  <p class="dica">
    Por padrão os mapas usam os blocos públicos do OpenStreetMap, que precisam de internet e pedem uso moderado.
    Se você tiver outro servidor de mapas (inclusive um local, para usar sem internet), informe o endereço abaixo.
  </p>
  <label>
    <span class="rotulo">Endereço dos blocos</span>
    <input class="campo mono" bind:value={url} maxlength="300" required />
  </label>
  <label>
    <span class="rotulo">Atribuição (créditos exibidos no canto do mapa)</span>
    <input class="campo mono" bind:value={atribuicao} maxlength="300" />
  </label>
  <div class="acoes">
    <button class="botao" type="button" onclick={restaurar}>Restaurar o padrão</button>
    <button class="botao primario" type="submit">Salvar</button>
  </div>
</form>

<style>
  .mapa-config {
    display: flex;
    flex-direction: column;
    gap: 0.7rem;
  }
  label {
    display: flex;
    flex-direction: column;
  }
  p {
    margin: 0;
  }
  .acoes {
    display: flex;
    justify-content: flex-end;
    gap: 0.5rem;
  }
</style>
