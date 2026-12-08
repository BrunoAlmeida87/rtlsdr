/**
 * Testes de ponta a ponta: sobe o backend com o dongle simulado e abre a interface no Chromium.
 * Antes, gere a interface com `npm run build` (o script `npm run e2e` já faz isso).
 * Python usado: variável SDRSTUDIO_PYTHON, ou o do ambiente virtual em ../backend/.venv.
 */
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, devices } from '@playwright/test';

const PORTA = 8745;
const backend = resolve(dirname(fileURLToPath(import.meta.url)), '../backend');
const venv = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python';
const python =
  process.env.SDRSTUDIO_PYTHON ?? (existsSync(join(backend, venv)) ? join(backend, venv) : 'python');
const dados = mkdtempSync(join(tmpdir(), 'sdrstudio-e2e-'));

/**
 * Navios e Sensores precisam do AIS-catcher e do rtl_433. Nos testes usamos o decodificador
 * falso do backend (tests/falsos), copiado com o nome de cada programa, e uma configuração
 * inicial que aponta para ele e define a localização da estação.
 * No Windows não há shebang: os testes dessas abas são pulados lá (ver abas.spec.ts).
 */
const COM_DECODIFICADORES_FALSOS = process.platform !== 'win32';
const configuracao: Record<string, unknown> = {
  localizacao: { nome: 'Teste', latitude: -23.55, longitude: -46.63, altitude_m: 760 },
};
if (COM_DECODIFICADORES_FALSOS) {
  const fonte = readFileSync(join(backend, 'tests/falsos/decodificador_falso.py'), 'utf8');
  const interpretador = python.includes('/') ? `#!${python}` : `#!/usr/bin/env ${python}`;
  const caminhos: Record<string, string> = {};
  for (const [id, nome] of [
    ['ais-catcher', 'AIS-catcher'],
    ['rtl_433', 'rtl_433'],
  ]) {
    const pasta = join(dados, 'falsos', id);
    mkdirSync(pasta, { recursive: true });
    const arquivo = join(pasta, nome);
    writeFileSync(arquivo, fonte.replace(/^#!.*\n/, `${interpretador}\n`));
    chmodSync(arquivo, 0o755);
    caminhos[id] = arquivo;
  }
  configuracao.decodificadores = {
    'ais-catcher': { caminho: caminhos['ais-catcher'], argumentos_extras: '' },
    rtl_433: { caminho: caminhos.rtl_433, argumentos_extras: '' },
  };
}
mkdirSync(join(dados, 'config'), { recursive: true });
writeFileSync(join(dados, 'config', 'config.json'), JSON.stringify(configuracao, null, 2));

export default defineConfig({
  testDir: 'tests/e2e',
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  timeout: 60_000,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: `http://localhost:${PORTA}`,
    trace: 'off',
    launchOptions: { args: ['--autoplay-policy=no-user-gesture-required'] },
  },
  projects: [
    { name: 'computador', use: { ...devices['Desktop Chrome'], viewport: { width: 1400, height: 860 } } },
  ],
  webServer: {
    command: `"${python}" -m sdrstudio --simulador --sem-navegador --porta ${PORTA} --dados "${dados}"`,
    cwd: backend,
    url: `http://localhost:${PORTA}/api/sistema`,
    reuseExistingServer: false,
    timeout: 60_000,
    stdout: process.env.E2E_LOG_SERVIDOR ? 'pipe' : 'ignore',
    stderr: process.env.E2E_LOG_SERVIDOR ? 'pipe' : 'ignore',
  },
});
