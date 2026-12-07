<script lang="ts">
  import { api, mensagemDeErro } from '../api/cliente';

  interface Props {
    aoEntrar: () => void;
  }
  let { aoEntrar }: Props = $props();
  let senha = $state('');
  let erro = $state<string | null>(null);
  let enviando = $state(false);

  async function entrar(e: SubmitEvent) {
    e.preventDefault();
    enviando = true;
    erro = null;
    try {
      await api.post('/api/sessao/entrar', { senha });
      aoEntrar();
    } catch (err) {
      erro = mensagemDeErro(err).mensagem;
    } finally {
      enviando = false;
    }
  }
</script>

<main class="login">
  <form class="cartao" onsubmit={entrar}>
    <div class="marca">
      <img src="/favicon.svg" alt="" width="40" height="40" />
      <h1>SDR Studio</h1>
    </div>
    <p class="dica">Este SDR Studio está protegido por senha. Digite a senha definida no computador.</p>
    <label class="rotulo" for="senha">Senha</label>
    <!-- svelte-ignore a11y_autofocus -->
    <input id="senha" class="campo" type="password" autocomplete="current-password" bind:value={senha} autofocus required />
    {#if erro}<p class="erro" role="alert">{erro}</p>{/if}
    <button class="botao primario" type="submit" disabled={enviando || !senha}>
      {enviando ? 'Entrando…' : 'Entrar'}
    </button>
  </form>
</main>

<style>
  .login {
    min-height: 100%;
    display: grid;
    place-items: center;
    padding: 1rem;
  }
  form {
    width: min(360px, 100%);
    display: flex;
    flex-direction: column;
    gap: 0.6rem;
  }
  .marca {
    display: flex;
    align-items: center;
    gap: 0.6rem;
  }
  h1 {
    font-size: 1.4rem;
  }
  .erro {
    color: var(--erro);
    margin: 0;
  }
  .botao {
    margin-top: 0.4rem;
  }
</style>
