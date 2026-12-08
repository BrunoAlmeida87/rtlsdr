# Uso legal

O SDR Studio é **apenas receptor** (o RTL-SDR não transmite) e foi feito para sinais abertos,
de interesse geral ou destinados ao público:

- radiodifusão (FM, AM em ondas médias e curtas) e RDS;
- aviação: voz em AM aberta, ADS-B;
- serviço móvel marítimo: voz em canais abertos, AIS;
- meteorologia: satélites (Meteor-M), radiossondas;
- radioamador: voz, CW, APRS, FT8/WSPR;
- sensores e telemetria de dispositivos de uso livre (ISM 433/315 MHz: estações meteorológicas,
  termômetros, TPMS).

## O que o SDR Studio não faz, por decisão de projeto

Somente recepção de sinais abertos (aviação, marítimo, meteorologia, radioamador, broadcast,
sensores). Não implementar decodificação de comunicações privadas (telefonia, pagers, rádio de
segurança pública, sinais criptografados), em respeito à legislação brasileira (Lei 9.472/97 e
Lei 9.296/96).

Na prática, isso quer dizer que o programa **não** tem, e não terá:

- decodificação de telefonia celular, telefones sem fio ou qualquer chamada telefônica;
- decodificação de pagers (POCSAG, FLEX etc.);
- decodificação de rádios digitais de segurança pública ou de uso privado (TETRA, P25, DMR,
  NXDN, dPMR e similares);
- qualquer tentativa de quebrar ou contornar criptografia.

O receptor genérico (FM, AM, SSB, CW) pode, tecnicamente, sintonizar qualquer frequência na
faixa do dongle. Ouvir é diferente de divulgar ou usar: a Constituição (art. 5º, XII) protege o
sigilo das comunicações; a Lei Geral de Telecomunicações (Lei 9.472/97) regula o uso do
espectro; e a Lei 9.296/96 trata a interceptação de comunicações telefônicas e telemáticas sem
autorização judicial como crime. **Não divulgue nem use o conteúdo de comunicações que não
sejam destinadas ao público.**

## Aviões, navios e sensores (fase 2)

ADS-B e AIS são transmitidos abertamente para a segurança da navegação, e os sensores de
433/315 MHz (termômetros, estações meteorológicas, TPMS) transmitem sem criptografia em faixas de
uso livre. Receber esses sinais é o que fazem os sites públicos de rastreamento de aviões e
navios. Mesmo assim:

- os dados de sensores de vizinhos e os identificadores de pneus (TPMS) de carros que passam são
  de outras pessoas: use **Ocultar/Remover** e não publique nem use esses dados para acompanhar
  alguém;
- o SDR Studio guarda o histórico só no seu computador (SQLite), pelo número de dias que você
  escolher, e só repassa os dados para fora se você ligar as saídas de Aviões ou o MQTT;
- o SDR Studio não identifica pessoas: mostra só o que o próprio sinal traz (endereço ICAO,
  indicativo de voo, MMSI, nome da embarcação, id do sensor).

## Equipamento

- O dongle só recebe; não há transmissão, então não é necessária licença de estação para usá-lo.
- O bias-tee alimenta LNAs/antenas ativas pelo cabo coaxial; use conforme o manual do fabricante.

Este texto é orientação geral, não aconselhamento jurídico. Em caso de dúvida, consulte a
Anatel e a legislação vigente.
