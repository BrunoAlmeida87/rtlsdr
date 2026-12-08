<script lang="ts">
  import { onMount, untrack } from 'svelte';
  import { api, mensagemDeErro } from '../../lib/api/cliente';
  import type { ListaDispositivos } from '../../lib/api/tipos';
  import { avisos } from '../../lib/app/avisos.svelte';
  import { estado as sistema } from '../../lib/app/sistema.svelte';
  import Alternar from '../../lib/componentes/Alternar.svelte';
  import AcessoRemoto from './AcessoRemoto.svelte';
  import CartaoDongle from './CartaoDongle.svelte';
  import Decodificadores from './Decodificadores.svelte';
  import MapaConfig from './MapaConfig.svelte';

  let lista = $state<ListaDispositivos | null>(null);
  let carregando = $state(false);
  let logs = $state<string[] | null>(null);
  let local = $state({ nome: '', latitude: '', longitude: '', altitude_m: '0' });
  let porta = $state(8740);

  const cfg = $derived(sistema.config);
  const driverRtl = $derived(lista?.drivers.find((d) => d.tipo === 'rtlsdr') ?? null);
  const dongles = $derived(lista?.dispositivos ?? []);
  const reais = $derived(dongles.filter((d) => d.tipo !== 'simulador'));

  async function carregar(redescobrir = false) {
    carregando = true;
    try {
      lista = await api.get<ListaDispositivos>(`/api/dispositivos?atualizar=true&redescobrir=${redescobrir}`);
    } catch (e) {
      const m = mensagemDeErro(e);
      avisos.erro(m.mensagem, m.dica);
    } finally {
      carregando = false;
    }
  }

  $effect(() => {
    void sistema.versaoDispositivos;
    void carregar();
  });

  $effect(() => {
    // Recarrega a configuração dos dongles quando ela muda (ex.: ganho pelo Receptor).
    const dongles = sistema.config?.dongles;
    if (!dongles) return;
    untrack(() => {
      if (lista) lista.config = { ...lista.config, ...dongles };
    });
  });

  onMount(() => {
    const l = sistema.config?.localizacao;
    if (l) {
      local = {
        nome: l.nome,
        latitude: l.latitude === null ? '' : String(l.latitude),
        longitude: l.longitude === null ? '' : String(l.longitude),
        altitude_m: String(l.altitude_m),
      };
    }
    porta = sistema.config?.servidor.porta ?? 8740;
  });

  function numero(texto: string): number | null {
    const t = texto.trim().replace(',', '.');
    if (t === '') return null;
    const v = Number(t);
    return Number.isFinite(v) ? v : NaN;
  }

  async function salvarLocalizacao(e: SubmitEvent) {
    e.preventDefault();
    const lat = numero(local.latitude);
    const lon = numero(local.longitude);
    const alt = numero(local.altitude_m) ?? 0;
    if (Number.isNaN(lat) || Number.isNaN(lon) || Number.isNaN(alt)) {
      avisos.erro('Latitude, longitude e altitude precisam ser números (ex.: -23,5505).');
      return;
    }
    if ((lat === null) !== (lon === null)) {
      avisos.erro('Preencha latitude e longitude juntas.');
      return;
    }
    try {
      await sistema.alterarConfig({
        localizacao: { nome: local.nome.trim(), latitude: lat, longitude: lon, altitude_m: alt },
      });
      avisos.sucesso('Localização salva.');
    } catch (err) {
      const m = mensagemDeErro(err);
      avisos.erro(m.mensagem, m.dica);
    }
  }

  function usarGps() {
    if (!navigator.geolocation || !window.isSecureContext) {
      avisos.erro(
        'A localização do aparelho só está disponível abrindo o SDR Studio no próprio computador (http://localhost).',
      );
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (p) => {
        local.latitude = p.coords.latitude.toFixed(5);
        local.longitude = p.coords.longitude.toFixed(5);
        if (p.coords.altitude !== null) local.altitude_m = String(Math.round(p.coords.altitude));
        avisos.info('Posição obtida. Confira e clique em "Salvar localização".');
      },
      (err) => avisos.erro(`Não foi possível obter a posição: ${err.message}`),
      { enableHighAccuracy: false, timeout: 15_000 },
    );
  }

  async function mudarTema(tema: 'escuro' | 'claro' | 'sistema') {
    try {
      await sistema.alterarConfig({ interface: { tema } });
    } catch (e) {
      avisos.erro(mensagemDeErro(e).mensagem);
    }
  }

  async function salvarServidor(mudancas: Record<string, unknown>) {
    try {
      await sistema.alterarConfig({ servidor: mudancas });
      if ('porta' in mudancas) avisos.info('A nova porta vale a partir da próxima vez que o SDR Studio abrir.');
    } catch (e) {
      const m = mensagemDeErro(e);
      avisos.erro(m.mensagem, m.dica);
    }
  }

  async function carregarLogs() {
    try {
      logs = (await api.get<{ linhas: string[] }>('/api/logs?n=300')).linhas;
    } catch (e) {
      avisos.erro(mensagemDeErro(e).mensagem);
    }
  }

  async function copiarLogs() {
    if (!logs) return;
    try {
      await navigator.clipboard.writeText(logs.join('\n'));
      avisos.sucesso('Registro copiado.');
    } catch {
      avisos.erro('Não foi possível copiar (o navegador bloqueou a área de transferência).');
    }
  }
