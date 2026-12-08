<script lang="ts">
  /** Texto vindo do servidor com endereços https:// transformados em links (sem HTML). */
  interface Props {
    texto: string;
  }
  let { texto }: Props = $props();

  const partes = $derived.by(() => {
    const saida: { texto: string; link: boolean }[] = [];
    const re = /https:\/\/[^\s"'<>]+?(?=[.,;:)]?(?:\s|$))/g;
    let ultimo = 0;
    for (const m of texto.matchAll(re)) {
      if (m.index > ultimo) saida.push({ texto: texto.slice(ultimo, m.index), link: false });
      saida.push({ texto: m[0], link: true });
      ultimo = m.index + m[0].length;
    }
    if (ultimo < texto.length) saida.push({ texto: texto.slice(ultimo), link: false });
    return saida;
  });
</script>

{#each partes as p, i (i)}{#if p.link}<a href={p.texto} target="_blank" rel="noopener noreferrer">{p.texto}</a>{:else}{p.texto}{/if}{/each}
