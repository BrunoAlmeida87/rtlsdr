<script lang="ts">
  import { api, mensagemDeErro } from '../../lib/api/cliente';
  import type { Sistema } from '../../lib/api/tipos';
  import { avisos } from '../../lib/app/avisos.svelte';
  import { estado as sistema } from '../../lib/app/sistema.svelte';
  import Alternar from '../../lib/componentes/Alternar.svelte';

  let senha = $state('');
  let repetir = $state('');
  let salvando = $state(false);
  let mudando = $state(false);

  const cfg = $derived(sistema.config?.acesso_remoto);
  const local = $derived(sistema.sistema?.local ?? false);
  const erroSenha = $derived(
    senha.length > 0 && senha.length < 8
      ? 'A senha precisa de pelo menos 8 caracteres.'
      : repetir.length > 0 && senha !== repetir
        ? 'As senhas não conferem.'
        : null,
  );

  async function definirSenha(e: SubmitEvent) {
    e.preventDefault();
    if (erroSenha || senha !== repetir) return;
    salvando = true;
    try {
      await api.post('/api/acesso-remoto/senha', { senha });
      senha = '';
      repetir = '';
      await sistema.recarregarConfig();
    } catch (err) {
      const m = mensagemDeErro(err);
      avisos.erro(m.mensagem, m.dica);
    } finally {
      salvando = false;
    }
  }

  async function alterar(ativo: boolean, exigirLocal?: boolean) {
    mudando = true;
    try {
      const r = await api.put<{ reiniciando: boolean }>('/api/acesso-remoto', {
        ativo,
        exigir_senha_local: exigirLocal,
      });
      if (r.reiniciando) {
        // O servidor reinicia para passar a aceitar (ou recusar) conexões da rede.
        await new Promise((ok) => setTimeout(ok, 2500));
      }
      await sistema.recarregarConfig();
      sistema.sistema = await api.get<Sistema>('/api/sistema');
    } catch (err) {
      const m = mensagemDeErro(err);
      avisos.erro(m.mensagem, m.dica);
    } finally {
      mudando = false;
    }
  }
</script>

{#if !local}
  <p class="caixa-info">
    Você está acessando pela rede. Estas opções só podem ser alteradas no computador onde o SDR Studio está
    instalado.
  </p>
  <button class="botao" onclick={async () => { await api.post('/api/sessao/sair'); location.reload(); }}>Sair desta sessão</button>
{:else if cfg}
  <div class="acesso">
    <p class="dica">
      Permite abrir o SDR Studio no celular ou em outro computador da mesma rede Wi-Fi. Exige senha. Não abra a
      porta no roteador para a internet.
    </p>

    <form class="senha" onsubmit={definirSenha}>
      <h4>{cfg.senha_definida ? 'Trocar a senha' : 'Definir uma senha'}</h4>
      <div class="linha">
        <input class="campo" type="password" autocomplete="new-password" placeholder="Nova senha (mín. 8 caracteres)" aria-label="Nova senha" bind:value={senha} />
        <input class="campo" type="password" autocomplete="new-password" placeholder="Repita a senha" aria-label="Repita a senha" bind:value={repetir} />
        <button class="botao" type="submit" disabled={salvando || !senha || !!erroSenha || senha !== repetir}>
          {salvando ? 'Salvando…' : 'Salvar senha'}
        </button>
      </div>
      {#if erroSenha}<p class="erro">{erroSenha}</p>{/if}
      {#if cfg.senha_definida}<p class="dica">✔ Senha definida. Trocar a senha desconecta os aparelhos que já entraram.</p>{/if}
    </form>

    <Alternar
      marcado={cfg.ativo}
      rotulo={mudando ? 'Aplicando…' : 'Permitir acesso pela rede local'}
      desativado={mudando || !cfg.senha_definida}
      titulo={cfg.senha_definida ? '' : 'Defina uma senha primeiro'}
      aoMudar={(v) => alterar(v)}
    />
    <Alternar
      marcado={cfg.exigir_senha_local}
      rotulo="Pedir a senha também neste computador"
      desativado={mudando || !cfg.senha_definida}
      aoMudar={(v) => alterar(cfg.ativo, v)}
    />

    {#if cfg.ativo}
      <div class="caixa-info enderecos">
        <strong>Abra no celular (mesma rede):</strong>
        {#if sistema.sistema?.enderecos_rede.length}
          <ul>
            {#each sistema.sistema.enderecos_rede as e (e)}<li><a class="mono" href={e} target="_blank" rel="noreferrer">{e}</a></li>{/each}
          </ul>
        {:else}
          <p>Não encontrei um endereço de rede local neste computador.</p>
        {/if}
        <p class="dica">
          O Windows pode perguntar se permite o SDR Studio no Firewall: escolha “Redes privadas”. No celular, o
          áudio usa um modo de compatibilidade (sem HTTPS na rede local).
        </p>
      </div>
    {/if}
  </div>
{/if}

<style>
  .acesso {
    display: flex;
    flex-direction: column;
    gap: 0.8rem;
  }
  p {
    margin: 0;
  }
  .senha {
    display: flex;
    flex-direction: column;
    gap: 0.45rem;
  }
  h4 {
    font-size: 0.95rem;
  }
  .linha {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
  }
  .linha .campo {
    flex: 1 1 180px;
  }
  .erro {
    color: var(--erro);
    font-size: 0.88em;
  }
  .enderecos ul {
    margin: 0.4rem 0;
    padding-left: 1.2rem;
  }
</style>