</script>

<div class="configuracoes">
  <nav class="indice" aria-label="Seções">
    <a href="#/configuracoes" onclick={(e) => { e.preventDefault(); document.getElementById('cfg-dongles')?.scrollIntoView({ behavior: 'smooth' }); }}>Dongles</a>
    <a href="#/configuracoes" onclick={(e) => { e.preventDefault(); document.getElementById('cfg-local')?.scrollIntoView({ behavior: 'smooth' }); }}>Localização</a>
    <a href="#/configuracoes" onclick={(e) => { e.preventDefault(); document.getElementById('cfg-decodificadores')?.scrollIntoView({ behavior: 'smooth' }); }}>Decodificadores</a>
    <a href="#/configuracoes" onclick={(e) => { e.preventDefault(); document.getElementById('cfg-mapa')?.scrollIntoView({ behavior: 'smooth' }); }}>Mapa</a>
    <a href="#/configuracoes" onclick={(e) => { e.preventDefault(); document.getElementById('cfg-aparencia')?.scrollIntoView({ behavior: 'smooth' }); }}>Aparência</a>
    <a href="#/configuracoes" onclick={(e) => { e.preventDefault(); document.getElementById('cfg-rede')?.scrollIntoView({ behavior: 'smooth' }); }}>Acesso pela rede</a>
    <a href="#/configuracoes" onclick={(e) => { e.preventDefault(); document.getElementById('cfg-sobre')?.scrollIntoView({ behavior: 'smooth' }); }}>Sobre</a>
  </nav>

  <section id="cfg-dongles" class="bloco">
    <div class="cabecalho">
      <h2>Dongles</h2>
      <button class="botao" disabled={carregando} onclick={() => carregar(true)}>
        {carregando ? 'Procurando…' : '🔄 Procurar novamente'}
      </button>
    </div>

    {#if driverRtl && !driverRtl.ok && driverRtl.erro}
      <div class="caixa-erro">
        <strong>{driverRtl.erro.mensagem}</strong>
        {#if driverRtl.erro.dica}<p class="dica">{driverRtl.erro.dica}</p>{/if}
      </div>
    {:else if driverRtl?.ok && reais.length === 0 && lista}
      <div class="caixa-aviso">
        <strong>Nenhum RTL-SDR encontrado.</strong>
        <ul class="dica">
          <li>Confira se o dongle está conectado (de preferência direto no computador, sem hub).</li>
          <li>No Windows, instale o driver WinUSB com o Zadig (veja o README, seção “Driver”).</li>
          <li>Feche outros programas que possam estar usando o dongle (SDR#, SDR++, etc.).</li>
        </ul>
      </div>
    {/if}

    {#if lista && cfg}
      <label class="padrao">
        <span class="rotulo">Dongle padrão para as abas</span>
        <select
          class="campo"
          value={lista.padrao}
          onchange={async (e) => {
            await sistema.alterarConfig({ dispositivo_padrao: e.currentTarget.value });
            await carregar();
          }}
        >
          <option value="auto">Automático (o primeiro livre)</option>
          {#each dongles as d (d.id)}
            <option value={d.id}>{lista.config[d.id]?.apelido || d.nome}{d.serial ? ` (${d.serial})` : ''}</option>
          {/each}
        </select>
      </label>
      {#each dongles as d (d.id)}
        <CartaoDongle
          dispositivo={d}
          config={lista.config[d.id] ?? cfg.dongles[d.id]}
          taxas={lista.taxas}
          padrao={lista.padrao === d.id}
          aoMudar={() => carregar()}
        />
      {/each}
    {/if}
  </section>

  <section id="cfg-local" class="bloco">
    <h2>Localização da estação</h2>
    <p class="dica">Usada para prever passagens de satélites, calcular distâncias de aviões e navios e o alcance da antena.</p>
    <form class="cartao form-local" onsubmit={salvarLocalizacao}>
      <label class="largo">
        <span class="rotulo">Nome do local (opcional)</span>
        <input class="campo" maxlength="80" placeholder="Ex.: Casa, São Paulo" bind:value={local.nome} />
      </label>
      <label>
        <span class="rotulo">Latitude (graus, sul negativo)</span>
        <input class="campo" inputmode="decimal" placeholder="-23,5505" bind:value={local.latitude} />
      </label>
      <label>
        <span class="rotulo">Longitude (graus, oeste negativo)</span>
        <input class="campo" inputmode="decimal" placeholder="-46,6333" bind:value={local.longitude} />
      </label>
      <label>
        <span class="rotulo">Altitude da antena (m)</span>
        <input class="campo" inputmode="decimal" bind:value={local.altitude_m} />
      </label>
      <div class="acoes largo">
        <button class="botao" type="button" onclick={usarGps}>📍 Usar a localização deste aparelho</button>
        <button class="botao primario" type="submit">Salvar localização</button>
      </div>
    </form>
  </section>

  <section id="cfg-decodificadores" class="bloco">
    <h2>Decodificadores externos</h2>
    <Decodificadores />
  </section>

  <section id="cfg-mapa" class="bloco">
    <h2>Mapa</h2>
    <div class="cartao"><MapaConfig /></div>
  </section>

  <section id="cfg-aparencia" class="bloco">
    <h2>Aparência e programa</h2>
    <div class="cartao opcoes">
      {#if cfg}
        <fieldset>
          <legend class="rotulo">Tema</legend>
          <div class="temas">
            {#each [['escuro', 'Escuro'], ['claro', 'Claro'], ['sistema', 'Igual ao sistema']] as [valor, nome] (valor)}
              <label class="tema">
                <input type="radio" name="tema" value={valor} checked={cfg.interface.tema === valor} onchange={() => mudarTema(valor as 'escuro' | 'claro' | 'sistema')} />
                {nome}
              </label>
            {/each}
          </div>
        </fieldset>
        <Alternar
          marcado={cfg.servidor.abrir_navegador}
          rotulo="Abrir o navegador automaticamente ao iniciar o SDR Studio"
          aoMudar={(v) => salvarServidor({ abrir_navegador: v })}
        />
        <label class="porta">
          <span class="rotulo">Porta do servidor local</span>
          <input class="campo" type="number" min="1024" max="65535" bind:value={porta} onchange={() => salvarServidor({ porta })} />
          <span class="dica">Padrão 8740. Mude só se outro programa já usar essa porta.</span>
        </label>
      {/if}
    </div>
  </section>

  <section id="cfg-rede" class="bloco">
    <h2>Acesso pelo celular ou outro computador</h2>
    <div class="cartao"><AcessoRemoto /></div>
  </section>

  <section id="cfg-sobre" class="bloco">
    <h2>Sobre</h2>
    <div class="cartao sobre">
      {#if sistema.sistema}
        <dl>
          <dt>Versão</dt>
          <dd>SDR Studio {sistema.sistema.versao}{sistema.sistema.simulador ? ' (modo simulador)' : ''}</dd>
          <dt>Sistema</dt>
          <dd>{sistema.sistema.plataforma}</dd>
          {#if sistema.sistema.pasta_dados}<dt>Dados</dt><dd class="mono">{sistema.sistema.pasta_dados}</dd>{/if}
          {#if sistema.sistema.arquivo_log}<dt>Registro (log)</dt><dd class="mono">{sistema.sistema.arquivo_log}</dd>{/if}
          {#if driverRtl?.biblioteca}<dt>Driver RTL-SDR</dt><dd class="mono">{driverRtl.biblioteca}</dd>{/if}
        </dl>
      {/if}
      <div class="acoes">
        <button class="botao" onclick={carregarLogs}>{logs ? 'Atualizar registro' : 'Ver registro (log)'}</button>
        {#if logs}<button class="botao" onclick={copiarLogs}>Copiar</button>{/if}
      </div>
      {#if logs}
        <pre class="logs">{logs.length ? logs.join('\n') : 'Registro vazio.'}</pre>
      {/if}
      <div class="legal caixa-info">
        <strong>Uso responsável.</strong> O SDR Studio é apenas receptor e trabalha com sinais abertos: aviação,
        marítimo, meteorologia, radioamador, radiodifusão e sensores. Ele não decodifica comunicações privadas
        (telefonia, pagers, rádio de segurança pública ou sinais criptografados), em respeito à Lei 9.472/97
        (Lei Geral de Telecomunicações) e à Lei 9.296/96. Software livre sob a licença GPL-3.0.
      </div>
    </div>
  </section>
</div>

<style>
  .configuracoes {
    max-width: 980px;
    margin: 0 auto;
    padding: 1rem 1rem 3rem;
    display: flex;
    flex-direction: column;
    gap: 1.6rem;
  }
  .indice {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem 1rem;
    font-size: 0.9em;
  }
  .indice a {
    color: var(--texto-2);
    text-decoration: none;
  }
  .indice a:hover {
    color: var(--destaque);
  }
  .bloco {
    display: flex;
    flex-direction: column;
    gap: 0.8rem;
    scroll-margin-top: 1rem;
  }
  .bloco > p {
    margin: 0;
  }
  h2 {
    font-size: 1.2rem;
  }
  .cabecalho {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
  }
  .padrao {
    display: flex;
    flex-direction: column;
    max-width: 420px;
  }
  .caixa-erro p,
  .caixa-aviso ul {
    margin: 0.35rem 0 0;
  }
  .form-local {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 0.9rem 1.2rem;
  }
  .form-local label {
    display: flex;
    flex-direction: column;
  }
  .largo {
    grid-column: 1 / -1;
  }
  .acoes {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    justify-content: flex-end;
  }
  .opcoes {
    display: flex;
    flex-direction: column;
    gap: 1rem;
  }
  fieldset {
    border: none;
    padding: 0;
    margin: 0;
  }
  .temas {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem 1.2rem;
  }
  .tema {
    display: flex;
    align-items: center;
    gap: 0.35rem;
    cursor: pointer;
  }
  .porta {
    display: flex;
    flex-direction: column;
    max-width: 260px;
  }
  .sobre {
    display: flex;
    flex-direction: column;
    gap: 0.8rem;
  }
  .sobre .acoes {
    justify-content: flex-start;
  }
  dl {
    display: grid;
    grid-template-columns: max-content 1fr;
    gap: 0.3rem 1rem;
    margin: 0;
  }
  dt {
    color: var(--texto-2);
  }
  dd {
    margin: 0;
    overflow-wrap: anywhere;
  }
  .logs {
    max-height: 340px;
    overflow: auto;
    margin: 0;
    padding: 0.7rem;
    background: var(--fundo);
    border: 1px solid var(--borda);
    border-radius: var(--raio-p);
    font-size: 0.78rem;
    white-space: pre-wrap;
  }
  .legal {
    font-size: 0.9em;
  }
</style>
