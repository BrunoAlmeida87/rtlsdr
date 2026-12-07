# Programas externos (fases 2 e 3)

Algumas abas usam decodificadores consagrados, rodando como subprocessos controlados pelo SDR
Studio (iniciar/parar, registro, reinício automático se travarem). O dongle continua sendo do
SDR Studio: o IQ é entregue a eles por pipe (`stdin`), por um servidor `rtl_tcp` interno, por
áudio demodulado ou por arquivo gravado, conforme o programa. Em **Configurações** haverá um
assistente que verifica o que está instalado, mostra de onde baixar e (com sua confirmação)
baixa e confere os arquivos.

Versões conferidas em **dezembro de 2026**. Cada versão é conferida de novo no início da fase em
que for usada, antes de ser fixada.

| Aba (fase) | Programa | Versão | Windows | Como recebe o sinal | Licença |
| --- | --- | --- | --- | --- | --- |
| Aviões (2) | Dump1090 (gvanem, nativo Windows) | v1.0.1 | sim | IQ 8 bits por `stdin` (`--infile -`), 2 MS/s; saídas SBS (30003) e Beast/raw (30002) | a conferir na fase 2 |
| Aviões (2) | readsb | v3.16.22 | não (só Linux) | — (referência; no Windows usa-se o Dump1090 acima) | a conferir na fase 2 |
| Navios (2) | AIS-catcher | v0.71 | sim | IQ por `stdin`/arquivo; saída NMEA/JSON por UDP | GPL-3.0 |
| Sensores (2) | rtl_433 | 25.12 (`rtl_433-win-msvc-x64-25.12.zip`) | sim | IQ por `stdin`/arquivo; saída JSON | GPL-2.0 |
| Satélites (3) | SatDump | 1.2.2 | sim | gravação de baseband (`satdump pipeline … baseband …`) | GPL-3.0 |
| Satélites (3) | skyfield (biblioteca Python) | 1.55 | sim | previsão de passagens com TLE atualizado | MIT |
| Radiossondas (3) | decodificadores rs1729/RS (compilados pelo projeto para Windows) | código atual | compilado por nós | áudio FM demodulado | GPL-3.0 |
| Radiossondas (3) | radiosonde_auto_rx | v1.9.0 | não (Linux/Docker) | — (referência de frequências e fluxo) | GPL-3.0 |
| APRS (3) | Dire Wolf | 1.8.1 | sim | áudio NFM 145,570 MHz | GPL-2.0 |
| HF digital (3) | WSJT-X (`jt9`, `wsprd`) | 3.0.x | sim | áudio USB gravado em janelas de 15 s / 2 min | GPL-3.0 |

Observações:

- **Satélites meteorológicos**: os NOAA 15, 18 e 19 (APT) foram desativados em 2025. A aba
  Satélites foca nos **Meteor-M N2-3 e N2-4** (LRPT digital, 137 MHz), decodificados pelo
  SatDump.
- Nenhum programa de decodificação de comunicações privadas será integrado (veja
  [legal.md](legal.md)).
