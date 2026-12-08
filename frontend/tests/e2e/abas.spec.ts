/**
 * Abas da fase 2 com o simulador: Aviões (decodificador interno), Navios e Sensores
 * (decodificador falso no lugar do AIS-catcher e do rtl_433, ver playwright.config.ts).
 */
import { type Page, expect, test } from '@playwright/test';

const SEM_DECODIFICADORES = process.platform === 'win32';
// PNG 1×1 transparente: o mapa não depende da internet durante os testes.
const BLOCO = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=',
  'base64',
);

function capturarErros(page: Page): string[] {
  const erros: string[] = [];
  page.on('pageerror', (e) => erros.push(e.message));
  page.on('console', (m) => {
    // 409 = dongle ocupado, esperado quando um teste transfere o dongle entre abas.
    if (m.type() === 'error' && !m.text().includes('409')) erros.push(m.text());
  });
  return erros;
}

async function abrir(page: Page, aba: string): Promise<void> {
  await page.route(/tile\.openstreetmap\.org/, (r) => r.fulfill({ status: 200, contentType: 'image/png', body: BLOCO }));
  await page.goto(`/#/${aba}`);
}

/** Liga a aba; se outra aba estiver com o dongle, confirma a transferência. */
async function ligar(page: Page, rotulo: RegExp): Promise<void> {
  await page.getByRole('button', { name: rotulo }).click();
  const transferir = page.getByRole('button', { name: /^Transferir para/ });
  const recebendo = page.locator('[data-estado="rodando"]');
  await expect(transferir.or(recebendo)).toBeVisible({ timeout: 15_000 });
  if (await transferir.isVisible()) await transferir.click();
  await expect(recebendo).toBeVisible({ timeout: 15_000 });
}

async function desligar(page: Page): Promise<void> {
  await page.getByRole('button', { name: /Desligar/ }).click();
  await expect(page.locator('[data-estado="parado"]')).toBeVisible();
}

test.describe.configure({ mode: 'serial' });

test('Aviões: decodifica o ADS-B simulado, mostra mapa, tabela, detalhes e estatísticas', async ({ page }) => {
  const erros = capturarErros(page);
  await abrir(page, 'avioes');
  await page.getByRole('tab', { name: 'Agora' }).click();
  await ligar(page, /Receber aviões/);

  const linhas = page.locator('.tabela-avioes tbody tr');
  await expect.poll(() => linhas.count(), { timeout: 30_000 }).toBeGreaterThanOrEqual(8);
  await expect.poll(() => page.locator('.icone-aviao').count(), { timeout: 20_000 }).toBeGreaterThanOrEqual(5);
  // Um dos aviões simulados declara emergência (squawk 7700).
  await expect(page.locator('.alerta-emergencia')).toContainText('7700', { timeout: 20_000 });
  await expect(page.locator('.barra .resumo')).toContainText('aviões');

  // Detalhes ao clicar numa linha da tabela.
  await linhas.first().click();
  const detalhe = page.locator('.cartao-detalhe');
  await expect(detalhe).toContainText('ICAO');
  await expect(detalhe).toContainText('Altitude');
  await detalhe.getByRole('button', { name: 'Fechar detalhes' }).click();
  await expect(detalhe).toBeHidden();

  // Estatísticas: diagrama de alcance e contagens.
  await page.getByRole('tab', { name: 'Estatísticas' }).click();
  await expect(page.getByText('Alcance por direção')).toBeVisible();
  await expect(page.locator('.alcance polygon.sessao')).toBeAttached({ timeout: 15_000 });
  await expect(page.getByText(/Aviões com posição por hora/)).toBeVisible();

  // Histórico gravado no banco (gravação a cada poucos segundos).
  await page.getByRole('tab', { name: 'Histórico' }).click();
  await expect.poll(() => page.locator('.historico li').count(), { timeout: 30_000 }).toBeGreaterThan(0);
  await page.getByRole('tab', { name: 'Agora' }).click();

  // Em outra aba, o cabeçalho mostra que Aviões continua recebendo.
  await page.goto('/#/configuracoes');
  await expect(page.locator('.topo .situacao a', { hasText: 'Aviões' })).toBeVisible();
  await page.goto('/#/avioes');
  await desligar(page);
  expect(erros).toEqual([]);
});

