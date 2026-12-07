/**
 * Testes de ponta a ponta: sobe o backend com o dongle simulado e abre a interface no Chromium.
 * Antes, gere a interface com `npm run build` (o script `npm run e2e` já faz isso).
 * Python usado: variável SDRSTUDIO_PYTHON, ou o do ambiente virtual em ../backend/.venv.
 */
import { existsSync, mkdtempSync } from 'node:fs';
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
