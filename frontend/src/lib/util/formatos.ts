/** Formatação e leitura de frequências e números no padrão brasileiro. */

export const FREQ_MIN_HZ = 500_000;
export const FREQ_MAX_HZ = 1_766_000_000;

const numero = (casas: number) =>
  new Intl.NumberFormat('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas });

/** "97,500 MHz", "7,150 MHz", "640 kHz" (escolhe a unidade pelo tamanho). */
export function formatarFrequencia(hz: number, casas?: number): string {
  const abs = Math.abs(hz);
  if (abs >= 1e9) return `${numero(casas ?? 6).format(hz / 1e9)} GHz`;
  if (abs >= 1e6) return `${numero(casas ?? 3).format(hz / 1e6)} MHz`;
  if (abs >= 1e3) return `${numero(casas ?? 1).format(hz / 1e3)} kHz`;
  return `${numero(casas ?? 0).format(hz)} Hz`;
}

/** Larguras de banda/passos: "200 kHz", "12,5 kHz", "500 Hz". */
export function formatarLargura(hz: number): string {
  if (hz >= 1e6) return `${trimZeros(hz / 1e6)} MHz`;
  if (hz >= 1e3) return `${trimZeros(hz / 1e3)} kHz`;
  return `${trimZeros(hz)} Hz`;
}

function trimZeros(v: number): string {
  return new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 3 }).format(v);
}

/** Dígitos para o mostrador de frequência: 1.766.000.000 → grupos de 3. */
export function digitosFrequencia(hz: number, total = 10): number[] {
  const s = Math.max(0, Math.round(hz)).toString().padStart(total, '0').slice(-total);
  return [...s].map(Number);
}

/**
 * Lê uma frequência digitada pelo usuário.
 *
 * Aceita "97.5", "97,5" (MHz por padrão), "97,5 MHz", "1000k", "640 kHz", "7.150.000 Hz",
 * "1,2G". Números grandes sem unidade (> 100 000) são tratados como Hz.
 * Retorna `null` se não der para entender.
 */
export function interpretarFrequencia(texto: string): number | null {
  const limpo = texto.trim().toLowerCase().replace(/\s+/g, '');
  const m = /^([0-9][0-9.,]*)(hz|khz|k|mhz|m|ghz|g)?$/.exec(limpo);
  if (!m) return null;
  let corpo = m[1];
  const unidade = m[2];
  const pontos = (corpo.match(/\./g) ?? []).length;
  const virgulas = (corpo.match(/,/g) ?? []).length;
  if (pontos > 1 || (pontos === 1 && virgulas === 1 && corpo.indexOf('.') < corpo.indexOf(','))) {
    // "7.150.000" ou "1.234,5": pontos são separadores de milhar
    corpo = corpo.replace(/\./g, '').replace(',', '.');
  } else if (virgulas > 1) {
    return null;
  } else {
    corpo = corpo.replace(',', '.');
  }
  const valor = Number(corpo);
  if (!Number.isFinite(valor)) return null;
  let hz: number;
  switch (unidade) {
    case 'hz':
      hz = valor;
      break;
    case 'k':
    case 'khz':
      hz = valor * 1e3;
      break;
    case 'g':
    case 'ghz':
      hz = valor * 1e9;
      break;
    case 'm':
    case 'mhz':
      hz = valor * 1e6;
      break;
    default:
      hz = valor > 100_000 ? valor : valor * 1e6;
  }
  return Math.round(hz);
}

export function frequenciaValida(hz: number): boolean {
  return hz >= FREQ_MIN_HZ && hz <= FREQ_MAX_HZ;
}

export function limitar(v: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, v));
}

/** Arredonda para o múltiplo do passo mais próximo. */
export function ajustarAoPasso(hz: number, passo: number): number {
  if (passo <= 1) return Math.round(hz);
  return Math.round(hz / passo) * passo;
}

/** Passo "redondo" (1, 2, 5 × 10^n) para a grade do espectro. */
export function passoGrade(intervalo: number, divisoesAlvo: number): number {
  const bruto = intervalo / Math.max(1, divisoesAlvo);
  const potencia = 10 ** Math.floor(Math.log10(bruto));
  for (const m of [1, 2, 2.5, 5, 10]) {
    if (m * potencia >= bruto) return m * potencia;
  }
  return 10 * potencia;
}

/** Rótulo da grade em MHz, com as casas decimais necessárias para representar o passo. */
export function rotuloGrade(hz: number, passo: number): string {
  const emMhz = passo / 1e6;
  let casas = 0;
  while (casas < 6 && Math.abs(Math.round(emMhz * 10 ** casas) - emMhz * 10 ** casas) > 1e-6) {
    casas++;
  }
  return numero(casas).format(hz / 1e6);
}

export function formatarDb(db: number): string {
  return `${numero(1).format(db)} dB`;
}
