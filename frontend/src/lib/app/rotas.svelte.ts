/** Abas do programa e roteamento por hash (#/receptor, #/configuracoes, ...). */

export interface DefinicaoAba {
  id: string;
  nome: string;
  icone: string;
  /** Fase em que a aba fica pronta (as anteriores à atual aparecem como "em breve"). */
  fase: number;
  descricao: string;
  /** Disponível no modo navegador (WebUSB, sem o programa instalado). */
  noNavegador: boolean;
}

export const ABAS: DefinicaoAba[] = [
  { id: 'receptor', nome: 'Receptor', icone: '📻', fase: 1, noNavegador: true,
    descricao: 'Rádio de uso geral: FM, AM, SSB, CW, com espectro e cascata.' },
  { id: 'scanner', nome: 'Scanner', icone: '🔎', fase: 4, noNavegador: true,
    descricao: 'Varre listas de frequências ou faixas e para quando encontra sinal.' },
  { id: 'analisador', nome: 'Analisador', icone: '📊', fase: 4, noNavegador: true,
    descricao: 'Mapa de ocupação de faixas largas (estilo rtl_power), com exportação CSV.' },
  { id: 'avioes', nome: 'Aviões', icone: '✈️', fase: 2, noNavegador: true,
    descricao: 'ADS-B em 1090 MHz: mapa, tabela, trilhas, histórico e alcance.' },
  { id: 'navios', nome: 'Navios', icone: '🚢', fase: 2, noNavegador: true,
    descricao: 'AIS em 161,975 / 162,025 MHz: mapa e lista de embarcações.' },
  { id: 'satelites', nome: 'Satélites', icone: '🛰️', fase: 3, noNavegador: false,
    descricao: 'Passagens, captura agendada e imagens Meteor-M (LRPT) em 137 MHz.' },
  { id: 'sensores', nome: 'Sensores', icone: '🌡️', fase: 2, noNavegador: false,
    descricao: 'Estações meteorológicas, TPMS e outros sensores em 433/315 MHz (rtl_433).' },
  { id: 'radiossondas', nome: 'Radiossondas', icone: '🎈', fase: 3, noNavegador: false,
    descricao: 'Sondas meteorológicas em 400–406 MHz: posição, altitude e telemetria.' },
  { id: 'aprs', nome: 'APRS', icone: '📍', fase: 3, noNavegador: false,
    descricao: 'Pacotes APRS em 145,570 MHz (Brasil) com mapa de estações.' },
  { id: 'hf', nome: 'HF digital', icone: '📡', fase: 3, noNavegador: false,
    descricao: 'FT8 e WSPR nas faixas de radioamador.' },
  { id: 'gravacao', nome: 'Gravação', icone: '⏺️', fase: 4, noNavegador: false,
    descricao: 'Grava IQ (.cu8/.wav) e áudio; reproduz IQ em qualquer aba.' },
  { id: 'configuracoes', nome: 'Configurações', icone: '⚙️', fase: 1, noNavegador: true,
    descricao: 'Dongles, ganho, PPM, bias-tee, localização, tema e acesso pela rede.' },
];

/** Fase de desenvolvimento já entregue. */
export const FASE_ATUAL = 2;

function lerHash(): string {
  const id = location.hash.replace(/^#\/?/, '').split(/[/?]/)[0];
  return ABAS.some((a) => a.id === id) ? id : 'receptor';
}

class Roteador {
  atual = $state(lerHash());

  constructor() {
    window.addEventListener('hashchange', () => {
      this.atual = lerHash();
    });
  }

  ir(id: string): void {
    if (location.hash !== `#/${id}`) location.hash = `#/${id}`;
    this.atual = id;
  }
}

export const roteador = new Roteador();
