import { mount } from 'svelte';
import './app.css';
import App from './App.svelte';
import { estado } from './lib/app/sistema.svelte';
import { receptor } from './lib/motor/receptor.svelte';

// Aplica o último tema usado antes de carregar a configuração (evita piscar).
try {
  const tema = localStorage.getItem('sdrstudio.tema');
  if (tema === 'claro' || tema === 'escuro') document.documentElement.dataset.tema = tema;
} catch {
  /* sem armazenamento local */
}

const app = mount(App, { target: document.getElementById('app')! });

// Acesso para diagnóstico pelo console do navegador (e testes automáticos).
(window as unknown as Record<string, unknown>).sdrstudio = { receptor, estado };

export default app;
