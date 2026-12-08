import { type Page, expect, test } from '@playwright/test';

declare global {
  interface Window {
    sdrstudio: {
      receptor: {
        estado: { vfo_hz: number; centro_hz: number; taxa: number; modo: string; estado: string } | null;
        medicao: { nivel_db: number; rds: { ps: string | null } | null } | null;
        audio: string;
        player: { modo: string | null; atrasoMs: number };
      };
    };
  }
}

function capturarErros(page: Page): string[] {
  const erros: string[] = [];
  page.on('pageerror', (e) => erros.push(e.message));
  page.on('console', (m) => {
    if (m.type() === 'error') erros.push(m.text());
  });
  return erros;
}

async function ligar(page: Page): Promise<void> {
  await page.goto('/#/receptor');
  const botao = page.locator('.liga');
  await expect(botao).toBeEnabled();
  if ((await botao.innerText()).includes('Ligar')) await botao.click();
  await expect(botao).toContainText('Desligar');
}

test.describe.configure({ mode: 'serial' });

test('liga o receptor, toca áudio e mostra o RDS da estação simulada', async ({ page }) => {
  const erros = capturarErros(page);
  await ligar(page);
  await expect(page.locator('.rds .ps')).toHaveText('SIMULA97', { timeout: 20_000 });
  await expect(page.locator('.rds')).toContainText('Música pop');
  await expect(page.locator('.rodape')).toContainText('Recebendo de Simulador');
  await expect
    .poll(() => page.evaluate(() => window.sdrstudio.receptor.audio))
    .toBe('tocando');
  await expect
    .poll(() => page.evaluate(() => window.sdrstudio.receptor.player.atrasoMs), { timeout: 10_000 })
    .toBeGreaterThan(20);
  expect(erros).toEqual([]);
});

test('clique no espectro sintoniza outra estação', async ({ page }) => {
  const erros = capturarErros(page);
  await ligar(page);
  await page.evaluate(() => {
    // volta para a faixa de FM caso um teste anterior tenha mudado
    (window as unknown as { sdrstudio: { receptor: { definirModo(m: string): void; sintonizar(f: number): void } } }).sdrstudio.receptor.definirModo('WFM');
    (window as unknown as { sdrstudio: { receptor: { sintonizar(f: number): void } } }).sdrstudio.receptor.sintonizar(97_500_000);
  });
  await expect.poll(() => page.evaluate(() => window.sdrstudio.receptor.estado?.vfo_hz)).toBe(97_500_000);
  await page.locator('.ferramentas button', { hasText: 'Tudo' }).click();
  const caixa = (await page.locator('.painel .espectro canvas').boundingBox())!;
  const est = (await page.evaluate(() => window.sdrstudio.receptor.estado))!;
  const x = caixa.x + ((98.3e6 - (est.centro_hz - est.taxa / 2)) / est.taxa) * caixa.width;
  await page.mouse.click(x, caixa.y + caixa.height / 2);
  await expect.poll(() => page.evaluate(() => window.sdrstudio.receptor.estado?.vfo_hz)).toBe(98_300_000);
  await expect(page.locator('.rds .ps')).toHaveText('TESTE FM', { timeout: 20_000 });
  expect(erros).toEqual([]);
});

test('frequência digitada e modo AM na aviação', async ({ page }) => {
  await ligar(page);
  await page.locator('.digitos').dblclick();
  await page.locator('.edicao input').fill('118,1');
  await page.keyboard.press('Enter');
  await page.getByRole('radio', { name: 'AM' }).click();
  await expect.poll(() => page.evaluate(() => window.sdrstudio.receptor.estado?.modo)).toBe('AM');
  await expect.poll(() => page.evaluate(() => window.sdrstudio.receptor.estado?.vfo_hz)).toBe(118_100_000);
  await expect(page.locator('.digitos')).toHaveAttribute('aria-label', /118,100 MHz/);
  // frequência inválida é recusada com mensagem
  await page.locator('.digitos').dblclick();
  await page.locator('.edicao input').fill('5000');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('alert')).toContainText('fora de 0,5 MHz');
});

test('salva, encontra e apaga uma memória', async ({ page }) => {
  await ligar(page);
  await page.getByRole('button', { name: '+ Salvar' }).click();
  await page.locator('#form-memoria input').first().fill('Memória de teste');
  await page.locator('button[form="form-memoria"]').click();
  const item = page.locator('.memorias li', { hasText: 'Memória de teste' });
  await expect(item).toBeVisible();
  await item.getByRole('button', { name: 'Apagar' }).click();
  await page.getByRole('button', { name: 'Apagar', exact: true }).last().click();
  await expect(item).toHaveCount(0);
});

test('configurações mostram o simulador e trocam o tema', async ({ page }) => {
  const erros = capturarErros(page);
  await page.goto('/#/configuracoes');
  await expect(page.locator('.dongle h3').first()).toContainText('Simulador');
  await page.getByLabel('Claro').check();
  await expect(page.locator('html')).toHaveAttribute('data-tema', 'claro');
  await page.getByLabel('Escuro').check();
  await expect(page.locator('html')).toHaveAttribute('data-tema', 'escuro');
  await page.getByRole('button', { name: 'Testar comunicação' }).first().click();
  await expect(page.locator('.dongle .etiqueta', { hasText: 'Tuner' })).toBeVisible();
  expect(erros).toEqual([]);
});

test('abas das próximas fases avisam quando ficam prontas', async ({ page }) => {
  await page.goto('/#/scanner');
  await expect(page.locator('section.futura')).toContainText('Chega na fase 4');
  await page.goto('/#/satelites');
  await expect(page.locator('section.futura')).toContainText('só funciona no programa instalado');
});

test('desliga o receptor e libera o dongle', async ({ page }) => {
  await ligar(page);
  await page.locator('.liga').click();
  await expect(page.locator('.liga')).toContainText('Ligar');
  const r = await page.request.get('/api/dispositivos?atualizar=false');
  const sim = (await r.json()).dispositivos.find((d: { id: string }) => d.id === 'sim:0');
  expect(sim.consumidor).toBeNull();
});