test('Aviões: ajustes de fonte pela rede aparecem e são salvos', async ({ page }) => {
  const erros = capturarErros(page);
  await abrir(page, 'avioes');
  await page.getByRole('tab', { name: 'Ajustes' }).click();
  await page.locator('input[name="fonte"][value="rede"]').check();
  await expect(page.getByText(/Portas usuais do dump1090/)).toBeVisible();
  await page.locator('input[name="fonte"][value="dongle"]').check();
  await page.getByRole('combobox', { name: 'Unidades' }).selectOption('metrico');
  await page.getByRole('button', { name: /^Salvar/ }).click();
  await expect(page.getByText('Ajustes salvos.')).toBeVisible();
  const cfg = await page.evaluate(() => fetch('/api/config').then((r) => r.json()));
  expect(cfg.avioes.unidades).toBe('metrico');
  expect(cfg.avioes.fonte).toBe('dongle');
  await page.getByRole('combobox', { name: 'Unidades' }).selectOption('aviacao');
  await page.getByRole('button', { name: /^Salvar/ }).click();
  expect(erros).toEqual([]);
});

test('Navios: AIS pelo decodificador externo, com detalhes e registro', async ({ page }) => {
  test.skip(SEM_DECODIFICADORES, 'decodificador falso só roda onde há shebang');
  const erros = capturarErros(page);
  await abrir(page, 'navios');
  await page.getByRole('tab', { name: 'Agora' }).click();
  await ligar(page, /Receber navios/);

  const linhas = page.locator('.tabela-navios tbody tr');
  await expect.poll(() => linhas.count(), { timeout: 30_000 }).toBe(3);
  await expect(page.locator('.tabela-navios')).toContainText('FALSO 1');
  await expect.poll(() => page.locator('.icone-navio').count()).toBe(3);

  await linhas.filter({ hasText: 'FALSO 2' }).click();
  const detalhe = page.locator('.cartao-detalhe');
  await expect(detalhe).toContainText('SANTOS');
  await expect(detalhe).toContainText('Navio-tanque');
  await expect(detalhe).toContainText('PFAL1');

  await page.getByRole('tab', { name: 'Registro' }).click();
  await expect(page.locator('.registro')).toContainText('AIS-catcher');
  await expect(page.locator('.registro pre')).toContainText('Decodificador falso iniciando', { timeout: 10_000 });
  await desligar(page);
  expect(erros).toEqual([]);
});

test('Sensores: cartões, TPMS, gráfico, apelido e ocultar', async ({ page }) => {
  test.skip(SEM_DECODIFICADORES, 'decodificador falso só roda onde há shebang');
  const erros = capturarErros(page);
  await abrir(page, 'sensores');
  await ligar(page, /Receber sensores/);

  const nexus = page.locator('.cartao-sensor', { hasText: 'Nexus-TH' });
  await expect(nexus).toBeVisible({ timeout: 30_000 });
  await expect(nexus).toContainText('°C');
  await expect(page.getByText(/Pneus — TPMS/)).toBeVisible();
  await expect(page.locator('.cartao-sensor', { hasText: 'Citroen' })).toContainText('kPa');

  await nexus.click();
  await page.getByRole('tab', { name: 'Sensor' }).click();
  await expect(page.locator('.detalhe figcaption', { hasText: 'Temperatura' })).toBeVisible({ timeout: 15_000 });
  await page.getByLabel('Apelido do sensor').fill('Varanda');
  await page.getByRole('button', { name: 'Salvar', exact: true }).click();
  await expect(page.locator('.cartao-sensor', { hasText: 'Varanda' })).toBeVisible();

  await page.getByRole('button', { name: /Ocultar/ }).click();
  await page.locator('.detalhe').getByRole('button', { name: 'Fechar' }).click();
  await expect(page.locator('.cartao-sensor', { hasText: 'Varanda' })).toBeHidden();
  await page.getByLabel(/Mostrar ocultos/).check();
  await expect(page.locator('.cartao-sensor.oculto', { hasText: 'Varanda' })).toBeVisible();

  await page.getByRole('tab', { name: 'Registro' }).click();
  await expect(page.locator('.registro')).toContainText('rtl_433');
  await desligar(page);
  expect(erros).toEqual([]);
});

test('Configurações: assistente mostra os decodificadores e a seção de mapa', async ({ page }) => {
  const erros = capturarErros(page);
  await abrir(page, 'configuracoes');
  const ais = page.locator('[data-programa="ais-catcher"]');
  const r433 = page.locator('[data-programa="rtl_433"]');
  await expect(ais).toContainText('AIS-catcher');
  await expect(r433).toContainText('rtl_433');
  if (!SEM_DECODIFICADORES) {
    await expect(ais).toContainText('Pronto');
    await expect(r433).toContainText('caminho escolhido por você');
  }
  await expect(page.getByLabel('Endereço dos blocos')).toHaveValue(/openstreetmap/);
  expect(erros).toEqual([]);
});
